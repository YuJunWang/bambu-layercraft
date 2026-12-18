[繁體中文](./README.md) | [English](./README.en.md)

# Bambu Print Craft

Send Code-CAD or `.stl` / `.3mf` models straight from Antigravity through deterministic mesh checks, fine Bambu Studio `.3mf` tuning, and a human-gated print handoff.

> **Unofficial community project.** Not affiliated with, endorsed by, or supported by Bambu Lab. No proprietary Bambu Studio profiles are redistributed in this repository.

---

## Quick Install (3 Steps)

Make sure [uv](https://docs.astral.sh/uv/) (`uvx`), [Bambu Studio](https://bambulab.com/en/download/studio), and Python 3.10+ are installed first:

1. **Clone into your Antigravity plugins directory**
   - Windows PowerShell:
     ```powershell
     git clone https://github.com/YuJunWang/bambu-print-craft.git "$env:USERPROFILE\.gemini\config\plugins\bambu-print-craft"
     ```
   - macOS / Linux:
     ```bash
     git clone https://github.com/YuJunWang/bambu-print-craft.git ~/.gemini/config/plugins/bambu-print-craft
     ```
2. **Check `uvx` path (Windows note)**
   If Antigravity cannot find `uvx` on `PATH`, point `mcp_config.json` locally to the full `uvx.exe` path. Keep machine-specific paths out of git commits.
3. **Refresh UI and test sync**
   Open a new conversation and ask: `"Sync my Bambu Studio setup and current printer / AMS status."`

---

## Managing Context Size

`unofficial-bambu-mcp` exposes 90 tools. Keeping it loaded during unrelated coding sessions wastes context tokens.

Use the plugin toggle instead:
1. **When not 3D printing**: Open **Customizations / Plugins** in Antigravity and toggle `bambu-print-craft` off. All 90 MCP tools unload immediately with zero token overhead.
2. **When preparing a print**: Toggle it back on.

---

## What Is Inside

1. **MCP Engine ([mcp_config.json](./mcp_config.json))**
   Runs `uvx unofficial-bambu-mcp` with zero credentials to read Bambu Studio presets, inspect AMS slots, edit `.3mf` height ranges, paint localized fuzzy skin or supports, and sync projects with Bambu Studio.
2. **6-Stage Manufacturing Skill ([SKILL.md](./skills/bambu-print-craft/SKILL.md))**
   1. **Sync & Hardware Intake**: Load target limits from [printers.json](./skills/bambu-print-craft/profiles/printers.json) (defaults to `h2d`; switchable to `h2s`, `h2c`, `p1s`, `x1c`, `a1`, `a1_mini`) plus live Bambu Studio / AMS state.
   2. **Deterministic Geometry Gate**: Run [audit_stl.py](./skills/bambu-print-craft/scripts/audit_stl.py) before slicing. Fix non-manifold meshes or floating parts in CAD first.
   3. **Two-Layer Parameter Tuning**: Put clearances (`0.30–0.35 mm` threads) and XY layer-grain orientation in your geometry generator; put height-range reinforcement (`Z = 0–6 mm`) and localized fuzzy skin masks in `.3mf`. See [dfam_and_tolerances.md](./skills/bambu-print-craft/references/dfam_and_tolerances.md) and [slicing_and_3mf_audit.md](./skills/bambu-print-craft/references/slicing_and_3mf_audit.md).
   4. **3MF Audit & Stop-Loss Check**: Run [audit_3mf.py](./skills/bambu-print-craft/scripts/audit_3mf.py) to catch PLA/PETG mixing or unmasked fuzzy skin. Cut small test sections before long prints.
   5. **Human Preflight Gate**: Review printer, nozzle, AMS mapping, and warnings. No print starts without explicit user confirmation.
   6. **Handoff & Feedback**: Open in Bambu Studio or send to the printer, then feed physical fit results back into your generator config.
3. **Deterministic Audit Scripts (`scripts/`)**
   - `audit_stl.py`: Checks watertightness, `is_volume`, `Z = 0` seating, unit sanity, and printer envelope fit (uses `trimesh` when available, with a pure-stdlib binary/ASCII STL fallback).
   - `audit_3mf.py`: Pure Python stdlib `.3mf` unpacker checking object bounding boxes, sliced status, global `fuzzy_skin` traps, and mixed PLA/PETG warnings.

---

## Standalone CLI Usage

Use `python` on Windows or `python3` on macOS / Linux:

1. **Audit an STL mesh**
   ```bash
   python3 skills/bambu-print-craft/scripts/audit_stl.py --printer h2d path/to/part.stl
   ```
2. **Unpack and audit a `.3mf` project**
   ```bash
   python3 skills/bambu-print-craft/scripts/audit_3mf.py --printer h2d path/to/plate.3mf
   ```
3. **Run unit tests**
   ```bash
   python3 -m unittest discover -s tests -v
   ```

---

## Optional Companion MCPs

Pair these separately in your user config if needed:
1. **H2D RTSP camera & LAN Developer Mode direct printing**: [DMontgomery40/bambu-printer-mcp](https://github.com/DMontgomery40/bambu-printer-mcp).
2. **Offline HMS error lookup & Bambu Wiki search**: [Sh0oya/bambu-lab-mcp](https://github.com/Sh0oya/bambu-lab-mcp).

---

## Security Rules

1. Zero credentials ship in this repository.
2. Never commit printer IPs, serial numbers, LAN access codes, cloud tokens, or real sliced `.gcode.3mf` exports containing machine identifiers.
3. `.env`, `.gcode.3mf`, and local overrides are ignored by [.gitignore](./.gitignore).

## License

[MIT License](./LICENSE).
