---
name: bambu-print-craft
description: >-
  End-to-end Code-CAD to Bambu Studio 3D printing workflow. Use when preparing
  STL/3MF models for printing, syncing Bambu Studio presets or printer/AMS
  status, auditing geometry, .3mf files, or sliced G-code against DfAM rules,
  or tuning fine slicer settings (height-range modifiers, localized fuzzy skin,
  single-color multi-texture plates, supports).
---

# Bambu Print Craft

Standard operating procedure bridging procedural/Code-CAD modeling (`trimesh`, `manifold3d`, `build123d`, or any STL/3MF output) with Bambu Studio and Bambu Lab printers via `unofficial-bambu-mcp`.

## Resources & Deterministic Tools

- **Printer Envelopes**: [printers.json](./profiles/printers.json) (default: `h2d`, includes `bed_size_mm` and `bed_center_xy_mm`; supports `h2s`, `h2c`, `p1s`, `x1c`, `a1`, `a1_mini`).
- **DfAM & Tolerances**: [dfam_and_tolerances.md](./references/dfam_and_tolerances.md) — load when designing or reviewing geometry, threads, engravings, snap-fits, or print orientation.
- **Slicing & 3MF Audit Rules**: [slicing_and_3mf_audit.md](./references/slicing_and_3mf_audit.md) — load when tuning `.3mf` modifiers, surgical per-triangle fuzzy skin, multi-texture recipes, or companion MCPs.
- **STL Gate**: [audit_stl.py](./scripts/audit_stl.py) — checks watertightness, volume validity, component count, bed contact area, `Z = 0` seating, unit sanity, and printer envelope fit.
- **3MF Gate**: [audit_3mf.py](./scripts/audit_3mf.py) — unpacks `.3mf`, ignores `modifier_part` bounds for true printed dimensions, counts `paint_fuzzy_skin` triangles & modifiers, and flags mixed PLA/PETG or global fuzzy skin.
- **G-code Gate**: [audit_gcode.py](./scripts/audit_gcode.py) — inspects sliced `.3mf` / `.gcode` for layer features, temp peaks, bridge angles, fuzzy-skin jitter bands, and critical Z-layer extrusion.

## 6-Stage Manufacturing SOP

### Stage 1: Sync & Hardware Intake
1. Read target printer constraints and `bed_center_xy_mm` from [printers.json](./profiles/printers.json) (default `h2d` unless the user specifies another machine).
2. Query live local state with `unofficial-bambu-mcp`:
   - `bambu_status`, `list_user_presets` / `search_presets`, and `printer_status` + `use_ams_filaments` (when on LAN) to read active nozzle diameter, build plate, presets, and AMS tray materials/colors.
3. Summarize the synced hardware & filament state before touching geometry or slicing parameters.

### Stage 2: Deterministic Geometry Gate
1. If the workspace has a Code-CAD test suite (e.g., `pytest`), run it first.
2. Run [audit_stl.py](./scripts/audit_stl.py) on every generated `.stl` (use `python3` on macOS/Linux):
   ```powershell
   python "<skill_dir>/scripts/audit_stl.py" --printer h2d <file.stl>
   ```
   Use `--expect-single-body` after boolean ops and `--min-bed-area 180` for tall narrow parts.
3. Require `watertight == True`, `is_volume == True`, `Z_min ≈ 0`, and fit within the target envelope. Fix failures in the geometry generator before slicing—never mask mesh defects in the slicer.

### Stage 3: Two-Layer Parameter Tuning
1. **Geometry / Fit Layer (Code-CAD config)**: Adjust wall thickness (`>= 0.88 mm` for `0.4 mm` nozzle), thread/snap clearances (`0.25–0.45 mm`), engraving depths, or part orientation in the source generator (exporting a `*_manifest.json` when downstream painting/auditing needs zone coordinates) and re-run Stage 2.
2. **Fine Slicer Layer (`.3mf` via `unofficial-bambu-mcp`)**:
   - Validate imported geometry with `check_object` (`manifold == true`, `pieces == 1`) and `check_print_risks`.
   - **`open_project` Pitfall Workaround**: For externally patched `.3mf` files (containing `paint_fuzzy_skin` or `modifier_part`), do **NOT** call `open_project(full_path)` followed by `slice_project` (full path leaks into `project.name` and breaks temp paths). Use:
     `new_project(short_name)` → `import_model(patched.3mf)` → `move_object` → `set_setting` → `save_project` → `slice_project`.
   - Apply targeted modifiers rather than global overrides: `set_height_range`, `paint_object` (or surgical per-triangle `paint_fuzzy_skin="4"` per [slicing_and_3mf_audit.md](./references/slicing_and_3mf_audit.md)), `measure_object`, and `arrange`.
   - Keep global `fuzzy_skin = "none"`, avoid full brims on print-in-place/ratchet joints, and trim unused filament slots when inheriting settings from existing `.3mf` files.

### Stage 4: `.3mf` / G-code Audit & Stop-Loss Check
1. Run [audit_3mf.py](./scripts/audit_3mf.py) on the configured/sliced `.3mf` (use `python3` on macOS/Linux):
   ```powershell
   python "<skill_dir>/scripts/audit_3mf.py" --printer h2d <project.3mf>
   ```
   Verify `modifier_parts` and `painted_fuzzy_triangles` match expectations after slicing.
2. Run [audit_gcode.py](./scripts/audit_gcode.py) on sliced `.3mf` outputs (optionally passing `--check-z` for thin acoustic blades, snap tips, or critical overhang heights):
   ```powershell
   python "<skill_dir>/scripts/audit_gcode.py" --check-z 9.0,21.6 <project-sliced.3mf>
   ```
3. For long prints or unverified fit/texture combos, propose a **Stop-Loss Cut** or small multi-texture swatch plate before committing a full plate.

### Stage 5: Preflight & Human Confirmation Gate
Present a concise preflight summary and **STOP** for explicit user approval:
- Target printer, nozzle diameter, and build plate type
- AMS tray-to-filament mapping
- Key process overrides (layer height, walls, infill, supports, height ranges, painted fuzzy zones)
- Estimated print time, filament usage, and any audit warnings

Never trigger `send_to_printer` or start any print without explicit human confirmation.

### Stage 6: Handoff, Monitoring & Feedback Loop
1. Hand off via `save_project` / `preview_plate` / `preview_layer` / `send_to_printer` (LAN Developer Mode only when explicitly confirmed by the user).
2. Monitor with `printer_status` / `printer_camera` where supported.
3. Record physical fit or surface feedback back into the project's Code-CAD config or [dfam_and_tolerances.md](./references/dfam_and_tolerances.md).
