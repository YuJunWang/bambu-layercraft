# Slicing & `.3mf` Audit Rules

## 1. Targeted Modifiers Over Global Overrides
- **Height-Range Reinforcement (`set_height_range`)**: Keep the main body fast (`0.16–0.20 mm`, 2–3 walls) while reinforcing high-stress bases or collars (e.g., `Z = 0–6 mm` at `0.16 mm`, `4` walls, `25%` infill) or refining steep curved bottoms (`0.12 mm` variable layer height).
- **Wall Generator**: Prefer `Arachne` for thin decorative ribs, woven shells, acoustic blades, and compliant snap arms; use `Classic` with `4` walls for rigid structural bases when uniform perimeter thickness is desired.
- **Infill & Brim**: Use `Gyroid` (`15–25%`) for isotropic strength on functional brackets/boxes; use `add_brim_ears` or selective outer brim (`4–8 mm`, gap `0.05–0.15 mm`) rather than welding print-in-place or ratchet joints with a full brim.

## 2. Surgical Per-Triangle Fuzzy Skin
- Never apply global `fuzzy_skin` to parts containing threads, dovetails, slip-fit sleeves, acoustic ports, or snap grooves—and avoid blunt `paint_object(facing=...)`, which bleeds into chamfers, internal bores, and vertical letter walls.
- **Recommended Pattern**: Keep global `fuzzy_skin="none"`, set object-level `fuzzy_skin_point_distance` / `fuzzy_skin_thickness` in `Metadata/model_settings.config`, and inject `paint_fuzzy_skin="4"` strictly on target triangles filtered by Z range, `|nz|` threshold, and SDF/polygon bounds.
- **Tested Presets (`0.4 mm` nozzle)**:
  - Fine velvet outer wall / rim: `point_distance = 0.30 mm`, `thickness = 0.12 mm`
  - Functional PETG grip zone: `point_distance = 0.40 mm`, `thickness = 0.14 mm`
  - Coarse matte recessed floor: `point_distance = 0.35 mm`, `thickness = 0.22 mm`

## 3. Single-Color Multi-Texture `modifier_part` Recipes
Produce visual contrast with zero filament swaps by placing thin surface-only `modifier_part` slabs (`Z_TOP - 0.28 .. Z_TOP + 0.18 mm` so shallow recess floors stay untouched):

| Surface Effect | Modifier Settings | Guardrail |
| :--- | :--- | :--- |
| **Velvet Ironing** | `ironing_type=top`, `ironing_flow=15%`, `ironing_spacing=0.10`, `ironing_speed=30`, `top_surface_pattern=monotonic` | Safe on all tile shapes |
| **Concentric** | `ironing_type=no ironing`, `top_surface_pattern=concentric` | Follows acute corners with zero gaps |
| **Dense Hilbert** | `hilbertcurve`, `top_surface_line_width=0.36`, `infill_wall_overlap=28%`, `top_solid_infill_flow_ratio=1.05` | Exclude sharply clipped edge regions to prevent corner under-fill |
| **Octagram Spiral** | `octagramspiral`, `top_surface_line_width=0.38`, `infill_wall_overlap=25%` | Best verified on a small swatch first |

## 4. `.3mf` Workflow Pitfalls & Safety Traps
- **`open_project` Path Bug (`unofficial-bambu-mcp`)**: On externally patched `.3mf` files containing `paint_fuzzy_skin` or `modifier_part`, do **NOT** run `open_project(full_path)` → `slice_project` (full path leaks into `project.name` and breaks temp paths). Always run `new_project(short_name)` → `import_model(patched.3mf)` → `move_object` → `set_setting` → `save_project` → `slice_project`.
- **Single-Slot Trimming & Override Registration**: When inheriting a machine/filament preset from an existing multi-slot `.3mf`, trim unused entries from per-filament arrays, `flush_volumes_matrix`, `flush_volumes_vector`, and `filament_maps`, and populate `different_settings_to_system` so Bambu Studio honors your overrides without phantom mixed-material warnings.
- **No Unisolated PLA + PETG Mixing**: Flag any plate mixing PLA and PETG filaments unless explicitly configured as a dual-nozzle support-interface job.
- **Per-Object Support Suppression on H2D Fine/Balanced Presets**: Global `enable_support="0"` or default `support_remove_small_overhang="1"` + `support_threshold_angle="20"` can silently omit supports under small overhangs (e.g., keychain rings). Use global `enable_support="1"`, `support_threshold_angle="30"`, `support_remove_small_overhang="0"`, and explicitly set per-object `enable_support="0"` on support-free parts.
- **Z-Band `support_blocker` for Internal Bores**: When an arch-up circular bend needs exterior underside support but has a self-supporting internal teardrop bore, add `add_modifier(kind="support_blocker", z_from=..., z_to=...)` above the exterior underside so tree branches never climb into the bore. Confirm via `audit_gcode.py`'s `support_z_range_mm`.
- **`100%` Solid Infill Pattern Enum (`alignedrectilinear`)**: When setting `sparse_infill_density="100%"` in Bambu Studio CLI / `.3mf` overrides, do **not** use `sparse_infill_pattern="rectilinear"` (rejected with `Invalid parameter value(s) included in the 3mf file.`); use `sparse_infill_pattern="alignedrectilinear"` (commonly paired with `wall_loops="6"` and `wall_generator="arachne"` for solid structural or acoustic parts).
- **Post-Slice G-code Verification**: Run `audit_3mf.py` (confirming `modifier_parts` and `painted_fuzzy_triangles` survived slicing) and `audit_gcode.py` (confirming thin critical Z layers actually extruded, bridge angles match, `support_z_range_mm` stays below blocked zones, and alternating fuzzy-skin jitter stays inside the intended height band).

## 5. Companion MCP Options (Modular Architecture)
`bambu-print-craft` bundles `unofficial-bambu-mcp` (`uvx`) as the primary engine for `.3mf` editing, height ranges, painting, presets, and Bambu Studio handoff. For specialized needs, you can pair it with:
- **H2D RTSP Camera & LAN Developer Mode Direct Control**: `DMontgomery40/bambu-printer-mcp` (Node.js; adds H2 RTSP snapshots, `ams_mapping2`, and strict G-code preflight).
- **Offline HMS Error Lookup & Bambu Wiki**: `Sh0oya/bambu-lab-mcp` (Node.js; read-only Wiki + `%APPDATA%\BambuStudio` preset diffing).
- **H2D Dual-Nozzle Note**: `unofficial-bambu-mcp` relies on Bambu Studio's automatic nozzle assignment on dual-nozzle printers (`H2D`, `H2C`, `X2D`). When manual left/right nozzle assignment or mixed nozzle diameters are required, finalize nozzle mapping inside Bambu Studio GUI before printing.
