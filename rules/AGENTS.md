# LayerCraft Guardrails

- Activate the `layercraft` skill before any Code-CAD, `.3mf`, slicing, or printer status/control task.
- Run `layercraft_audit_stl` / `layercraft_audit_3mf` / `layercraft_audit_gcode` (or CLI scripts) before handing off a print.
- When unverified print risks exist (new filament clearances, textures, overhangs, or long prints), offer a quick test coupon first.
- Never start or dispatch a physical print without explicit user confirmation of the preflight summary.
- Never store printer IP addresses, serial numbers, LAN access codes, or cloud tokens inside this plugin directory.
