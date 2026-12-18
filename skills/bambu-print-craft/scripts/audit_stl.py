#!/usr/bin/env python3
"""Deterministic STL audit gate for Code-CAD 3D printing workflows."""

from __future__ import annotations

import argparse
import json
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

    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    face_count = 0

    if is_ascii:
        text = raw.decode("utf-8", errors="ignore")
        for line in text.splitlines():
            parts = line.strip().split()
            if len(parts) == 4 and parts[0].lower() == "vertex":
                xs.append(float(parts[1]))
                ys.append(float(parts[2]))
                zs.append(float(parts[3]))
        face_count = len(xs) // 3
    else:
        if len(raw) < 84:
            raise ValueError("STL file too small to be valid binary STL.")
        face_count = struct.unpack("<I", raw[80:84])[0]
        expected = 84 + face_count * 50
        if len(raw) < expected:
            raise ValueError(f"Truncated binary STL: expected {expected} bytes, got {len(raw)}.")
        offset = 84
        for _ in range(face_count):
            coords = struct.unpack_from("<9f", raw, offset + 12)
            xs.extend((coords[0], coords[3], coords[6]))
            ys.extend((coords[1], coords[4], coords[7]))
            zs.extend((coords[2], coords[5], coords[8]))
            offset += 50

    if not xs:
        raise ValueError("STL contains no vertices.")

    bounds = [[min(xs), min(ys), min(zs)], [max(xs), max(ys), max(zs)]]
    return {
        "backend": "stdlib",
        "faces": face_count,
        "vertices": None,
        "watertight": None,
        "is_volume": None,
        "volume_mm3": None,
        "bounds": bounds,
    }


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
        return {
            "backend": "trimesh",
            "faces": int(len(mesh.faces)),
            "vertices": int(len(mesh.vertices)),
            "watertight": bool(mesh.is_watertight),
            "is_volume": bool(mesh.is_volume),
            "volume_mm3": round(float(mesh.volume), 3) if mesh.is_watertight else None,
            "bounds": [[round(float(v), 4) for v in row] for row in bounds],
        }
    except ImportError:
        return parse_stl_stdlib(path)


def audit_one(path: Path, printer_id: str, profile: dict[str, Any], z_tol: float, dual_nozzle: bool) -> dict[str, Any]:
    if not path.is_file():
        return {"file": str(path), "status": "FAIL", "errors": ["File not found"], "warnings": []}

    info = inspect_stl(path)
    bmin, bmax = info["bounds"]
    dims = [round(bmax[i] - bmin[i], 3) for i in range(3)]
    z_min = round(bmin[2], 4)

    errors: list[str] = []
    warnings: list[str] = []

    if info["watertight"] is False:
        errors.append("Mesh is NOT watertight (non-manifold or open edges).")
    elif info["watertight"] is None:
        warnings.append("trimesh not installed; watertightness could not be verified.")

    if info["is_volume"] is False:
        errors.append("Mesh failed is_volume check (inverted normals or self-intersection).")

    max_dim = max(dims)
    if max_dim < 1.0:
        warnings.append(f"Max dimension is {max_dim} mm (< 1 mm); verify units are millimeters, not meters/inches.")

    if abs(z_min) > z_tol:
        warnings.append(f"Part is not seated on bed: z_min = {z_min} mm (tolerance +/-{z_tol} mm).")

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
        "volume_mm3": info["volume_mm3"],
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
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    printer_id, profile = load_printer_profile(args.printer)
    results = [audit_one(p, printer_id, profile, args.z_tol, args.dual_nozzle) for p in args.files]

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for r in results:
            print(f"[{r['status']}] {r['file']} ({r.get('printer', '')})")
            if "dimensions_mm" in r:
                print(
                    f"  dims={r['dimensions_mm']} mm | z_min={r['z_min_mm']} mm | "
                    f"faces={r['faces']} | watertight={r['watertight']} | is_volume={r['is_volume']}"
                )
            for err in r["errors"]:
                print(f"  ERROR: {err}")
            for warn in r["warnings"]:
                print(f"  WARN:  {warn}")

    return 1 if any(r["status"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
