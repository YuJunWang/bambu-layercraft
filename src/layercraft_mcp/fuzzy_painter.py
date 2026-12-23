"""Pure-stdlib surgical per-triangle Fuzzy Skin injector for Bambu .3mf files."""

from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

NON_NORMAL_SUBTYPES = {"modifier_part", "negative_part", "support_blocker", "support_enforcer"}
RE_VERTEX = re.compile(r'<vertex\s+x="([^"]+)"\s+y="([^"]+)"\s+z="([^"]+)"\s*/>')
RE_TRI = re.compile(r'<triangle\s+v1="(\d+)"\s+v2="(\d+)"\s+v3="(\d+)"([^/]*)/>')
RE_OBJ_BLOCK = re.compile(r'(<object\s+id="(\d+)"[^>]*>)(.*?)(</object>)', re.DOTALL)


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _parse_model_settings(zf: zipfile.ZipFile) -> tuple[dict[str, dict[str, Any]], str]:
    if "Metadata/model_settings.config" not in zf.namelist():
        return {}, ""
    raw = zf.read("Metadata/model_settings.config").decode("utf-8")
    root = ET.fromstring(raw)
    info: dict[str, dict[str, Any]] = {}
    for elem in root:
        if _strip_ns(elem.tag) != "object":
            continue
        oid = elem.attrib.get("id", "")
        name = ""
        excluded: set[str] = set()
        for child in elem:
            ctag = _strip_ns(child.tag)
            if ctag == "metadata" and child.attrib.get("key") == "name":
                name = child.attrib.get("value", "")
            elif ctag == "part":
                pid = child.attrib.get("id", "")
                st = child.attrib.get("subtype", "normal_part")
                if pid and st in NON_NORMAL_SUBTYPES:
                    excluded.add(pid)
        info[oid] = {"name": name, "excluded_part_ids": excluded}
    return info, raw


def _update_object_fuzzy_metadata(cfg_xml: str, target_oid: str, pt_dist: str, thick: str) -> str:
    pattern = re.compile(rf'(<object\s+id="{re.escape(target_oid)}"[^>]*>)(.*?)(</object>)', re.DOTALL)

    def repl(match: re.Match[str]) -> str:
        open_tag, body, close_tag = match.group(1), match.group(2), match.group(3)
        body = re.sub(r'\s*<metadata\s+key="fuzzy_skin_point_distance"\s+value="[^"]*"\s*/>\s*\n?', "\n", body)
        body = re.sub(r'\s*<metadata\s+key="fuzzy_skin_thickness"\s+value="[^"]*"\s*/>\s*\n?', "\n", body)
        inject = (
            f'    <metadata key="fuzzy_skin_point_distance" value="{pt_dist}"/>\n'
            f'    <metadata key="fuzzy_skin_thickness" value="{thick}"/>\n'
        )
        part_idx = body.find("<part ")
        if part_idx >= 0:
            line_start = body.rfind("\n", 0, part_idx) + 1
            body = body[:line_start] + inject + body[line_start:]
        else:
            body = "\n" + inject + body.lstrip("\n")
        return open_tag + body + close_tag

    updated, count = pattern.subn(repl, cfg_xml, count=1)
    return updated if count else cfg_xml


