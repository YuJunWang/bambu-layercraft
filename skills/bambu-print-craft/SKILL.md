---
name: bambu-print-craft
description: >-
  End-to-end Code-CAD to Bambu Studio 3D printing workflow. Use when preparing
  STL/3MF models for printing, syncing Bambu Studio presets or printer/AMS
  status, auditing geometry or .3mf files against DfAM rules, or tuning fine
  slicer settings (height-range modifiers, localized fuzzy skin, supports).
---

# Bambu Print Craft

Standard operating procedure bridging procedural/Code-CAD modeling (`trimesh`, `manifold3d`, `build123d`, or any STL/3MF output) with Bambu Studio and Bambu Lab printers via `unofficial-bambu-mcp`.

## Resources & Deterministic Tools

- **Printer Envelopes**: [printers.json](./profiles/printers.json) (default: `h2d`; supports switching to `h2s`, `h2c`, `p1s`, `x1c`, `a1`, `a1_mini`).
- **DfAM & Tolerances**: [dfam_and_tolerances.md](./references/dfam_and_tolerances.md) — load when designing or reviewing geometry, threads, snap-fits, or print orientation.
- **Slicing & 3MF Audit Rules**: [slicing_and_3mf_audit.md](./references/slicing_and_3mf_audit.md) — load when tuning `.3mf` modifiers, localized fuzzy skin, material rules, or companion MCPs.
- **STL Gate**: [audit_stl.py](./scripts/audit_stl.py) — checks watertightness, volume validity, `Z = 0` seating, unit sanity, and printer envelope fit.
- **3MF Gate**: [audit_3mf.py](./scripts/audit_3mf.py) — unpacks `.3mf`, audits object bounding boxes, extracts slicer metadata, and flags mixed PLA/PETG or global fuzzy skin.

## 6-Stage Manufacturing SOP

### Stage 1: Sync & Hardware Intake
1. Read target printer constraints from [printers.json](./profiles/printers.json) (default `h2d` unless the user specifies another machine).
2. Query live local state with `unofficial-bambu-mcp`:
   - `get_bambu_studio_setup` / `list_bambu_presets` (or `printer_status` + `use_ams_filaments` when on LAN) to read active nozzle diameter, build plate, user presets, and AMS tray materials/colors.
3. Summarize the synced hardware & filament state before touching geometry or slicing parameters.

### Stage 2: Deterministic Geometry Gate
1. If the workspace has a Code-CAD test suite (e.g., `pytest`), run it first.
2. Run [audit_stl.py](./scripts/audit_stl.py) on every generated `.stl` (use `python3` on macOS/Linux):
   ```powershell
   python "<skill_dir>/scripts/audit_stl.py" --printer h2d <file.stl>
   ```
3. Require `watertight == True`, `is_volume == True`, `Z_min ≈ 0`, and fit within the target envelope. Fix failures in the geometry generator before slicing—never mask mesh defects in the slicer.

### Stage 3: Two-Layer Parameter Tuning
1. **Geometry / Fit Layer (Code-CAD config)**: Adjust wall thickness (`>= 0.88 mm` for `0.4 mm` nozzle), thread/snap clearances (`0.25–0.45 mm`), or part orientation in the source generator and re-run Stage 2.
2. **Fine Slicer Layer (`.3mf` via `unofficial-bambu-mcp`)**:
   - Load/create a `.3mf` project without overwriting source files.
   - Apply targeted modifiers rather than global overrides: `set_height_range` (e.g., `Z = 0–6 mm` structural collar reinforcement or `0.12 mm` curved bottom layers), `paint_object` (localized `fuzzy_skin`, seams, supports), `measure_object` (thin-wall & clearance scan), and `arrange`.
   - Consult [slicing_and_3mf_audit.md](./references/slicing_and_3mf_audit.md) to avoid global fuzzy skin on mating interfaces, full brims on print-in-place joints, or PLA/PETG co-printing.

### Stage 4: `.3mf` Audit & Stop-Loss Check
1. Run [audit_3mf.py](./scripts/audit_3mf.py) on the configured `.3mf` (use `python3` on macOS/Linux):
   ```powershell
   python "<skill_dir>/scripts/audit_3mf.py" --printer h2d <project.3mf>
   ```
2. For long prints or unverified fit clearances, propose a **Stop-Loss Cut** (e.g., `cut_object` or `Z = 0–16 mm` section) to test physical fit and finish before committing a full plate.

### Stage 5: Preflight & Human Confirmation Gate
Present a concise preflight summary and **STOP** for explicit user approval:
- Target printer & nozzle diameter
- Build plate type & AMS tray-to-filament mapping
- Key process overrides (layer height, walls, infill, supports, height ranges)
- Estimated print time, filament usage, and any audit warnings

Never trigger `send_to_printer` or start any print without explicit human confirmation.

### Stage 6: Handoff, Monitoring & Feedback Loop
1. Hand off via `open_in_bambu_studio` / `send_to_printer` (or LAN Developer Mode only when explicitly confirmed by the user).
2. Monitor with `printer_status` / `printer_camera` where supported.
3. Record physical fit or surface feedback back into the project's Code-CAD config or [dfam_and_tolerances.md](./references/dfam_and_tolerances.md).
