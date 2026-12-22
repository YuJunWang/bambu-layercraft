[繁體中文](./README.md) | [English](./README.en.md)

# Bambu Print Craft

Send Code-CAD or `.stl` / `.3mf` models from Antigravity through deterministic mesh checks, fine Bambu Studio `.3mf` tuning, and a human-gated print handoff.

> **Unofficial community plugin.** Not affiliated with Bambu Lab. Ships zero credentials and no proprietary profiles.

![Code-to-CAD closed assembly, exploded view, and support-free build plate](./assets/spiral_sphere_preview.png)

## Install & Enable

Make sure [uv](https://docs.astral.sh/uv/) (`uvx`), [Bambu Studio](https://bambulab.com/en/download/studio), and Python 3.10+ are installed:

1. **Clone into your Antigravity plugins directory**
   - Windows PowerShell:
     ```powershell
     git clone https://github.com/YuJunWang/bambu-print-craft.git "$env:USERPROFILE\.gemini\config\plugins\bambu-print-craft"
     ```
   - macOS / Linux:
     ```bash
     git clone https://github.com/YuJunWang/bambu-print-craft.git ~/.gemini/config/plugins/bambu-print-craft
     ```
2. **Start using it**
   Refresh or restart Antigravity, open a new chat, and ask: `"Sync my Bambu Studio setup and current printer / AMS status."`

> **Tip:** Toggle `bambu-print-craft` off in **Customizations / Plugins** when not printing to unload its 90 MCP tools and save context. On Windows, if `uvx` is not found on `PATH`, point `mcp_config.json` locally to `uvx.exe` without committing the path.

## What It Does

1. **Bambu Studio MCP ([mcp_config.json](./mcp_config.json))**
   Runs `uvx unofficial-bambu-mcp` to sync presets and AMS trays, edit height ranges, paint localized fuzzy skin or supports, and hand projects to Bambu Studio.
2. **6-Stage Print SOP ([SKILL.md](./skills/bambu-print-craft/SKILL.md))**
   Covers hardware intake ([printers.json](./skills/bambu-print-craft/profiles/printers.json) defaults to `h2d`, switchable to `h2s`, `h2c`, `p1s`, `x1c`, `a1`, `a1_mini`), DfAM clearances ([dfam_and_tolerances.md](./skills/bambu-print-craft/references/dfam_and_tolerances.md)), `.3mf` modifier rules ([slicing_and_3mf_audit.md](./skills/bambu-print-craft/references/slicing_and_3mf_audit.md)), and stop-loss test cuts. Always stops for explicit human confirmation before printing.
3. **Deterministic Audit Scripts (`scripts/`)**
   Provides `audit_stl.py` (watertightness, component count, bed contact area, `Z = 0` seating, envelope fit), `audit_3mf.py` (modifier-aware bounds, `paint_fuzzy_skin` triangle counts, PLA/PETG mixing warnings), and `audit_gcode.py` (critical Z-layer extrusion, bridge angles, and fuzzy-skin layer bands).

![Code-CAD cutaway verifying 0.30 mm thread clearance, internal cavity, and XY snap-locks before slicing](./assets/spiral_sphere_cutaway.png)

## Standalone CLI

Use `python` on Windows or `python3` on macOS / Linux:

```bash
python3 skills/bambu-print-craft/scripts/audit_stl.py --printer h2d path/to/part.stl
python3 skills/bambu-print-craft/scripts/audit_3mf.py --printer h2d path/to/plate.3mf
python3 skills/bambu-print-craft/scripts/audit_gcode.py --check-z 9.0,21.6 path/to/plate-sliced.3mf
```

## License

[MIT License](./LICENSE).
