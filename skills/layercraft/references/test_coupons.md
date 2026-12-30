# Quick Test Coupon & Risk-Trigger Guide

Use this matrix in **Stage 4** (after slicing, before Stage 5 human preflight approval). Only prompt the user when a risk condition is present **and** has not already been marked verified in the project's `AGENTS.md` / `*_manifest.json`.

## 1. Unverified-Condition Trigger Matrix

| Unverified Condition | Recommended Coupon / Action | Typical Print | What It Verifies |
| :--- | :--- | :--- | :--- |
| **Clearance / shrinkage** (new filament, dovetails, pins, snap-fits, threads) | `generate_test_coupon.py --mode clearance` (default gaps: `0.20, 0.25, 0.30, 0.35 mm`) | `15–20 min` / `~6 g` | Best sliding vs. press-fit gap with the actual spool and nozzle |
| **Surface texture / shallow engraving / localized fuzzy skin** | `generate_test_coupon.py --mode texture` (default depths: `0.32, 0.48, 0.64, 0.48 mm`) | `20–25 min` / `~7 g` | Compare `Ironing`, `Concentric`, `Dense Hilbert`, `Octagram`, recess crispness, and outer fuzzy wall |
| **Thin backlit walls / `40°–50°` overhangs / bridge span** | `generate_test_coupon.py --mode wall-overhang` (default walls: `0.88, 1.20, 1.65, 2.20 mm`) | `15–20 min` / `~6 g` | Light diffusion, dual-wall rigidity, overhang limit, and `10 mm` bridge sag |
| **Unique curved mechanism or long print (`> 4–6 h`)** | Cut a local section of the source model with `cut_object` (e.g., `Z = 0–16 mm` collar/thread slice) | `20–40 min` / `8–18 g` | Actual latch feel, thread lead-in, and seam finish on the real geometry |
| **Airtight `2.0°` Morse taper / swappable socket fit** | Print 1 mouthpiece/spigot + short socket stub (`cut_object`) | `~20 min` / `~15 g` | Press-fit seating depth, air seal, and lip/grip feel before full multi-hour kit |
| **Pure filament calibration (flow / PA / VFA)** | Delegate to `unofficial-bambu-mcp`: `make_flow_test`, `make_pa_tower`, `make_vfa_test` | Varies | Extrusion multiplier, pressure advance, and ringing speeds |

## 2. Prompt Pattern (Keep It Brief & Optional)

When a trigger fires, ask before Stage 5 approval:

> Detected unverified condition(s): `[condition]`. Full plate estimate: `[time / grams]`.
> Print a quick `[mode]` test coupon (`~15–25 min`, `~6–7 g`) first?
> - **A. Test first** (default: add to **Plate 2** of the same `.3mf`, or export `*_test.3mf` if preferred)
> - **B. Skip** (already verified; proceed directly to full-plate preflight)

## 3. Recording Verified Conditions

After physical inspection, record the verified filament, nozzle, clearance, or texture preset in the project's `AGENTS.md` or `dfam_and_tolerances.md` so future revisions skip redundant prompts.
