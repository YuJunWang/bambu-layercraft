<p align="center">
  <img src="./assets/logo.svg" width="72" alt="Bambu Print Craft logo" />
</p>

<h1 align="center">Bambu Print Craft</h1>

<p align="center"><strong>Keep trial-and-error in code, not on the build plate.</strong></p>

<p align="center">
  <a href="https://github.com/YuJunWang/bambu-print-craft/actions/workflows/ci.yml"><img src="https://github.com/YuJunWang/bambu-print-craft/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <img src="https://img.shields.io/badge/version-0.2.0-00AE42" alt="Version 0.2.0" />
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT License" /></a>
</p>

<p align="center">
  <a href="./README.md">繁體中文</a> · <a href="./README.en.md">English</a>
</p>

![Code-to-CAD closed assembly, exploded view, and support-free build plate](./assets/spiral_sphere_preview.png)

<p align="center"><em>A 4-part spiral sphere generated purely in code: closed assembly, exploded mechanics, and a 100% support-free plate.</em></p>

---

## Why This Exists

Most wasted filament in Code-CAD printing comes from the same small traps:

- Turning fuzzy skin on globally and chewing up a `0.30 mm` thread clearance.
- Thin blades or snap tips getting silently dropped during slicing.
- Redoing height-range reinforcement, local textures, and AMS checks after every revision.

`bambu-print-craft` pairs [unofficial-bambu-mcp](https://github.com/danielefinocchiaro/unofficial-bambu-mcp) with a **6-stage print SOP** and **3 deterministic Python gates**. Your agent syncs local hardware, audits geometry and sliced G-code, tunes fine `.3mf` overrides, and always stops for your approval before printing.

---

## What You Can Ask

- "Sync my Bambu Studio presets and show what is loaded in the AMS right now."
- "Audit this STL for the H2D, confirm it sits at `Z = 0`, and reinforce the bottom `6 mm` with 4 walls."
- "Paint fine fuzzy skin on the outer wall only—avoiding the `45°` chamfer and threads—then confirm `Z = 21.6 mm` actually extrudes."

---

## 3 Deterministic Gates

Scripts check the numbers before and after slicing instead of letting an LLM guess.

| Gate | Script | What It Catches |
| :--- | :--- | :--- |
| **Mesh** | [audit_stl.py](./skills/bambu-print-craft/scripts/audit_stl.py) | Non-manifold edges, stray bodies, tiny bed contact on tall parts, `Z ≠ 0`, oversized parts |
| **Project** | [audit_3mf.py](./skills/bambu-print-craft/scripts/audit_3mf.py) | Modifier-excluded real bounds, `paint_fuzzy_skin` triangle counts, PLA/PETG mixing |
| **Toolpath** | [audit_gcode.py](./skills/bambu-print-craft/scripts/audit_gcode.py) | Temp peaks, missing extrusion at critical Z layers, bridge angles, fuzzy-skin layer bands |

![Code-CAD cutaway verifying 0.30 mm thread clearance, internal cavity, and XY snap-locks before slicing](./assets/spiral_sphere_cutaway.png)

<p align="center"><em>Cutaway checks lock down 0.30 mm thread gaps, internal cavities, and XY snap-locks before a single gram gets extruded.</em></p>

Loaded on demand by [SKILL.md](./skills/bambu-print-craft/SKILL.md):

- **Printer envelopes** → [printers.json](./skills/bambu-print-craft/profiles/printers.json) (defaults to `h2d` with bed center & dual-nozzle zone; switchable to `h2s`, `h2c`, `p1s`, `x1c`, `a1`, `a1_mini`)
- **Clearances & grain rules** → [dfam_and_tolerances.md](./skills/bambu-print-craft/references/dfam_and_tolerances.md) (`44°` self-supporting threads, dual-depth engraving, stop-loss test cuts)
- **Fine slicer recipes** → [slicing_and_3mf_audit.md](./skills/bambu-print-craft/references/slicing_and_3mf_audit.md) (surgical per-triangle fuzzy skin, single-color multi-texture slabs, MCP workarounds)

---

## Quick Start

Install [uv](https://docs.astral.sh/uv/) (`uvx`), [Bambu Studio](https://bambulab.com/en/download/studio), and Python 3.10+ first:

1. **Clone into your Antigravity plugins directory**
   - Windows PowerShell:
     ```powershell
     git clone https://github.com/YuJunWang/bambu-print-craft.git "$env:USERPROFILE\.gemini\config\plugins\bambu-print-craft"
     ```
   - macOS / Linux:
     ```bash
     git clone https://github.com/YuJunWang/bambu-print-craft.git ~/.gemini/config/plugins/bambu-print-craft
     ```
2. **Refresh Antigravity and run your first prompt**
   Open a new chat and ask: `"Sync my Bambu Studio setup and current printer / AMS status."`

> **Context tip:** Toggle `bambu-print-craft` off in **Customizations / Plugins** when not printing to unload all 90 MCP tools immediately. On Windows, if `uvx` is missing from `PATH`, point `mcp_config.json` locally to `uvx.exe` without committing the path.

<details>
<summary><strong>Run standalone CLI checks without AI</strong></summary>

Use `python` on Windows or `python3` on macOS / Linux:

```bash
python3 skills/bambu-print-craft/scripts/audit_stl.py --printer h2d --expect-single-body path/to/part.stl
python3 skills/bambu-print-craft/scripts/audit_3mf.py --printer h2d path/to/plate.3mf
python3 skills/bambu-print-craft/scripts/audit_gcode.py --check-z 9.0,21.6 path/to/plate-sliced.3mf
```

</details>

---

<sub>Unofficial community plugin. Not affiliated with Bambu Lab. Zero credentials and no proprietary profiles. Licensed under the <a href="./LICENSE">MIT License</a>.</sub>
