#!/usr/bin/env python3
"""Deterministic .3mf unpack & audit gate (stdlib only) for Bambu Studio workflows."""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

NON_NORMAL_SUBTYPES = {"modifier_part", "negative_part", "support_blocker", "support_enforcer"}


def load_printer_profile(printer_id: str | None) -> tuple[str, dict[str, Any]]:
    profiles_path = Path(__file__).resolve().parent.parent / "profiles" / "printers.json"
    data = json.loads(profiles_path.read_text(encoding="utf-8"))
    pid = printer_id or data.get("default_printer", "h2d")
    printers = data.get("printers", {})
    if pid not in printers:
        available = ", ".join(sorted(printers.keys()))
        raise ValueError(f"Unknown printer profile '{pid}'. Available: {available}")
    return pid, printers[pid]


def strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def parse_transform(raw: str | None) -> list[float] | None:
    if not raw:
        return None
    vals = [float(x) for x in raw.strip().split()]
    return vals if len(vals) == 12 else None


def apply_transform(pts: list[tuple[float, float, float]], m: list[float] | None) -> list[tuple[float, float, float]]:
    if not m:
        return pts
    m00, m01, m02, m10, m11, m12, m20, m21, m22, m30, m31, m32 = m
    return [
        (
            m00 * x + m10 * y + m20 * z + m30,
            m01 * x + m11 * y + m21 * z + m31,
            m02 * x + m12 * y + m22 * z + m32,
        )
        for x, y, z in pts
    ]


def parse_model_objects(xml_bytes: bytes) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    root = ET.fromstring(xml_bytes)
    objects: dict[str, dict[str, Any]] = {}
    build_items: list[dict[str, Any]] = []

    for elem in root.iter():
        tag = strip_ns(elem.tag)
        if tag == "object":
            obj_id = elem.attrib.get("id", "")
            name = elem.attrib.get("name", "")
            pts: list[tuple[float, float, float]] = []
            components: list[dict[str, Any]] = []
            fuzzy_tris = 0
            for child in elem.iter():
                ctag = strip_ns(child.tag)
                if ctag == "vertex":
                    pts.append((
                        float(child.attrib["x"]),
                        float(child.attrib["y"]),
                        float(child.attrib["z"]),
                    ))
                elif ctag == "triangle":
                    if "paint_fuzzy_skin" in child.attrib and child.attrib["paint_fuzzy_skin"] not in ("", "0"):
                        fuzzy_tris += 1
                elif ctag == "component":
                    comp_path = None
                    for k, v in child.attrib.items():
                        if strip_ns(k) == "path":
                            comp_path = v.lstrip("/")
                    components.append({
                        "objectid": child.attrib.get("objectid", ""),
                        "path": comp_path,
                        "transform": parse_transform(child.attrib.get("transform")),
                    })
            objects[obj_id] = {
                "id": obj_id,
                "name": name,
                "vertices": pts,
                "components": components,
                "fuzzy_tris": fuzzy_tris,
            }
        elif tag == "item":
            build_items.append({
                "objectid": elem.attrib.get("objectid", ""),
                "transform": parse_transform(elem.attrib.get("transform")),
            })

    return objects, build_items


def parse_model_settings(zf: zipfile.ZipFile) -> tuple[dict[str, dict[str, Any]], int]:
    if "Metadata/model_settings.config" not in zf.namelist():
        return {}, 0
    try:
        root = ET.fromstring(zf.read("Metadata/model_settings.config"))
    except Exception:
        return {}, 0

    obj_settings: dict[str, dict[str, Any]] = {}
    plate_count = 0

    for elem in root:
        tag = strip_ns(elem.tag)
        if tag == "plate":
            plate_count += 1
        elif tag == "object":
            oid = elem.attrib.get("id", "")
            meta: dict[str, str] = {}
            part_subtypes: dict[str, str] = {}
            for child in elem:
                ctag = strip_ns(child.tag)
                if ctag == "metadata" and "key" in child.attrib and "value" in child.attrib:
                    meta[child.attrib["key"]] = child.attrib["value"]
                elif ctag == "part":
                    pid = child.attrib.get("id", "")
                    subtype = child.attrib.get("subtype", "normal_part")
                    if pid:
                        part_subtypes[pid] = subtype
            fuzzy_overrides = {
                k: meta[k]
                for k in ("fuzzy_skin", "fuzzy_skin_point_distance", "fuzzy_skin_thickness")
                if k in meta
            }
            obj_settings[oid] = {
                "name": meta.get("name", ""),
                "part_subtypes": part_subtypes,
                "modifier_parts": sum(1 for st in part_subtypes.values() if st == "modifier_part"),
                "excluded_part_ids": {pid for pid, st in part_subtypes.items() if st in NON_NORMAL_SUBTYPES},
                "fuzzy_skin_overrides": fuzzy_overrides,
            }

    return obj_settings, plate_count


