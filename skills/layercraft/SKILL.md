---
name: layercraft
description: >-
  End-to-end Code-CAD to Bambu Studio 3D printing workflow. Use when preparing
  STL/3MF models, syncing Bambu Studio presets or printer/AMS status, running
  deterministic STL/3MF/G-code audits, generating quick test coupons, or tuning
  fine .3mf settings (height ranges, surgical fuzzy skin, multi-texture slabs).
---

# LayerCraft

Dual-MCP workflow bridging Code-CAD (`trimesh`, `manifold3d`, `build123d`, or any STL/3MF output) with Bambu Studio and Bambu Lab printers:
- **`layercraft-core`** (original MCP): `layercraft_list_printers`, `layercraft_audit_stl`, `layercraft_audit_3mf`, `layercraft_inspect_3mf_geometry`, `layercraft_audit_gcode`, `layercraft_generate_test_coupon`, `layercraft_paint_fuzzy_zone`.
- **`layercraft-studio`** (`unofficial-bambu-mcp`, MIT): Bambu Studio `.3mf` editing, slicing, presets, calibration towers, and printer status.

## Resources & Scripts

- **Printer Envelopes**: [printers.json](./profiles/printers.json) (default: `h2d`, includes `bed_size_mm` and `bed_center_xy_mm`; supports `h2s`, `h2c`, `p1s`, `x1c`, `a1`, `a1_mini`).
- **DfAM & Tolerances**: [dfam_and_tolerances.md](./references/dfam_and_tolerances.md)
- **Slicing & 3MF Audit Rules**: [slicing_and_3mf_audit.md](./references/slicing_and_3mf_audit.md)
- **Test Coupon Trigger Guide**: [test_coupons.md](./references/test_coupons.md)
- **CLI Fallbacks**: [audit_stl.py](./scripts/audit_stl.py), [audit_3mf.py](./scripts/audit_3mf.py), [inspect_3mf.py](./scripts/inspect_3mf.py), [audit_gcode.py](./scripts/audit_gcode.py), [generate_test_coupon.py](./scripts/generate_test_coupon.py) (use `python` on Windows, `python3` on macOS/Linux).

## 6-Stage Manufacturing SOP

### Stage 1: Sync & Hardware Intake
1. Read target printer constraints and `bed_center_xy_mm` via `layercraft_list_printers` (or [printers.json](./profiles/printers.json); default `h2d`).
2. Query live local state with `layercraft-studio`: `bambu_status`, `list_user_presets` / `search_presets`, and `printer_status` + `use_ams_filaments` when on LAN.
3. Summarize the synced hardware & filament state before editing geometry or slicer settings.

### Stage 2: Deterministic Geometry Gate
1. If the project has tests (e.g., `pytest`), run them first.
2. When modifying an existing or downloaded `.3mf`, run `layercraft_inspect_3mf_geometry` first to audit watertightness, part splits, bed contact area, and Z-band `> 45° / > 60°` overhang hotspots before doing mesh surgery.
3. Call `layercraft_audit_stl` (or run `audit_stl.py --printer h2d`; add `--expect-single-body` after booleans and `--min-bed-area 180` for tall narrow parts).
4. Require `watertight == True`, `is_volume == True`, `Z_min ≈ 0`, and fit within the target envelope. Fix defects in CAD—never mask broken meshes in the slicer.

### Stage 3: Two-Layer Parameter Tuning
1. **Geometry / Fit Layer (Code-CAD config)**: Adjust wall thickness (`>= 0.88 mm` for `0.4 mm` nozzle), clearances (`0.25–0.45 mm`), engraving depths, or orientation in the generator (exporting `*_manifest.json` when downstream scripts need zone bounds) and re-run Stage 2.
2. **Fine Slicer Layer (`.3mf`)**:
   - Check imported geometry with `check_object` (`manifold == true`, `pieces == 1`) and `check_print_risks`.
   - For surgical outer-wall texture without chamfer/bore bleed, call `layercraft_paint_fuzzy_zone` (keeps global `fuzzy_skin="none"`).
   - **`open_project` Pitfall Workaround**: For externally patched `.3mf` files (containing `paint_fuzzy_skin` or `modifier_part`), do **NOT** call `open_project(full_path)` → `slice_project`. Use:
     `new_project(short_name)` → `import_model(patched.3mf)` → `move_object` → `set_setting` → `save_project` → `slice_project`.
   - Apply targeted `set_height_range`, `modifier_part` slabs, `measure_object`, and `arrange`. Consult [slicing_and_3mf_audit.md](./references/slicing_and_3mf_audit.md).

### Stage 4: Risk-Triggered Test Coupon & Audit Gate
1. Call `layercraft_audit_3mf` on the configured/sliced `.3mf` (confirm `modifier_parts` and `painted_fuzzy_triangles` survived slicing).
2. Call `layercraft_audit_gcode` on sliced outputs (pass `check_z` for thin blades, snap tips, or critical overhang layers).
3. Check [test_coupons.md](./references/test_coupons.md) for **unverified conditions** (new filament clearances, surface textures/engraving depths, thin walls/overhangs, unique curved mechanisms, or prints `> 4–6 h`). When any fires and isn't already verified, ask the user whether to print a quick test coupon first (`layercraft_generate_test_coupon` for `clearance` / `texture` / `wall-overhang`, or `cut_object` on the real part; default recommendation: **Plate 2** of the same `.3mf`).

### Stage 5: Preflight & Human Confirmation Gate
Present a concise preflight summary and **STOP** for explicit user approval:
- Target printer, nozzle diameter, and build plate
- AMS tray-to-filament mapping
- Key overrides (layer height, walls, infill, supports, height ranges, painted fuzzy zones)
- Estimated print time, filament usage, audit warnings, and test-coupon decision

Never trigger `send_to_printer` or start any print without explicit human confirmation.

### Stage 6: Handoff, Monitoring & Feedback Loop
1. Hand off via `save_project` / `preview_plate` / `preview_layer` / `send_to_printer` (LAN Developer Mode only when explicitly confirmed).
2. Monitor with `printer_status` / `printer_camera` where supported.
3. Record verified tolerances, textures, and print feedback back into the project config or [dfam_and_tolerances.md](./references/dfam_and_tolerances.md).