def _paint_single_object_xml(
    obj_body: str,
    z_min_mm: float,
    z_max_mm: float,
    max_abs_nz: float,
    min_radius_mm: float | None,
    outward_only: bool,
) -> tuple[str, int, int, float | None, float | None]:
    verts = [(float(m.group(1)), float(m.group(2)), float(m.group(3))) for m in RE_VERTEX.finditer(obj_body)]
    tris = [(int(m.group(1)), int(m.group(2)), int(m.group(3))) for m in RE_TRI.finditer(obj_body)]
    if not verts or not tris:
        return obj_body, 0, len(tris), None, None

    z0 = min(v[2] for v in verts)
    cx_off = 0.5 * (min(v[0] for v in verts) + max(v[0] for v in verts))
    cy_off = 0.5 * (min(v[1] for v in verts) + max(v[1] for v in verts))

    flags: list[bool] = []
    min_pz = float("inf")
    max_pz = float("-inf")

    for a, b, c in tris:
        va, vb, vc = verts[a], verts[b], verts[c]
        tri_z_min = min(va[2], vb[2], vc[2]) - z0
        tri_z_max = max(va[2], vb[2], vc[2]) - z0
        cx = (va[0] + vb[0] + vc[0]) / 3.0 - cx_off
        cy = (va[1] + vb[1] + vc[1]) / 3.0 - cy_off
        cz = (va[2] + vb[2] + vc[2]) / 3.0 - z0

        if cz < z_min_mm or cz > z_max_mm:
            flags.append(False)
            continue
        if tri_z_min < z_min_mm - 0.15 or tri_z_max > z_max_mm + 0.15:
            flags.append(False)
            continue

        ux, uy, uz = vb[0] - va[0], vb[1] - va[1], vb[2] - va[2]
        wx, wy, wz = vc[0] - va[0], vc[1] - va[1], vc[2] - va[2]
        nx = uy * wz - uz * wy
        ny = uz * wx - ux * wz
        nz = ux * wy - uy * wx
        mag = math.sqrt(nx * nx + ny * ny + nz * nz)
        if mag < 1e-12:
            flags.append(False)
            continue
        if abs(nz / mag) > max_abs_nz:
            flags.append(False)
            continue
        if min_radius_mm is not None and math.hypot(cx, cy) < min_radius_mm:
            flags.append(False)
            continue
        if outward_only and (cx * nx + cy * ny) <= 0.0:
            flags.append(False)
            continue

        flags.append(True)
        min_pz = min(min_pz, tri_z_min)
        max_pz = max(max_pz, tri_z_max)

    idx = 0

    def repl_tri(match: re.Match[str]) -> str:
        nonlocal idx
        a, b, c, rest = match.group(1), match.group(2), match.group(3), match.group(4)
        paint = flags[idx]
        idx += 1
        cleaned = re.sub(r'\s*paint_fuzzy_skin="[^"]*"', "", rest)
        if paint:
            return f'<triangle v1="{a}" v2="{b}" v3="{c}"{cleaned} paint_fuzzy_skin="4"/>'
        return f'<triangle v1="{a}" v2="{b}" v3="{c}"{cleaned}/>'

    new_body = RE_TRI.sub(repl_tri, obj_body)
    painted = sum(flags)
    if painted == 0:
        return new_body, 0, len(tris), None, None
    return new_body, painted, len(tris), round(min_pz, 3), round(max_pz, 3)