def collect_object_geometry(
    model_path: str,
    obj_id: str,
    models_cache: dict[str, dict[str, dict[str, Any]]],
    zf: zipfile.ZipFile,
    excluded_part_ids: set[str],
    depth: int = 0,
) -> tuple[list[tuple[float, float, float]], int]:
    if depth > 8 or model_path not in models_cache:
        return [], 0
    obj = models_cache[model_path].get(obj_id)
    if not obj:
        return [], 0
    pts = list(obj["vertices"])
    fuzzy_tris = int(obj["fuzzy_tris"])
    for comp in obj["components"]:
        if depth == 0 and comp["objectid"] in excluded_part_ids:
            continue
        target_file = comp["path"] or model_path
        if target_file not in models_cache and target_file in zf.namelist():
            sub_objs, _ = parse_model_objects(zf.read(target_file))
            models_cache[target_file] = sub_objs
        sub_pts, sub_fuzzy = collect_object_geometry(
            target_file, comp["objectid"], models_cache, zf, set(), depth + 1
        )
        pts.extend(apply_transform(sub_pts, comp["transform"]))
        fuzzy_tris += sub_fuzzy
    return pts, fuzzy_tris


def bbox_stats(pts: list[tuple[float, float, float]]) -> dict[str, Any] | None:
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    zs = [p[2] for p in pts]
    return {
        "dimensions_mm": [
            round(max(xs) - min(xs), 3),
            round(max(ys) - min(ys), 3),
            round(max(zs) - min(zs), 3),
        ],
        "z_min_mm": round(min(zs), 3),
        "vertex_count": len(pts),
    }


def extract_bambu_metadata(zf: zipfile.ZipFile) -> dict[str, Any]:
    names = set(zf.namelist())
    meta: dict[str, Any] = {}

    if "Metadata/project_settings.config" in names:
        try:
            cfg = json.loads(zf.read("Metadata/project_settings.config").decode("utf-8"))
            keys = [
                "printer_model",
                "nozzle_diameter",
                "layer_height",
                "initial_layer_print_height",
                "wall_loops",
                "wall_generator",
                "sparse_infill_density",
                "sparse_infill_pattern",
                "enable_support",
                "support_type",
                "fuzzy_skin",
                "brim_type",
                "filament_type",
                "filament_settings_id",
            ]
            meta["project_settings"] = {k: cfg[k] for k in keys if k in cfg}
        except Exception as exc:
            meta["project_settings_error"] = str(exc)

    plates = sorted(n for n in names if n.startswith("Metadata/plate_") and n.endswith(".json"))
    if plates:
        meta["plate_jsons"] = []
        for pname in plates:
            try:
                pjson = json.loads(zf.read(pname).decode("utf-8"))
                meta["plate_jsons"].append({
                    "file": pname,
                    "filament_ids": pjson.get("filament_ids"),
                    "nozzle_diameter": pjson.get("nozzle_diameter"),
                    "bbox_objects_count": len(pjson.get("bbox_objects", [])) if isinstance(pjson.get("bbox_objects"), list) else None,
                })
            except Exception:
                pass

    if "Metadata/slice_info.config" in names:
        try:
            sroot = ET.fromstring(zf.read("Metadata/slice_info.config"))
            filaments = []
            for elem in sroot.iter():
                if strip_ns(elem.tag) == "filament":
                    filaments.append({
                        "id": elem.attrib.get("id"),
                        "type": elem.attrib.get("type"),
                        "color": elem.attrib.get("color"),
                        "used_g": elem.attrib.get("used_g"),
                        "tray_info_idx": elem.attrib.get("tray_info_idx"),
                    })
            if filaments:
                meta["slice_filaments"] = filaments
        except Exception:
            pass

    return meta


