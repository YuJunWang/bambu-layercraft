#!/usr/bin/env python3
"""Generate watertight binary STL quick-verification coupons (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path
from typing import Any

Vec3 = tuple[float, float, float]
Tri = tuple[Vec3, Vec3, Vec3]


def _quad(a: Vec3, b: Vec3, c: Vec3, d: Vec3) -> list[Tri]:
    """Emit outward-wound quad (a -> b -> c -> d)."""
    return [(a, b, c), (a, c, d)]


def _normal(a: Vec3, b: Vec3, c: Vec3) -> Vec3:
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    mag = math.sqrt(nx * nx + ny * ny + nz * nz)
    if mag < 1e-12:
        return (0.0, 0.0, 0.0)
    return (nx / mag, ny / mag, nz / mag)


def _translate(tris: list[Tri], dx: float, dy: float, dz: float) -> list[Tri]:
    return [
        (
            (a[0] + dx, a[1] + dy, a[2] + dz),
            (b[0] + dx, b[1] + dy, b[2] + dz),
            (c[0] + dx, c[1] + dy, c[2] + dz),
        )
        for a, b, c in tris
    ]


def _build_grid_solid(
    xs: list[float],
    ys: list[float],
    heights: list[list[float | None]],
    z_base: float = 0.0,
) -> list[Tri]:
    """Build a T-junction-free watertight solid from a rectilinear height grid."""
    nx = len(xs) - 1
    ny = len(ys) - 1
    z_set = {round(z_base, 6)}
    for i in range(nx):
        for j in range(ny):
            h = heights[i][j]
            if h is not None:
                z_set.add(round(h, 6))
    z_levels = sorted(z_set)

    def h_at(i: int, j: int) -> float:
        if 0 <= i < nx and 0 <= j < ny and heights[i][j] is not None:
            return round(heights[i][j], 6)  # type: ignore[arg-type]
        return round(z_base, 6)

    def wall_bands(z_lo: float, z_hi: float) -> list[tuple[float, float]]:
        pts = [z for z in z_levels if z_lo - 1e-7 <= z <= z_hi + 1e-7]
        return [(pts[k], pts[k + 1]) for k in range(len(pts) - 1) if pts[k + 1] - pts[k] > 1e-7]

    tris: list[Tri] = []
    zb = round(z_base, 6)
    for i in range(nx):
        x0, x1 = xs[i], xs[i + 1]
        for j in range(ny):
            h = heights[i][j]
            if h is None:
                continue
            zt = round(h, 6)
            if zt <= zb:
                continue
            y0, y1 = ys[j], ys[j + 1]
            # Bottom (-Z) & Top (+Z)
            tris.extend(_quad((x0, y0, zb), (x0, y1, zb), (x1, y1, zb), (x1, y0, zb)))
            tris.extend(_quad((x0, y0, zt), (x1, y0, zt), (x1, y1, zt), (x0, y1, zt)))
            # -X face
            zn = h_at(i - 1, j)
            if zt > zn:
                for za, zb_i in wall_bands(zn, zt):
                    tris.extend(_quad((x0, y1, za), (x0, y0, za), (x0, y0, zb_i), (x0, y1, zb_i)))
            # +X face
            zn = h_at(i + 1, j)
            if zt > zn:
                for za, zb_i in wall_bands(zn, zt):
                    tris.extend(_quad((x1, y0, za), (x1, y1, za), (x1, y1, zb_i), (x1, y0, zb_i)))
            # -Y face
            zn = h_at(i, j - 1)
            if zt > zn:
                for za, zb_i in wall_bands(zn, zt):
                    tris.extend(_quad((x0, y0, za), (x1, y0, za), (x1, y0, zb_i), (x0, y0, zb_i)))
            # +Y face
            zn = h_at(i, j + 1)
            if zt > zn:
                for za, zb_i in wall_bands(zn, zt):
                    tris.extend(_quad((x1, y1, za), (x0, y1, za), (x0, y1, zb_i), (x1, y1, zb_i)))
    return tris


def _extrude_xz_polygon(
    poly_xz: list[tuple[float, float]],
    triangles_idx: list[tuple[int, int, int]],
    y0: float,
    y1: float,
) -> list[Tri]:
    """Extrude a CCW (x, z) polygon along Y in [y0, y1]."""
    tris: list[Tri] = []
    # Front face (y = y0, normal -Y): CCW in (x, z) already faces -Y because (x cross z = -y)!
    for ia, ib, ic in triangles_idx:
        xa, za = poly_xz[ia]
        xb, zb = poly_xz[ib]
        xc, zc = poly_xz[ic]
        tris.append(((xa, y0, za), (xb, y0, zb), (xc, y0, zc)))
        # Back face (y = y1, normal +Y): reversed winding
        tris.append(((xa, y1, za), (xc, y1, zc), (xb, y1, zb)))
    n = len(poly_xz)
    for k in range(n):
        xa, za = poly_xz[k]
        xb, zb = poly_xz[(k + 1) % n]
        # Outward side quad matching front (-Y) edge a->b
        tris.extend(_quad((xa, y0, za), (xa, y1, za), (xb, y1, zb), (xb, y0, zb)))
    return tris


def _write_binary_stl(path: Path, tris: list[Tri], header_text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = header_text.encode("ascii", errors="ignore")[:80].ljust(80, b"\x00")
    chunks = [header, struct.pack("<I", len(tris))]
    for a, b, c in tris:
        n = _normal(a, b, c)
        chunks.append(struct.pack("<3f", *n))
        chunks.append(struct.pack("<3f", *a))
        chunks.append(struct.pack("<3f", *b))
        chunks.append(struct.pack("<3f", *c))
        chunks.append(struct.pack("<H", 0))
    path.write_bytes(b"".join(chunks))


def build_clearance_coupon(gaps: list[float]) -> tuple[list[Tri], dict[str, Any]]:
    peg_w = 10.0
    peg_d = 10.0
    peg_h = 14.0
    floor_h = 2.0
    wall_h = 8.0
    wall_t = 3.0

    xs = [0.0]
    x_cur = 0.0
    slot_cols: list[tuple[int, float, float, float]] = []
    for gap in gaps:
        # Divider wall
        x_cur += wall_t
        xs.append(round(x_cur, 4))
        # Slot opening (width = peg_w + 2 * gap)
        slot_w = peg_w + 2.0 * gap
        slot_x0 = x_cur
        x_cur += slot_w
        xs.append(round(x_cur, 4))
        slot_cols.append((len(xs) - 2, gap, round(slot_x0, 3), round(x_cur, 3)))
    x_cur += wall_t
    xs.append(round(x_cur, 4))

    ys = [0.0, wall_t, wall_t + peg_d, 2.0 * wall_t + peg_d]
    heights: list[list[float | None]] = [[wall_h for _ in range(len(ys) - 1)] for _ in range(len(xs) - 1)]
    for col_idx, _, _, _ in slot_cols:
        heights[col_idx][1] = floor_h

    tris = _build_grid_solid(xs, ys, heights, z_base=0.0)
    # Matching test peg placed 8 mm to the right of the slot block
    peg_x0 = round(x_cur + 8.0, 4)
    peg_y0 = round(wall_t, 4)
    peg_tris = _build_grid_solid(
        [peg_x0, peg_x0 + peg_w],
        [peg_y0, peg_y0 + peg_d],
        [[peg_h]],
        z_base=0.0,
    )
    tris.extend(peg_tris)

    manifest = {
        "mode": "clearance",
        "peg_size_mm": [peg_w, peg_d, peg_h],
        "slot_floor_mm": floor_h,
        "slot_depth_mm": wall_h - floor_h,
        "slots": [
            {"index": idx + 1, "radial_gap_mm": g, "slot_width_mm": round(peg_w + 2 * g, 3), "x_range_mm": [sx0, sx1]}
            for idx, (_, g, sx0, sx1) in enumerate(slot_cols)
        ],
        "recommended_settings": {"layer_height": 0.16, "wall_loops": 3, "fuzzy_skin": "none"},
        "estimated": {"time_min": 18, "filament_g": 6.0},
    }
    return tris, manifest


def build_texture_coupon(depths: list[float]) -> tuple[list[Tri], dict[str, Any]]:
    base_h = 3.6
    border = 3.0
    cell_w = 18.0
    cell_d = 20.0
    divider = 3.0
    pocket_margin = 3.0

    xs = [0.0]
    x_cur = 0.0
    cell_meta: list[dict[str, Any]] = []
    pocket_cols: list[tuple[int, float]] = []

    for idx, depth in enumerate(depths):
        left_gap = border if idx == 0 else divider
        x_cur += left_gap
        xs.append(round(x_cur, 4))
        c_x0 = x_cur
        # Left solid rim of cell
        x_cur += pocket_margin
        xs.append(round(x_cur, 4))
        # Recessed center pocket
        p_x0 = x_cur
        x_cur += cell_w - 2.0 * pocket_margin
        xs.append(round(x_cur, 4))
        p_x1 = x_cur
        pocket_cols.append((len(xs) - 2, max(0.16, min(depth, base_h - 1.2))))
        # Right solid rim of cell
        x_cur += pocket_margin
        xs.append(round(x_cur, 4))
        c_x1 = x_cur
        cell_meta.append({
            "index": idx + 1,
            "recess_depth_mm": round(max(0.16, min(depth, base_h - 1.2)), 3),
            "cell_x_range_mm": [round(c_x0, 3), round(c_x1, 3)],
            "pocket_x_range_mm": [round(p_x0, 3), round(p_x1, 3)],
            "modifier_z_range_mm": [round(base_h - 0.28, 3), round(base_h + 0.18, 3)],
        })

    x_cur += border
    xs.append(round(x_cur, 4))

    total_d = cell_d + 2.0 * border
    ys = [
        0.0,
        border,
        border + pocket_margin,
        border + cell_d - pocket_margin,
        border + cell_d,
        total_d,
    ]
    heights: list[list[float | None]] = [[base_h for _ in range(len(ys) - 1)] for _ in range(len(xs) - 1)]
    for col_idx, depth in pocket_cols:
        heights[col_idx][2] = round(base_h - depth, 4)

    tris = _build_grid_solid(xs, ys, heights, z_base=0.0)
    manifest = {
        "mode": "texture",
        "size_mm": [round(x_cur, 3), round(total_d, 3), base_h],
        "outer_fuzzy_wall_z_range_mm": [0.6, round(base_h - 0.4, 3)],
        "cells": cell_meta,
        "suggested_cell_patterns": ["T1_ironed", "T2_concentric", "T3_hilbert_dense", "T4_octagram"],
        "estimated": {"time_min": 22, "filament_g": 7.0},
    }
    return tris, manifest


def build_wall_overhang_coupon(walls: list[float]) -> tuple[list[Tri], dict[str, Any]]:
    base_h = 2.0
    fin_h = 14.0
    gap_x = 6.0
    margin_x = 4.0
    fin_d = 18.0
    margin_y = 3.0

    xs = [0.0]
    x_cur = 0.0
    fin_cols: list[tuple[int, float]] = []
    for idx, wt in enumerate(walls):
        x_cur += margin_x if idx == 0 else gap_x
        xs.append(round(x_cur, 4))
        x_cur += wt
        xs.append(round(x_cur, 4))
        fin_cols.append((len(xs) - 2, wt))
    x_cur += margin_x
    xs.append(round(x_cur, 4))

    ys = [0.0, margin_y, margin_y + fin_d, 2.0 * margin_y + fin_d]
    heights: list[list[float | None]] = [[base_h for _ in range(len(ys) - 1)] for _ in range(len(xs) - 1)]
    for col_idx, _ in fin_cols:
        heights[col_idx][1] = fin_h

    tris = _build_grid_solid(xs, ys, heights, z_base=0.0)

    # Three crisp overhang wedges (40, 45, 50 deg from horizontal), spaced along X
    angles_deg = [40.0, 45.0, 50.0]
    wx_cur = 0.0
    wy0 = 2.0 * margin_y + fin_d + 8.0
    wy1 = wy0 + 10.0
    dz = 10.0
    overhang_meta: list[dict[str, Any]] = []
    for ang in angles_deg:
        dx_oh = dz / math.tan(math.radians(ang))
        poly = [
            (0.0, 0.0),
            (8.0, 0.0),
            (8.0, 2.0),
            (8.0 + dx_oh, 2.0 + dz),
            (8.0 + dx_oh, 14.0),
            (0.0, 14.0),
        ]
        t_idx = [(0, 1, 2), (0, 2, 5), (5, 2, 3), (5, 3, 4)]
        wedge_tris = _extrude_xz_polygon(poly, t_idx, wy0, wy1)
        tris.extend(_translate(wedge_tris, wx_cur, 0.0, 0.0))
        overhang_meta.append({"angle_from_horizontal_deg": ang, "overhang_run_mm": round(dx_oh, 3)})
        wx_cur += 8.0 + dx_oh + 5.0

    # 10 mm horizontal bridge arch (U-arch with 4 mm top beam)
    bridge_span = 10.0
    leg_w = 5.0
    arch_h = 8.0
    total_h = 12.0
    b_poly = [
        (0.0, 0.0),
        (leg_w, 0.0),
        (leg_w, arch_h),
        (leg_w + bridge_span, arch_h),
        (leg_w + bridge_span, 0.0),
        (2.0 * leg_w + bridge_span, 0.0),
        (2.0 * leg_w + bridge_span, total_h),
        (0.0, total_h),
    ]
    b_tris = [
        (0, 1, 2), (0, 2, 7),
        (2, 3, 6), (2, 6, 7),
        (3, 4, 5), (3, 5, 6),
    ]
    arch_tris = _extrude_xz_polygon(b_poly, b_tris, wy0, wy1)
    tris.extend(_translate(arch_tris, wx_cur, 0.0, 0.0))

    manifest = {
        "mode": "wall-overhang",
        "wall_thicknesses_mm": [round(w, 3) for w in walls],
        "fin_height_mm": fin_h - base_h,
        "overhangs": overhang_meta,
        "bridge_span_mm": bridge_span,
        "estimated": {"time_min": 18, "filament_g": 6.5},
    }
    return tris, manifest


def generate_coupon(
    mode: str,
    out_path: Path,
    manifest_path: Path | None = None,
    gaps: list[float] | None = None,
    depths: list[float] | None = None,
    walls: list[float] | None = None,
) -> dict[str, Any]:
    if mode == "clearance":
        tris, manifest = build_clearance_coupon(gaps or [0.20, 0.25, 0.30, 0.35])
    elif mode == "texture":
        tris, manifest = build_texture_coupon(depths or [0.32, 0.48, 0.64, 0.48])
    elif mode == "wall-overhang":
        tris, manifest = build_wall_overhang_coupon(walls or [0.88, 1.20, 1.65, 2.20])
    else:
        raise ValueError(f"Unsupported coupon mode: {mode}")

    _write_binary_stl(out_path, tris, f"layercraft test coupon: {mode}")

    xs = [p[0] for t in tris for p in t]
    ys = [p[1] for t in tris for p in t]
    zs = [p[2] for t in tris for p in t]
    dims = [round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3), round(max(zs) - min(zs), 3)]

    result: dict[str, Any] = {
        "mode": mode,
        "stl_path": str(out_path.resolve()),
        "triangles": len(tris),
        "dimensions_mm": dims,
        "z_min_mm": round(min(zs), 4),
        **manifest,
    }

    if manifest_path is not None:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        result["manifest_path"] = str(manifest_path.resolve())

    return result


def _parse_floats(raw: str | None) -> list[float] | None:
    if not raw:
        return None
    return [float(tok.strip()) for tok in raw.split(",") if tok.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate watertight quick-verification STL coupons.")
    parser.add_argument("--mode", required=True, choices=["clearance", "texture", "wall-overhang"])
    parser.add_argument("--out", required=True, type=Path, help="Output binary STL path.")
    parser.add_argument("--manifest", type=Path, default=None, help="Optional JSON manifest output path.")
    parser.add_argument("--gaps", default=None, help="Comma-separated radial gaps in mm (clearance mode).")
    parser.add_argument("--depths", default=None, help="Comma-separated recess depths in mm (texture mode).")
    parser.add_argument("--walls", default=None, help="Comma-separated wall thicknesses in mm (wall-overhang mode).")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    res = generate_coupon(
        mode=args.mode,
        out_path=args.out,
        manifest_path=args.manifest,
        gaps=_parse_floats(args.gaps),
        depths=_parse_floats(args.depths),
        walls=_parse_floats(args.walls),
    )

    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(f"[OK] Generated {res['mode']} coupon: {res['stl_path']}")
        print(f"  dims={res['dimensions_mm']} mm | z_min={res['z_min_mm']} mm | tris={res['triangles']}")
        if "manifest_path" in res:
            print(f"  manifest={res['manifest_path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
