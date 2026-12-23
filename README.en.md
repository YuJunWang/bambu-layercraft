<p align="center">
  <img src="./assets/logo.svg" width="72" alt="LayerCraft logo" />
</p>

<h1 align="center">LayerCraft</h1>

<p align="center"><strong>Bambu Studio & Code-CAD 3D Printing Plugin & MCP — Keep trial-and-error in code, not on the build plate.</strong></p>

<p align="center">
  <a href="https://github.com/YuJunWang/bambu-layercraft/actions/workflows/ci.yml"><img src="https://github.com/YuJunWang/bambu-layercraft/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <img src="https://img.shields.io/badge/version-0.3.0-00AE42" alt="Version 0.3.0" />
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT License" /></a>
</p>

<p align="center">
  <a href="./README.md">繁體中文</a> · <a href="./README.en.md">English</a>
</p>

![Code-to-CAD closed assembly, exploded view, and support-free build plate](./assets/spiral_sphere_preview.png)

<p align="center"><em>A 4-part spiral sphere generated purely in code: closed assembly, exploded mechanics, and a 100% support-free plate.</em></p>

---

## Why LayerCraft?

Most wasted filament in Code-CAD printing comes from the same small traps:

- Turning fuzzy skin on globally and chewing up a `0.30 mm` thread clearance.
- Thin blades or snap tips getting silently dropped during slicing.
- Starting a 10-hour plate with an untested spool, recess depth, or texture combo.

**LayerCraft** pairs an original 6-tool Python MCP server (`layercraft-core`) side-by-side with [unofficial-bambu-mcp](https://github.com/danielefinocchiaro/unofficial-bambu-mcp) and a 6-stage manufacturing SOP. Your agent audits everything deterministically and stops for your approval before printing.

---

## Dual-MCP Architecture

| MCP Server | Role |
| :--- | :--- |
| **`layercraft-core`** (original, 6 tools) | `layercraft_list_printers`, `layercraft_audit_stl`, `layercraft_audit_3mf`, `layercraft_audit_gcode`, `layercraft_generate_test_coupon`, `layercraft_paint_fuzzy_zone` |
| **`layercraft-studio`** (upstream dependency) | Powered by [unofficial-bambu-mcp](https://github.com/danielefinocchiaro/unofficial-bambu-mcp) (MIT) — handles Bambu Studio `.3mf` editing, slicing, calibration towers, presets, and printer/AMS sync |

---

## 3 Gates + Risk-Triggered Test Coupons

Scripts verify the numbers before and after slicing instead of letting an LLM guess.

| Gate | Tool / Script | What It Catches |
| :--- | :--- | :--- |
| **Mesh** | `layercraft_audit_stl` / [audit_stl.py](./skills/layercraft/scripts/audit_stl.py) | Non-manifold edges, stray bodies, tiny bed contact on tall parts, `Z ≠ 0`, oversized parts |
| **Project** | `layercraft_audit_3mf` / [audit_3mf.py](./skills/layercraft/scripts/audit_3mf.py) | Modifier-excluded real bounds, `paint_fuzzy_skin` triangle counts, PLA/PETG mixing |
| **Toolpath** | `layercraft_audit_gcode` / [audit_gcode.py](./skills/layercraft/scripts/audit_gcode.py) | Temp peaks, missing extrusion at critical Z layers, bridge angles, fuzzy-skin layer bands |
| **Coupons** | `layercraft_generate_test_coupon` / [generate_test_coupon.py](./skills/layercraft/scripts/generate_test_coupon.py) | Watertight **`clearance`** ladder, **`texture`** 4-cell swatch, and **`wall-overhang`** fin + bridge coupons |

When an unverified condition appears (new filament fit, untested texture/recess depth, thin backlit walls, overhangs, or prints `> 4–6 h`), your agent follows [test_coupons.md](./skills/layercraft/references/test_coupons.md) and asks whether to put a `15–25 min` coupon on **Plate 2** first. Pure filament calibration delegates to upstream `make_flow_test`, `make_pa_tower`, and `make_vfa_test`.

![Code-CAD cutaway verifying 0.30 mm thread clearance, internal cavity, and XY snap-locks before slicing](./assets/spiral_sphere_cutaway.png)

<p align="center"><em>Cutaway checks lock down 0.30 mm thread gaps, internal cavities, and XY snap-locks before a single gram gets extruded.</em></p>

Playbooks loaded on demand by [SKILL.md](./skills/layercraft/SKILL.md):
- [printers.json](./skills/layercraft/profiles/printers.json) — defaults to `h2d` (bed center & dual-nozzle zone); switchable to `h2s`, `h2c`, `p1s`, `x1c`, `a1`, `a1_mini`
- [dfam_and_tolerances.md](./skills/layercraft/references/dfam_and_tolerances.md) — `44°` self-supporting threads, dual-depth engraving, datum cubes, cooling
- [slicing_and_3mf_audit.md](./skills/layercraft/references/slicing_and_3mf_audit.md) — surgical per-triangle fuzzy skin, multi-texture `modifier_part` recipes, MCP workarounds

---

## Quick Start

Install [uv](https://docs.astral.sh/uv/) (`uv` / `uvx`), [Bambu Studio](https://bambulab.com/en/download/studio), and Python 3.10+:

### Antigravity Plugin (Dual MCP + Skill)

1. **Clone into your plugins directory**
   - Windows PowerShell:
     ```powershell
     git clone https://github.com/YuJunWang/bambu-layercraft.git "$env:USERPROFILE\.gemini\config\plugins\layercraft"
     ```
   - macOS / Linux:
     ```bash
     git clone https://github.com/YuJunWang/bambu-layercraft.git ~/.gemini/config/plugins/layercraft
     ```
2. **Refresh Antigravity and start a new chat**
   Ask: `"Sync my Bambu Studio setup and current printer / AMS status."`

> **Context tip:** Toggle `LayerCraft` off in **Customizations / Plugins** when not printing to unload both MCP servers (96 tools) immediately.

### Standalone `layercraft-core` MCP (Claude Code / Cursor / etc.)

```bash
uvx --from git+https://github.com/YuJunWang/bambu-layercraft.git layercraft-mcp
```

<details>
<summary><strong>Run standalone CLI checks without AI</strong></summary>

Use `python` on Windows or `python3` on macOS / Linux:

```bash
python3 skills/layercraft/scripts/audit_stl.py --printer h2d --expect-single-body path/to/part.stl
python3 skills/layercraft/scripts/audit_3mf.py --printer h2d path/to/plate.3mf
python3 skills/layercraft/scripts/audit_gcode.py --check-z 9.0,21.6 path/to/plate-sliced.3mf
python3 skills/layercraft/scripts/generate_test_coupon.py --mode clearance --out clearance.stl --manifest clearance.json
```

</details>

---

<sub>Unofficial community plugin, not affiliated with Bambu Lab. Slicing integration powered by <a href="https://github.com/danielefinocchiaro/unofficial-bambu-mcp">unofficial-bambu-mcp</a> (MIT). Ships zero credentials and no proprietary profiles. <a href="./LICENSE">MIT License</a>.</sub>
