# Bambu Print Craft Guardrails

- Activate the `bambu-print-craft` skill before any Bambu Studio `.3mf` editing, slicing, or printer status/control task.
- Run `audit_stl.py` or `audit_3mf.py` before slicing newly generated Code-CAD meshes.
- Never start or dispatch a physical print without explicit user confirmation of the preflight summary (printer model, nozzle, AMS mapping, temperature limits, and bed clearance).
- Never store printer IP addresses, serial numbers, LAN access codes, or cloud tokens inside this plugin directory.
