#!/usr/bin/env python3
"""Reverse-engineering geometry diagnostics for existing .3mf files (stdlib + optional trimesh).

Reports per printable object (in bed orientation, skipping modifiers/blockers/negative parts):
  - bounding dimensions, vertex/triangle counts, bed contact area
  - >45° and >60° overhang areas and Z-band overhang hotspot map
  - optional trimesh watertightness, oriented-volume check, volume (mm³), and component count
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

SKIP_SUBTYPES = {"modifier_part", "support_blocker", "support_enforcer", "negative_part"}
IDENTITY = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0)


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _attr(elem: ET.Element, name: str, default: str | None = None) -> str | None:
    if name in elem.attrib:
        return elem.attrib[name]
    for k, v in elem.attrib.items():
        if _local_tag(k) == name:
            return v
    return default


def _parse_tf(raw: str | None) -> tuple[float, ...]:
    if not raw:
        return IDENTITY
    vals = [float(x) for x in raw.split()]
    return tuple(vals) if len(vals) == 12 else IDENTITY


def _compose_tf(parent: tuple[float, ...], child: tuple[float, ...]) -> tuple[float, ...]:
    # 3MF 4x3 column-vector transform: p' = M_p * (M_c * p)
    p0, p1, p2, p3, p4, p5, p6, p7, p8, p9, p10, p11 = parent
    c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11 = child
    return (
        p0 * c0 + p3 * c1 + p6 * c2,
        p1 * c0 + p4 * c1 + p7 * c2,
        p2 * c0 + p5 * c1 + p8 * c2,
        p0 * c3 + p3 * c4 + p6 * c5,
        p1 * c3 + p4 * c4 + p7 * c5,
        p2 * c3 + p5 * c4 + p8 * c5,
        p0 * c6 + p3 * c7 + p6 * c8,
        p1 * c6 + p4 * c7 + p7 * c8,
        p2 * c6 + p5 * c7 + p8 * c8,
        p0 * c9 + p3 * c10 + p6 * c11 + p9,
        p1 * c9 + p4 * c10 + p7 * c11 + p10,
        p2 * c9 + p5 * c10 + p8 * c11 + p11,
    )


def _apply_tf(v: tuple[float, float, float], m: tuple[float, ...]) -> tuple[float, float, float]:
    x, y, z = v
    return (
        m[0] * x + m[3] * y + m[6] * z + m[9],
        m[1] * x + m[4] * y + m[7] * z + m11_or_m10(m, 10),
        m[2] * x + m[5] * y + m[8] * z + m[11],
    )


def m11_or_m10(m: tuple[float, ...], idx: int) -> float:
    return m[idx]


def _parse_model_settings(zf: zipfile.ZipFile) -> tuple[dict[str, str], dict[tuple[str, str], str]]:
    obj_names: dict[str, str] = {}
    part_subtypes: dict[tuple[str, str], str] = {}
    if "Metadata/model_settings.config" not in zf.namelist():
        return obj_names, part_subtypes
    root = ET.fromstring(zf.read("Metadata/model_settings.config"))
    for obj in root.findall("object"):
        oid = obj.attrib.get("id", "")
        for meta in obj.findall("metadata"):
            if meta.attrib.get("key") == "name" and meta.attrib.get("value"):
                obj_names[oid] = meta.attrib["value"]
        for part in obj.findall("part"):
            pid = part.attrib.get("id", "")
            sub = part.attrib.get("subtype", "normal_part")
            part_subtypes[(oid, pid)] = sub
    return obj_names, part_subtypes


def _load_model_xml(zf: zipfile.ZipFile, model_path: str, cache: dict[str, ET.Element]) -> ET.Element | None:
    norm = model_path.lstrip("/")
    if norm in cache:
        return cache[norm]
    if norm not in zf.namelist():
        return None
    root = ET.fromstring(zf.read(norm))
    cache[norm] = root
    return root


def _extract_object_elements(model_root: ET.Element) -> dict[str, ET.Element]:
    out: dict[str, ET.Element] = {}
    for elem in model_root.iter():
        if _local_tag(elem.tag) == "object":
            oid = _attr(elem, "id")
            if oid:
                out[oid] = elem
    return out


def _mesh_from_object(
    obj_elem: ET.Element,
    tf: tuple[float, ...],
) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    verts: list[tuple[float, float, float]] = []
    tris: list[tuple[int, int, int]] = []
    for child in obj_elem:
        if _local_tag(child.tag) == "mesh":
            for sub in child:
                st = _local_tag(sub.tag)
                if st == "vertices":
                    for v in sub:
                        if _local_tag(v.tag) == "vertex":
                            vx = float(v.attrib["x"])
                            vy = float(v.attrib["y"])
                            vz = float(v.attrib["z"])
                            verts.append(
                                (
                                    tf[0] * vx + tf[3] * vy + tf[6] * vz + tf[9],
                                    tf[1] * vx + tf[4] * vy + tf[7] * vz + tf[10],
                                    tf[2] * vx + tf[5] * vy + tf[8] * vz + tf[11],
                                )
                            )
                elif st == "triangles":
                    for t in sub:
                        if _local_tag(t.tag) == "triangle":
                            tris.append((int(t.attrib["v1"]), int(t.attrib["v2"]), int(t.attrib["v3"])))
    return verts, tris


def _collect_printable_meshes(
    zf: zipfile.ZipFile,
    xml_cache: dict[str, ET.Element],
    parent_oid: str,
    model_path: str,
    obj_id: str,
    tf: tuple[float, ...],
    part_subtypes: dict[tuple[str, str], str],
    out_verts: list[tuple[float, float, float]],
    out_tris: list[tuple[int, int, int]],
) -> int:
    if part_subtypes.get((parent_oid, obj_id)) in SKIP_SUBTYPES:
        return 0
    mroot = _load_model_xml(zf, model_path, xml_cache)
    if mroot is None:
        return 0
    objs = _extract_object_elements(mroot)
    obj = objs.get(obj_id)
    if obj is None:
        return 0

    parts = 0
    v_off = len(out_verts)
    verts, tris = _mesh_from_object(obj, tf)
    if tris:
        out_verts.extend(verts)
        out_tris.extend((a + v_off, b + v_off, c + v_off) for a, b, c in tris)
        parts += 1

    for child in obj:
        if _local_tag(child.tag) == "components":
            for comp in child:
                if _local_tag(comp.tag) != "component":
                    continue
                c_path = _attr(comp, "path") or model_path
                c_oid = _attr(comp, "objectid") or ""
                c_tf = _compose_tf(tf, _parse_tf(_attr(comp, "transform")))
                parts += _collect_printable_meshes(
                    zf, xml_cache, parent_oid, c_path, c_oid, c_tf, part_subtypes, out_verts, out_tris
                )
    return parts


def _count_components(faces: Any) -> int:
    """Zero-dependency union-find connected-component counter over triangle vertex indices."""
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        root = x
        while parent.get(root, root) != root:
            root = parent[root]
        while parent.get(x, x) != root:
            nxt = parent[x]
            parent[x] = root
            x = nxt
        return root

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for tri in faces:
        a, b, c = int(tri[0]), int(tri[1]), int(tri[2])
        if a not in parent:
            parent[a] = a
        if b not in parent:
            parent[b] = b
        if c not in parent:
            parent[c] = c
        union(a, b)
        union(b, c)
    return len({find(v) for v in parent})


def _analyze_geometry(
    verts: list[tuple[float, float, float]],
    tris: list[tuple[int, int, int]],
    z_band_mm: float,
) -> dict[str, Any]:
    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    zs = [v[2] for v in verts]
    z_min = min(zs)
    shifted_verts = [(x, y, z - z_min) for x, y, z in verts]
    dims = [round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3), round(max(zs) - z_min, 3)]

    bed_area = 0.0
    oh45_area = 0.0
    oh60_area = 0.0
    bands: dict[int, list[float]] = defaultdict(lambda: [0.0, 1e9, -1e9, 1e9, -1e9])

    for i0, i1, i2 in tris:
        p0, p1, p2 = shifted_verts[i0], shifted_verts[i1], shifted_verts[i2]
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        twice_area = math.sqrt(nx * nx + ny * ny + nz * nz)
        if twice_area <= 1e-12:
            continue
        area = 0.5 * twice_area
        if p0[2] < 0.25 and p1[2] < 0.25 and p2[2] < 0.25:
            bed_area += area
        cz = (p0[2] + p1[2] + p2[2]) / 3.0
        nz_u = nz / twice_area
        if cz > 0.5 and nz_u < -0.70710678:
            oh45_area += area
            if nz_u < -0.86602540:
                oh60_area += area
            b_idx = int(cz // z_band_mm)
            cx = (p0[0] + p1[0] + p2[0]) / 3.0
            cy = (p0[1] + p1[1] + p2[1]) / 3.0
            rec = bands[b_idx]
            rec[0] += area
            rec[1] = min(rec[1], cx)
            rec[2] = max(rec[2], cx)
            rec[3] = min(rec[3], cy)
            rec[4] = max(rec[4], cy)

    z_bands = []
    for b_idx in sorted(bands):
        area, xmin, xmax, ymin, ymax = bands[b_idx]
        if area >= 5.0:
            z_bands.append(
                {
                    "z_range_mm": [round(b_idx * z_band_mm, 1), round((b_idx + 1) * z_band_mm, 1)],
                    "area_gt45_mm2": round(area, 1),
                    "x_range_mm": [round(xmin, 1), round(xmax, 1)],
                    "y_range_mm": [round(ymin, 1), round(ymax, 1)],
                }
            )

    result: dict[str, Any] = {
        "backend": "stdlib",
        "vertex_count": len(verts),
        "triangle_count": len(tris),
        "dimensions_mm": dims,
        "bed_contact_area_mm2": round(bed_area, 1),
        "overhang_gt45_area_mm2": round(oh45_area, 1),
        "overhang_gt60_area_mm2": round(oh60_area, 1),
        "overhang_z_bands": z_bands,
        "watertight": None,
        "is_volume": None,
        "volume_mm3": None,
        "components": None,
    }

    try:
        import trimesh  # type: ignore

        tm = trimesh.Trimesh(vertices=shifted_verts, faces=tris, process=True)
        result["backend"] = "trimesh"
        result["watertight"] = bool(tm.is_watertight)
        result["is_volume"] = bool(tm.is_volume)
        result["volume_mm3"] = round(float(abs(tm.volume)), 1)
        try:
            result["components"] = int(len(tm.split(only_watertight=False)))
        except (ImportError, ModuleNotFoundError):
            result["components"] = _count_components(tm.faces)
    except ImportError:
        pass

    return result


def inspect_3mf(path: Path, z_band_mm: float = 20.0) -> dict[str, Any]:
    if not path.is_file():
        return {"file": str(path), "status": "FAIL", "objects": [], "errors": ["File not found"]}

    xml_cache: dict[str, ET.Element] = {}
    objects_out: list[dict[str, Any]] = []
    with zipfile.ZipFile(path, "r") as zf:
        obj_names, part_subtypes = _parse_model_settings(zf)
        root = _load_model_xml(zf, "3D/3dmodel.model", xml_cache)
        if root is None:
            return {"file": str(path), "status": "FAIL", "objects": [], "errors": ["Missing 3D/3dmodel.model"]}

        build_items: list[tuple[str, tuple[float, ...]]] = []
        for elem in root.iter():
            if _local_tag(elem.tag) == "item":
                oid = _attr(elem, "objectid")
                if oid:
                    build_items.append((oid, _parse_tf(_attr(elem, "transform"))))

        if not build_items:
            for oid in _extract_object_elements(root):
                build_items.append((oid, IDENTITY))

        for oid, item_tf in build_items:
            verts: list[tuple[float, float, float]] = []
            tris: list[tuple[int, int, int]] = []
            part_count = _collect_printable_meshes(
                zf, xml_cache, oid, "3D/3dmodel.model", oid, item_tf, part_subtypes, verts, tris
            )
            if not tris:
                continue
            geom = _analyze_geometry(verts, tris, z_band_mm)
            entry = {
                "object_id": oid,
                "name": obj_names.get(oid, f"object_{oid}"),
                "part_count": part_count,
                **geom,
            }
            objects_out.append(entry)

    return {
        "file": str(path),
        "status": "OK",
        "object_count": len(objects_out),
        "z_band_mm": z_band_mm,
        "objects": objects_out,
        "errors": [],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect .3mf mesh integrity and Z-band overhang hotspots.")
    parser.add_argument("file", type=Path, help=".3mf file to inspect.")
    parser.add_argument("--z-band", type=float, default=20.0, help="Z-band height in mm for overhang grouping.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    res = inspect_3mf(args.file, z_band_mm=args.z_band)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(f"[{res['status']}] {res['file']} ({res.get('object_count', 0)} objects)")
        for o in res["objects"]:
            print(
                f"  id={o['object_id']} {o['name']}: dims={o['dimensions_mm']} "
                f"wt={o['watertight']} comps={o['components']} "
                f"oh45={o['overhang_gt45_area_mm2']}mm2 oh60={o['overhang_gt60_area_mm2']}mm2"
            )
            for b in o["overhang_z_bands"]:
                print(f"    Z={b['z_range_mm']}: {b['area_gt45_mm2']} mm2")
        for err in res["errors"]:
            print(f"  ERROR: {err}")
    return 1 if res["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
