# Slicing & `.3mf` Audit Rules

## 1. Targeted Modifiers Over Global Overrides
- **Height-Range Reinforcement (`set_height_range`)**: Keep the main body fast (`0.16–0.20 mm`, 2–3 walls) while reinforcing high-stress bases or collars (e.g., `Z = 0–6 mm` at `0.16 mm`, `4` walls, `25%` infill) or refining steep curved bottoms (`0.12 mm` variable layer height).
- **Wall Generator**: Prefer `Arachne` for thin decorative ribs, woven shells, and compliant snap arms; use `Classic` with `4` walls for rigid structural bases when uniform perimeter thickness is desired.
- **Infill & Brim**: Use `Gyroid` (`15–25%`) for isotropic strength on functional brackets/boxes; use `add_brim_ears` or selective outer brim (`4–8 mm`, gap `0.05–0.15 mm`) rather than welding print-in-place joints with a full brim.

## 2. Critical `.3mf` Safety & Quality Traps
- **Localized Fuzzy Skin Only**: Never apply global `fuzzy_skin` to models containing threads, dovetails, slip-fit sleeves, or snap grooves—it consumes radial clearance. Use `paint_object` or modifier masks to restrict `fuzzy_skin` to outer decorative shells only.
- **No Unisolated PLA + PETG Mixing**: Flag any plate mixing PLA and PETG filaments unless explicitly configured as a dual-nozzle support-interface job.
- **Cross-Version Part Drift**: Always run `audit_3mf.py` before printing an existing `.3mf` to confirm object bounding boxes match the current Code-CAD revision (prevents mixing an old shell with a resized chassis).

## 3. Companion MCP Options (Modular Architecture)
`bambu-print-craft` bundles `unofficial-bambu-mcp` (`uvx`) as the primary engine for `.3mf` editing, height ranges, painting, presets, and Bambu Studio handoff. For specialized needs, you can pair it with:
- **H2D RTSP Camera & LAN Developer Mode Direct Control**: `DMontgomery40/bambu-printer-mcp` (Node.js; adds H2 RTSP snapshots, `ams_mapping2`, and strict G-code preflight).
- **Offline HMS Error Lookup & Bambu Wiki**: `Sh0oya/bambu-lab-mcp` (Node.js; read-only Wiki + `%APPDATA%\BambuStudio` preset diffing).
- **H2D Dual-Nozzle Note**: `unofficial-bambu-mcp` relies on Bambu Studio's automatic nozzle assignment on dual-nozzle printers (`H2D`, `H2C`, `X2D`). When manual left/right nozzle assignment or mixed nozzle diameters are required, finalize nozzle mapping inside Bambu Studio GUI before printing.
