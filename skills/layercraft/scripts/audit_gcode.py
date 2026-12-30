#!/usr/bin/env python3
"""Deterministic G-code audit gate (stdlib only) for sliced Bambu .3mf or raw .gcode."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

RE_LAYER = re.compile(r"^;\s*layer num/total_layer_count:\s*(\d+)/(\d+)", re.IGNORECASE)
RE_CURA_LAYER = re.compile(r"^;LAYER:(\d+)")
RE_Z_HEADER = re.compile(r"^;\s*Z_HEIGHT:\s*([-\d.]+)", re.IGNORECASE)
RE_FEATURE = re.compile(r"^;\s*FEATURE:\s*(.+)$", re.IGNORECASE)
RE_TEMP = re.compile(r"^(M104|M109|M140|M190)\b.*?S([-\d.]+)", re.IGNORECASE)
RE_X = re.compile(r"\bX([-\d.]+)")
RE_Y = re.compile(r"\bY([-\d.]+)")
RE_Z = re.compile(r"\bZ([-\d.]+)")
RE_E = re.compile(r"\bE([+-]?(?:\d+\.?\d*|\.\d+))")


def _signed_angle_diff_deg(a: float, b: float) -> float:
    """Signed shortest angle difference (a - b) in (-180, 180]."""
    return ((a - b + 180.0) % 360.0) - 180.0


def _z_range(layers: set[int], layer_z: dict[int, float]) -> list[float] | None:
    vals = [layer_z[lyr] for lyr in sorted(layers) if lyr in layer_z]
    if not vals:
        return None
    return [round(min(vals), 3), round(max(vals), 3)]


def analyze_gcode_text(gc_text: str, check_z: list[float]) -> dict[str, Any]:
    features: Counter[str] = Counter()
    bridge_angles: Counter[int] = Counter()
    layer_z: dict[int, float] = {}
    layer_ext_segs: Counter[int] = Counter()
    layer_features: dict[int, set[str]] = {}
    layer_jitter: Counter[int] = Counter()
    support_layers: set[int] = set()
    support_interface_layers: set[int] = set()

    nozzle_max = 0.0
    bed_max = 0.0
    total_layers = 0
    cur_layer = 0
    cur_feat = ""
    last_xy: tuple[float, float] | None = None
    prev_outer_angle: float | None = None
    prev_outer_turn_sign = 0
    prev_outer_layer = -1

    for raw_line in gc_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith(";"):
            ml = RE_LAYER.match(line)
            if ml:
                cur_layer = int(ml.group(1))
                total_layers = max(total_layers, int(ml.group(2)), cur_layer)
                prev_outer_angle = None
                prev_outer_turn_sign = 0
                continue
            mc = RE_CURA_LAYER.match(line)
            if mc:
                cur_layer = int(mc.group(1)) + 1
                total_layers = max(total_layers, cur_layer)
                prev_outer_angle = None
                prev_outer_turn_sign = 0
                continue
            mz = RE_Z_HEADER.match(line)
            if mz and cur_layer > 0:
                layer_z[cur_layer] = float(mz.group(1))
                continue
            mf = RE_FEATURE.match(line)
            if mf:
                cur_feat = mf.group(1).strip()
                features[cur_feat] += 1
                if cur_layer > 0:
                    layer_features.setdefault(cur_layer, set()).add(cur_feat)
                    if cur_feat == "Support":
                        support_layers.add(cur_layer)
                    elif cur_feat == "Support interface":
                        support_interface_layers.add(cur_layer)
                if cur_feat != "Outer wall":
                    prev_outer_angle = None
                    prev_outer_turn_sign = 0
            continue

        code_part = line.split(";", 1)[0].strip()
        if not code_part:
            continue

        mt = RE_TEMP.match(code_part)
        if mt:
            cmd = mt.group(1).upper()
            temp = float(mt.group(2))
            if temp > 0.0:
                if cmd in ("M104", "M109"):
                    nozzle_max = max(nozzle_max, temp)
                else:
                    bed_max = max(bed_max, temp)
            continue

        if code_part.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            mz_mv = RE_Z.search(code_part)
            if mz_mv and cur_layer > 0 and cur_layer not in layer_z:
                layer_z[cur_layer] = float(mz_mv.group(1))

            mx = RE_X.search(code_part)
            my = RE_Y.search(code_part)
            me = RE_E.search(code_part)
            extruding = (me is not None) and (float(me.group(1)) > 0.0) and (not code_part.startswith("G0 "))

            if mx and my:
                nx, ny = float(mx.group(1)), float(my.group(1))
                if last_xy is not None and extruding:
                    ax, ay = last_xy
                    dx, dy = nx - ax, ny - ay
                    seg_len = math.hypot(dx, dy)
                    if seg_len > 1e-5:
                        if cur_layer > 0:
                            layer_ext_segs[cur_layer] += 1
                        if cur_feat == "Bridge" and seg_len >= 0.8:
                            ang = int(round((math.degrees(math.atan2(dy, dx)) % 180.0) / 5.0) * 5) % 180
                            bridge_angles[ang] += 1
                        if cur_feat == "Outer wall" and 0.12 <= seg_len <= 0.85:
                            ang_full = math.degrees(math.atan2(dy, dx))
                            if prev_outer_layer == cur_layer and prev_outer_angle is not None:
                                signed_diff = _signed_angle_diff_deg(ang_full, prev_outer_angle)
                                if abs(signed_diff) > 15.0 and prev_outer_turn_sign != 0 and (signed_diff * prev_outer_turn_sign) < 0:
                                    layer_jitter[cur_layer] += 1
                                if abs(signed_diff) > 5.0:
                                    prev_outer_turn_sign = 1 if signed_diff > 0 else -1
                            else:
                                prev_outer_turn_sign = 0
                            prev_outer_angle = ang_full
                            prev_outer_layer = cur_layer
                        elif cur_feat == "Outer wall":
                            prev_outer_angle = math.degrees(math.atan2(dy, dx))
                            prev_outer_turn_sign = 0
                            prev_outer_layer = cur_layer
                elif not extruding:
                    prev_outer_angle = None
                    prev_outer_turn_sign = 0
                last_xy = (nx, ny)
            elif not extruding:
                prev_outer_angle = None
                prev_outer_turn_sign = 0

    fuzzy_layers = sorted(lyr for lyr, cnt in layer_jitter.items() if cnt >= 12)
    fuzzy_z_range = None
    if fuzzy_layers:
        fz_vals = [layer_z[lyr] for lyr in fuzzy_layers if lyr in layer_z]
        if fz_vals:
            fuzzy_z_range = [round(min(fz_vals), 3), round(max(fz_vals), 3)]

    support_z_range = _z_range(support_layers, layer_z)
    support_iface_z_range = _z_range(support_interface_layers, layer_z)

    checked_results: list[dict[str, Any]] = []
    errors: list[str] = []
    for target_z in check_z:
        best_lyr = None
        best_dist = 999.0
        for lyr, zv in layer_z.items():
            dist = abs(zv - target_z)
            if dist < best_dist:
                best_dist = dist
                best_lyr = lyr
        if best_lyr is None or best_dist > 0.5:
            checked_results.append({
                "target_z_mm": target_z,
                "layer": None,
                "actual_z_mm": None,
                "extrusion_segments": 0,
                "features": [],
            })
            errors.append(f"No sliced layer found within 0.5 mm of Z={target_z} mm.")
        else:
            segs = int(layer_ext_segs.get(best_lyr, 0))
            feats = sorted(layer_features.get(best_lyr, set()))
            checked_results.append({
                "target_z_mm": target_z,
                "layer": best_lyr,
                "actual_z_mm": round(layer_z[best_lyr], 3),
                "extrusion_segments": segs,
                "features": feats,
            })
            if segs == 0:
                errors.append(f"Layer {best_lyr} (Z={layer_z[best_lyr]:.2f} mm) has 0 extruded segments.")

    z_max = round(max(layer_z.values()), 3) if layer_z else 0.0
    return {
        "total_layers": total_layers or len(layer_z),
        "z_max_mm": z_max,
        "temp_peaks_c": {
            "nozzle_max": round(nozzle_max, 1) if nozzle_max else None,
            "bed_max": round(bed_max, 1) if bed_max else None,
        },
        "features": dict(sorted(features.items())),
        "bridge_angles_deg": {str(k): v for k, v in sorted(bridge_angles.items())},
        "fuzzy_skin_layers": fuzzy_layers,
        "fuzzy_skin_z_range_mm": fuzzy_z_range,
        "support_layer_count": len(support_layers),
        "support_z_range_mm": support_z_range,
        "support_interface_z_range_mm": support_iface_z_range,
        "checked_z": checked_results,
        "errors": errors,
    }


def audit_file(path: Path, plate_filter: int | None, check_z: list[float]) -> dict[str, Any]:
    if not path.is_file():
        return {"file": str(path), "status": "FAIL", "plates": [], "errors": ["File not found"]}

    plate_reports: list[dict[str, Any]] = []
    errors: list[str] = []

    if path.suffix.lower() == ".3mf":
        with zipfile.ZipFile(path, "r") as zf:
            gcodes = sorted(n for n in zf.namelist() if n.startswith("Metadata/plate_") and n.endswith(".gcode"))
            if plate_filter is not None:
                target = f"Metadata/plate_{plate_filter}.gcode"
                gcodes = [g for g in gcodes if g == target]
            if not gcodes:
                return {
                    "file": str(path),
                    "status": "FAIL",
                    "plates": [],
                    "errors": ["No matching Metadata/plate_*.gcode found inside 3MF archive."],
                }
            for gname in gcodes:
                text = zf.read(gname).decode("utf-8", errors="replace")
                rep = analyze_gcode_text(text, check_z)
                rep["plate"] = gname
                errors.extend(f"{gname}: {e}" for e in rep["errors"])
                plate_reports.append(rep)
    else:
        text = path.read_text(encoding="utf-8", errors="replace")
        rep = analyze_gcode_text(text, check_z)
        rep["plate"] = path.name
        errors.extend(rep["errors"])
        plate_reports.append(rep)

    status = "FAIL" if errors else "PASS"
    return {
        "file": str(path),
        "status": status,
        "plates": plate_reports,
        "errors": errors,
    }


def parse_check_z(raw: str | None) -> list[float]:
    if not raw:
        return []
    return [float(tok.strip()) for tok in raw.split(",") if tok.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit sliced G-code inside Bambu .3mf or raw .gcode files.")
    parser.add_argument("files", nargs="+", type=Path, help=".3mf or .gcode file(s) to audit.")
    parser.add_argument("--plate", type=int, default=None, help="Only inspect plate N inside .3mf.")
    parser.add_argument("--check-z", default=None, help="Comma-separated Z heights (mm) to verify extrusion.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    check_z = parse_check_z(args.check_z)
    results = [audit_file(p, args.plate, check_z) for p in args.files]

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for r in results:
            print(f"[{r['status']}] {r['file']}")
            for p in r["plates"]:
                print(
                    f"  {p['plate']}: layers={p['total_layers']} | z_max={p['z_max_mm']} mm | "
                    f"temps={p['temp_peaks_c']} | fuzzy_layers={len(p['fuzzy_skin_layers'])}"
                    + (f" ({p['fuzzy_skin_z_range_mm']} mm)" if p["fuzzy_skin_z_range_mm"] else "")
                    + (f" | support_z={p['support_z_range_mm']} mm ({p['support_layer_count']} layers)" if p["support_z_range_mm"] else "")
                )
                if p["bridge_angles_deg"]:
                    top_b = sorted(p["bridge_angles_deg"].items(), key=lambda kv: -kv[1])[:4]
                    print(f"    bridge_angles_top={dict(top_b)}")
                for cz in p["checked_z"]:
                    print(
                        f"    check_z={cz['target_z_mm']} mm -> layer={cz['layer']} "
                        f"(z={cz['actual_z_mm']}) | segs={cz['extrusion_segments']}"
                    )
            for err in r["errors"]:
                print(f"  ERROR: {err}")

    return 1 if any(r["status"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