def audit_3mf(path: Path, printer_id: str, profile: dict[str, Any]) -> dict[str, Any]:
    if not path.is_file():
        return {"file": str(path), "status": "FAIL", "errors": ["File not found"], "warnings": []}

    errors: list[str] = []
    warnings: list[str] = []

    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        gcode_entries = sorted(n for n in names if n.startswith("Metadata/plate_") and n.endswith(".gcode"))
        archive_type = "sliced_3mf" if gcode_entries else "geometry_or_project_3mf"
        if not gcode_entries:
            warnings.append("No Metadata/plate_*.gcode found (unsliced geometry/project 3MF; slice before printing).")

        root_model = "3D/3dmodel.model"
        if root_model not in names:
            errors.append("Missing 3D/3dmodel.model inside 3MF archive.")
            return {"file": str(path), "status": "FAIL", "errors": errors, "warnings": warnings}

        root_objs, build_items = parse_model_objects(zf.read(root_model))
        obj_settings, plate_count = parse_model_settings(zf)
        if gcode_entries and plate_count > len(gcode_entries):
            warnings.append(
                f"Partial multi-plate slice: {plate_count} plate(s) defined, {len(gcode_entries)} plate G-code file(s) present."
            )

        models_cache: dict[str, dict[str, dict[str, Any]]] = {root_model: root_objs}

        inspected_objects: list[dict[str, Any]] = []
        target_entries = build_items if build_items else [{"objectid": oid, "transform": None} for oid in root_objs]
        for idx, item in enumerate(target_entries):
            oid = item["objectid"]
            oset = obj_settings.get(oid, {})
            excluded_ids = oset.get("excluded_part_ids", set())
            pts, fuzzy_tris = collect_object_geometry(root_model, oid, models_cache, zf, excluded_ids)
            t_pts = apply_transform(pts, item["transform"])
            stats = bbox_stats(t_pts)
            obj_name = oset.get("name") or root_objs.get(oid, {}).get("name") or f"item_{idx}"
            if stats:
                entry: dict[str, Any] = {
                    "object_id": oid,
                    "name": obj_name,
                    **stats,
                    "modifier_parts": int(oset.get("modifier_parts", 0)),
                    "painted_fuzzy_triangles": int(fuzzy_tris),
                }
                if oset.get("fuzzy_skin_overrides"):
                    entry["fuzzy_skin_overrides"] = oset["fuzzy_skin_overrides"]
                inspected_objects.append(entry)

        single_env = profile["build_volume_mm"]
        shared_env = profile.get("dual_nozzle_shared_mm")
        for obj in inspected_objects:
            dims = obj["dimensions_mm"]
            if any(dims[i] > single_env[i] for i in range(3)):
                errors.append(
                    f"Object '{obj['name']}' dims {dims} mm exceed {profile['display_name']} build volume {single_env} mm."
                )
            elif profile.get("dual_nozzle") and shared_env and any(dims[i] > shared_env[i] for i in range(3)):
                warnings.append(
                    f"Object '{obj['name']}' dims {dims} mm exceed dual-nozzle shared area {shared_env} mm."
                )

        meta = extract_bambu_metadata(zf)
        if plate_count:
            meta["plate_count"] = plate_count
        ps = meta.get("project_settings", {})

        fuzzy = ps.get("fuzzy_skin")
        if fuzzy and str(fuzzy).lower() not in ("none", "0", "false", ""):
            warnings.append(
                f"Global fuzzy_skin='{fuzzy}' detected in project_settings; verify mating threads/grooves are masked."
            )

        ftypes = ps.get("filament_type") or []
        if isinstance(ftypes, list):
            norm_types = {str(t).upper() for t in ftypes if t}
            if any("PLA" in t for t in norm_types) and any("PETG" in t for t in norm_types):
                warnings.append(
                    f"Mixed PLA and PETG filaments detected ({ftypes}); verify intentional dual-nozzle isolation."
                )

    status = "FAIL" if errors else ("WARN" if warnings else "PASS")
    return {
        "file": str(path),
        "printer": printer_id,
        "status": status,
        "archive_type": archive_type,
        "gcode_plates": gcode_entries,
        "plate_count": plate_count or len(gcode_entries),
        "object_count": len(inspected_objects),
        "objects": inspected_objects,
        "metadata": meta,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Unpack and audit .3mf files for Bambu printing.")
    parser.add_argument("files", nargs="+", type=Path, help=".3mf file path(s) to audit.")
    parser.add_argument("--printer", default=None, help="Printer profile key from profiles/printers.json (default: h2d).")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    printer_id, profile = load_printer_profile(args.printer)
    results = [audit_3mf(p, printer_id, profile) for p in args.files]

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for r in results:
            print(f"[{r['status']}] {r['file']} ({r.get('archive_type', 'unknown')}, printer={r.get('printer', '')})")
            for obj in r.get("objects", []):
                extra = []
                if obj.get("modifier_parts"):
                    extra.append(f"mods={obj['modifier_parts']}")
                if obj.get("painted_fuzzy_triangles"):
                    extra.append(f"fuzzy_tris={obj['painted_fuzzy_triangles']}")
                extra_s = (" | " + " | ".join(extra)) if extra else ""
                print(
                    f"  obj[{obj['object_id']}] {obj['name']}: dims={obj['dimensions_mm']} mm | z_min={obj['z_min_mm']} mm{extra_s}"
                )
            ps = r.get("metadata", {}).get("project_settings", {})
            if ps:
                summary_keys = ["printer_model", "nozzle_diameter", "layer_height", "wall_loops", "sparse_infill_density", "fuzzy_skin", "filament_type"]
                compact = {k: ps[k] for k in summary_keys if k in ps}
                print(f"  settings: {json.dumps(compact, ensure_ascii=False)}")
            for err in r["errors"]:
                print(f"  ERROR: {err}")
            for warn in r["warnings"]:
                print(f"  WARN:  {warn}")

    return 1 if any(r["status"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
