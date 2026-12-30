#!/usr/bin/env python3
"""Deterministic STL audit gate for Code-CAD 3D printing workflows."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path
from typing import Any


def load_printer_profile(printer_id: str | None) -> tuple[str, dict[str, Any]]:
    profiles_path = Path(__file__).resolve().parent.parent / "profiles" / "printers.json"
    data = json.loads(profiles_path.read_text(encoding="utf-8"))
    pid = printer_id or data.get("default_printer", "h2d")
    printers = data.get("printers", {})
    if pid not in printers:
        available = ", ".join(sorted(printers.keys()))
        raise ValueError(f"Unknown printer profile '{pid}'. Available: {available}")
    return pid, printers[pid]


def parse_stl_stdlib(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    is_ascii = False
    if raw[:5].lower() == b"solid" and len(raw) >= 84:
        tri_count = struct.unpack("<I", raw[80:84])[0]
        if 84 + tri_count * 50 != len(raw):
            is_ascii = True
    elif raw[:5].lower() == b"solid":
        is_ascii = True

    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = []
    if is_ascii:
        text = raw.decode("utf-8", errors="ignore")
        cur: list[tuple[float, float, float]] = []
        for line in text.splitlines():
            parts = line.strip().split()
            if len(parts) == 4 and parts[0].lower() == "vertex":
                cur.append((float(parts[1]), float(parts[2]), float(parts[3])))
                if len(cur) == 3:
                    tris.append((cur[0], cur[1], cur[2]))
                    cur = []
    else:
        if len(raw) < 84:
            raise ValueError("STL file too small to be valid binary STL.")
        face_count = struct.unpack("<I", raw[80:84])[0]
        expected = 84 + face_count * 50
        if len(raw) < expected:
            raise ValueError(f"Truncated binary STL: expected {expected} bytes, got {len(raw)}.")
        offset = 84
        for _ in range(face_count):
            c = struct.unpack_from("<9f", raw, offset + 12)
            tris.append(((c[0], c[1], c[2]), (c[3], c[4], c[5]), (c[6], c[7], c[8])))
            offset += 50

    if not tris:
        raise ValueError("STL contains no vertices.")

    xs = [p[0] for t in tris for p in t]
    ys = [p[1] for t in tris for p in t]
    zs = [p[2] for t in tris for p in t]
    z_min = min(zs)
    bounds = [[min(xs), min(ys), z_min], [max(xs), max(ys), max(zs)]]

    bed_area = 0.0
    for a, b, c in tris:
        z_center = (a[2] + b[2] + c[2]) / 3.0
        if z_center > z_min + 0.05:
            continue
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        mag = math.sqrt(nx * nx + ny * ny + nz * nz)
        if mag > 1e-12 and (nz / mag) < -0.95:
            bed_area += 0.5 * mag

    return {
        "backend": "stdlib",
        "faces": len(tris),
        "vertices": None,
        "watertight": None,
        "is_volume": None,
        "components": None,
        "volume_mm3": None,
        "bed_contact_area_mm2": round(bed_area, 3),
        "bounds": bounds,
    }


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


def inspect_stl(path: Path) -> dict[str, Any]:
    try:
        import trimesh  # type: ignore

        loaded = trimesh.load(str(path), force="mesh")
        if hasattr(loaded, "geometry") and not hasattr(loaded, "faces"):
            meshes = list(loaded.geometry.values())
            if not meshes:
                raise ValueError("Empty scene in STL.")
            mesh = trimesh.util.concatenate(meshes)
        else:
            mesh = loaded
        bounds = mesh.bounds.tolist()
        z_min = float(bounds[0][2])
        bottom_mask = (mesh.triangles_center[:, 2] <= z_min + 0.05) & (mesh.face_normals[:, 2] < -0.95)
        bed_area = float(mesh.area_faces[bottom_mask].sum())
        try:
            components = int(len(mesh.split(only_watertight=False)))
        except (ImportError, ModuleNotFoundError):
            components = _count_components(mesh.faces)
        return {
            "backend": "trimesh",
            "faces": int(len(mesh.faces)),
            "vertices": int(len(mesh.vertices)),
            "watertight": bool(mesh.is_watertight),
            "is_volume": bool(mesh.is_volume),
            "components": components,
            "volume_mm3": round(float(mesh.volume), 3) if mesh.is_watertight else None,
            "bed_contact_area_mm2": round(bed_area, 3),
            "bounds": [[round(float(v), 4) for v in row] for row in bounds],
        }
    except ImportError:
        return parse_stl_stdlib(path)


def audit_one(
    path: Path,
    printer_id: str,
    profile: dict[str, Any],
    z_tol: float,
    dual_nozzle: bool,
    min_bed_area: float | None,
    expect_single_body: bool,
) -> dict[str, Any]:
    if not path.is_file():
        return {"file": str(path), "status": "FAIL", "errors": ["File not found"], "warnings": []}

    info = inspect_stl(path)
    bmin, bmax = info["bounds"]
    dims = [round(bmax[i] - bmin[i], 3) for i in range(3)]
    z_min = round(bmin[2], 4)
    bed_area = info["bed_contact_area_mm2"]
    components = info["components"]

    errors: list[str] = []
    warnings: list[str] = []

    if info["watertight"] is False:
        errors.append("Mesh is NOT watertight (non-manifold or open edges).")
    elif info["watertight"] is None:
        warnings.append("trimesh not installed; watertightness and component count could not be verified.")

    if info["is_volume"] is False:
        errors.append("Mesh failed is_volume check (inverted normals or self-intersection).")

    if expect_single_body and components is not None and components > 1:
        errors.append(f"Expected 1 solid body, got {components} disconnected components.")

    max_dim = max(dims)
    if max_dim < 1.0:
        warnings.append(f"Max dimension is {max_dim} mm (< 1 mm); verify units are millimeters, not meters/inches.")

    if abs(z_min) > z_tol:
        warnings.append(f"Part is not seated on bed: z_min = {z_min} mm (tolerance +/-{z_tol} mm).")

    if min_bed_area is not None and bed_area < min_bed_area:
        warnings.append(
            f"Bed contact area {bed_area:.1f} mm2 is below requested minimum {min_bed_area:.1f} mm2; consider a brim."
        )
    elif min_bed_area is None and dims[2] >= 40.0 and bed_area < 150.0:
        warnings.append(
            f"Tall part (Z={dims[2]} mm) has small bed contact area ({bed_area:.1f} mm2 < 150 mm2); consider a brim."
        )

    single_env = profile["build_volume_mm"]
    if any(dims[i] > single_env[i] for i in range(3)):
        errors.append(
            f"Dimensions {dims} mm exceed {profile['display_name']} build volume {single_env} mm."
        )
    elif profile.get("dual_nozzle") and "dual_nozzle_shared_mm" in profile:
        shared_env = profile["dual_nozzle_shared_mm"]
        if any(dims[i] > shared_env[i] for i in range(3)):
            msg = (
                f"Dimensions {dims} mm exceed dual-nozzle shared area {shared_env} mm "
                f"(fits single-nozzle {single_env} mm only)."
            )
            if dual_nozzle:
                errors.append(msg)
            else:
                warnings.append(msg)

    status = "FAIL" if errors else ("WARN" if warnings else "PASS")
    return {
        "file": str(path),
        "printer": printer_id,
        "status": status,
        "backend": info["backend"],
        "faces": info["faces"],
        "vertices": info["vertices"],
        "watertight": info["watertight"],
        "is_volume": info["is_volume"],
        "components": components,
        "volume_mm3": info["volume_mm3"],
        "bed_contact_area_mm2": bed_area,
        "dimensions_mm": dims,
        "z_min_mm": z_min,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit STL files for Bambu 3D printing readiness.")
    parser.add_argument("files", nargs="+", type=Path, help="STL file path(s) to audit.")
    parser.add_argument("--printer", default=None, help="Printer profile key from profiles/printers.json (default: h2d).")
    parser.add_argument("--dual-nozzle", action="store_true", help="Enforce dual-nozzle shared build volume.")
    parser.add_argument("--z-tol", type=float, default=0.1, help="Allowed |z_min| tolerance in mm (default: 0.1).")
    parser.add_argument("--min-bed-area", type=float, default=None, help="Warn if bed contact area < value (mm2).")
    parser.add_argument("--expect-single-body", action="store_true", help="Fail if mesh has > 1 disconnected component.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    printer_id, profile = load_printer_profile(args.printer)
    results = [
        audit_one(p, printer_id, profile, args.z_tol, args.dual_nozzle, args.min_bed_area, args.expect_single_body)
        for p in args.files
    ]

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for r in results:
            print(f"[{r['status']}] {r['file']} ({r.get('printer', '')})")
            if "dimensions_mm" in r:
                print(
                    f"  dims={r['dimensions_mm']} mm | z_min={r['z_min_mm']} mm | "
                    f"bed_area={r['bed_contact_area_mm2']} mm2 | comps={r['components']} | "
                    f"faces={r['faces']} | watertight={r['watertight']} | is_volume={r['is_volume']}"
                )
            for err in r["errors"]:
                print(f"  ERROR: {err}")
            for warn in r["warnings"]:
                print(f"  WARN:  {warn}")

    return 1 if any(r["status"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
