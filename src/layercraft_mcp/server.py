"""LayerCraft MCP server exposing deterministic CAD audits, test coupons, and surgical fuzzy skin."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from .fuzzy_painter import paint_3mf_fuzzy_zone

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "skills" / "layercraft" / "scripts"
PROFILES_PATH = REPO_ROOT / "skills" / "layercraft" / "profiles" / "printers.json"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import audit_3mf as _audit_3mf  # noqa: E402
import audit_gcode as _audit_gcode  # noqa: E402
import audit_stl as _audit_stl  # noqa: E402
import generate_test_coupon as _gen_coupon  # noqa: E402
import inspect_3mf as _inspect_3mf  # noqa: E402

mcp = FastMCP("layercraft_mcp")


@mcp.tool(annotations={"readOnlyHint": True})
def layercraft_list_printers() -> str:
    """List supported Bambu Lab printer envelopes, bed centers, and default nozzle limits."""
    return PROFILES_PATH.read_text(encoding="utf-8")


@mcp.tool(annotations={"readOnlyHint": True})
def layercraft_audit_stl(
    stl_paths: list[str],
    printer: str = "h2d",
    dual_nozzle: bool = False,
    z_tol: float = 0.1,
    min_bed_area: float | None = None,
    expect_single_body: bool = False,
) -> str:
    """Audit STL file(s) for watertightness, component count, bed contact area, Z=0 seating, and printer fit."""
    printer_id, profile = _audit_stl.load_printer_profile(printer)
    results = [
        _audit_stl.audit_one(
            Path(p),
            printer_id,
            profile,
            z_tol,
            dual_nozzle,
            min_bed_area,
            expect_single_body,
        )
        for p in stl_paths
    ]
    return json.dumps(results, indent=2, ensure_ascii=False)


@mcp.tool(annotations={"readOnlyHint": True})
def layercraft_audit_3mf(
    three_mf_paths: list[str],
    printer: str = "h2d",
) -> str:
    """Unpack and audit .3mf file(s): modifier-excluded bounds, painted fuzzy triangles, PLA/PETG mixing, and slice state."""
    printer_id, profile = _audit_3mf.load_printer_profile(printer)
    results = [_audit_3mf.audit_3mf(Path(p), printer_id, profile) for p in three_mf_paths]
    return json.dumps(results, indent=2, ensure_ascii=False)


@mcp.tool(annotations={"readOnlyHint": True})
def layercraft_inspect_3mf_geometry(
    three_mf_path: str,
    z_band_mm: float = 20.0,
) -> str:
    """Inspect existing .3mf printable objects for watertightness, component splits, bed contact area, and Z-band >45°/>60° overhangs."""
    result = _inspect_3mf.inspect_3mf(Path(three_mf_path), z_band_mm=z_band_mm)
    return json.dumps(result, indent=2, ensure_ascii=False)


@mcp.tool(annotations={"readOnlyHint": True})
def layercraft_audit_gcode(
    path: str,
    plate: int | None = None,
    check_z: list[float] | None = None,
) -> str:
    """Inspect sliced .3mf or raw .gcode for temp peaks, feature counts, bridge angles, fuzzy-skin layers, and critical Z extrusion."""
    result = _audit_gcode.audit_file(Path(path), plate, check_z or [])
    return json.dumps(result, indent=2, ensure_ascii=False)


@mcp.tool(annotations={"destructiveHint": False})
def layercraft_generate_test_coupon(
    mode: str,
    out_path: str,
    manifest_path: str | None = None,
    gaps: list[float] | None = None,
    depths: list[float] | None = None,
    walls: list[float] | None = None,
) -> str:
    """Generate a watertight binary STL quick-verification coupon ('clearance', 'texture', or 'wall-overhang') with optional manifest."""
    result: dict[str, Any] = _gen_coupon.generate_coupon(
        mode=mode,
        out_path=Path(out_path),
        manifest_path=Path(manifest_path) if manifest_path else None,
        gaps=gaps,
        depths=depths,
        walls=walls,
    )
    return json.dumps(result, indent=2, ensure_ascii=False)


@mcp.tool(annotations={"destructiveHint": False})
def layercraft_paint_fuzzy_zone(
    input_3mf: str,
    output_3mf: str,
    z_min_mm: float,
    z_max_mm: float,
    point_distance_mm: float = 0.30,
    thickness_mm: float = 0.12,
    max_abs_nz: float = 0.20,
    min_radius_mm: float | None = None,
    outward_only: bool = True,
    object_name: str | None = None,
) -> str:
    """Surgically inject paint_fuzzy_skin='4' onto target triangles of a .3mf while keeping global fuzzy_skin='none'."""
    result = paint_3mf_fuzzy_zone(
        input_path=input_3mf,
        output_path=output_3mf,
        z_min_mm=z_min_mm,
        z_max_mm=z_max_mm,
        point_distance_mm=point_distance_mm,
        thickness_mm=thickness_mm,
        max_abs_nz=max_abs_nz,
        min_radius_mm=min_radius_mm,
        outward_only=outward_only,
        object_name=object_name,
    )
    return json.dumps(result, indent=2, ensure_ascii=False)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