def paint_3mf_fuzzy_zone(
    input_path: str | Path,
    output_path: str | Path,
    z_min_mm: float,
    z_max_mm: float,
    point_distance_mm: float = 0.30,
    thickness_mm: float = 0.12,
    max_abs_nz: float = 0.20,
    min_radius_mm: float | None = None,
    outward_only: bool = True,
    object_name: str | None = None,
) -> dict[str, Any]:
    src = Path(input_path)
    dst = Path(output_path)
    if not src.is_file():
        raise FileNotFoundError(f"Input .3mf not found: {src}")
    if z_max_mm < z_min_mm:
        raise ValueError("z_max_mm must be >= z_min_mm")

    with zipfile.ZipFile(src, "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}
        obj_settings, cfg_xml = _parse_model_settings(zin)

    if "3D/3dmodel.model" not in entries:
        raise ValueError("Invalid .3mf archive: missing 3D/3dmodel.model")

    # Map root object id -> list of (model_file_path, mesh_object_id) for normal parts only
    root_xml_bytes = entries["3D/3dmodel.model"]
    root_tree = ET.fromstring(root_xml_bytes)
    targets_by_file: dict[str, list[tuple[str, str]]] = {}
    root_names: dict[str, str] = {}

    for elem in root_tree.iter():
        if _strip_ns(elem.tag) != "object":
            continue
        oid = elem.attrib.get("id", "")
        rname = obj_settings.get(oid, {}).get("name") or elem.attrib.get("name", "")
        root_names[oid] = rname
        if object_name and rname != object_name:
            continue
        excluded = obj_settings.get(oid, {}).get("excluded_part_ids", set())
        comps = [c for c in elem.iter() if _strip_ns(c.tag) == "component"]
        if comps:
            for c in comps:
                cid = c.attrib.get("objectid", "")
                if cid in excluded:
                    continue
                cpath = "3D/3dmodel.model"
                for k, v in c.attrib.items():
                    if _strip_ns(k) == "path":
                        cpath = v.lstrip("/")
                targets_by_file.setdefault(cpath, []).append((oid, cid))
        else:
            targets_by_file.setdefault("3D/3dmodel.model", []).append((oid, oid))

    pt_str = str(point_distance_mm)
    th_str = str(thickness_mm)
    painted_report: list[dict[str, Any]] = []
    touched_root_oids: set[str] = set()
    total_painted = 0

    for file_path, pairs in targets_by_file.items():
        if file_path not in entries:
            continue
        text = entries[file_path].decode("utf-8")
        pair_map = {mesh_id: root_oid for root_oid, mesh_id in pairs}

        def repl_obj(match: re.Match[str]) -> str:
            nonlocal total_painted
            open_tag, oid, body, close_tag = match.group(1), match.group(2), match.group(3), match.group(4)
            if oid not in pair_map:
                return match.group(0)
            new_body, painted, total_tris, min_pz, max_pz = _paint_single_object_xml(
                body,
                z_min_mm=z_min_mm,
                z_max_mm=z_max_mm,
                max_abs_nz=max_abs_nz,
                min_radius_mm=min_radius_mm,
                outward_only=outward_only,
            )
            root_oid = pair_map[oid]
            touched_root_oids.add(root_oid)
            total_painted += painted
            painted_report.append({
                "root_object_id": root_oid,
                "object_name": root_names.get(root_oid, root_oid),
                "model_file": file_path,
                "mesh_object_id": oid,
                "total_triangles": total_tris,
                "painted_triangles": painted,
                "painted_z_range_mm": [min_pz, max_pz] if painted > 0 else None,
            })
            return open_tag + new_body + close_tag

        updated_text = RE_OBJ_BLOCK.sub(repl_obj, text)
        ET.fromstring(updated_text)  # validate XML
        entries[file_path] = updated_text.encode("utf-8")

    # Keep global fuzzy_skin off so painted masks stay surgical
    if "Metadata/project_settings.config" in entries:
        try:
            proj = json.loads(entries["Metadata/project_settings.config"].decode("utf-8"))
            proj["fuzzy_skin"] = "none"
            entries["Metadata/project_settings.config"] = json.dumps(proj, indent=4).encode("utf-8")
        except Exception:
            pass

    if cfg_xml and touched_root_oids:
        for roid in sorted(touched_root_oids):
            cfg_xml = _update_object_fuzzy_metadata(cfg_xml, roid, pt_str, th_str)
        ET.fromstring(cfg_xml)
        entries["Metadata/model_settings.config"] = cfg_xml.encode("utf-8")

    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in entries.items():
            zout.writestr(name, data)

    return {
        "input_path": str(src.resolve()),
        "output_path": str(dst.resolve()),
        "global_fuzzy_skin": "none",
        "fuzzy_settings": {
            "fuzzy_skin_point_distance": point_distance_mm,
            "fuzzy_skin_thickness": thickness_mm,
        },
        "total_painted_triangles": total_painted,
        "objects_painted": painted_report,
    }
