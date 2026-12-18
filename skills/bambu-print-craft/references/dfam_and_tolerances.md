# DfAM & Tolerance Reference Rules

Distilled from real-world Code-CAD projects (`numpy` + `trimesh` + `manifold3d`) printed on Bambu Lab hardware.

## 1. Hardware-First Intake
- Lock target printer build volume and nozzle diameter first (default `0.4 mm` nozzle).
- **Minimum Dual-Wall Floor**: Keep structural/optical thin walls `>= 0.88–0.90 mm` for a `0.4 mm` nozzle to ensure at least 2 continuous perimeters and avoid single-wall pinholes.
- Measure physical COTS hardware (sockets, bolts, `1.75 mm` filament axle pins) before locking CAD dimensions.

## 2. Support-Free Geometry First
- Design overhangs, internal domes, and embossed reliefs at `>= 45°` from horizontal (e.g., `45°` gothic domes, `49°` relief bevels).
- **Self-Supporting Trapezoidal Threads**: Use `43.8°–44.3°` flank angles with fade-in/fade-out lead ends so threads print cleanly without support.

## 3. Clearances & Fit Baselines (`0.4 mm` Nozzle)
- **Trapezoidal threads (radial clearance)**: `0.30–0.35 mm` single-side clearance (`M8` coarse hardware `0.30 mm`, large container threads `0.30–0.35 mm`).
- **Sliding / dovetail / PETG press-fit**: `0.25–0.45 mm` single-side clearance depending on friction target (`0.25 mm` snug PETG dovetail, `0.45 mm` easy slip fit).
- **Deterministic Interference Check**: Verify `0.00 mm³` boolean intersection across assembly and rotation sweep angles, and positive engagement volume on snap detents / hard-stops.

## 4. XY Layer-Grain Mechanics
- Never orient high-tensile hooks, eye-bolts, cantilever snap arms, or retaining pins vertically along the Z axis where interlayer delamination happens.
- **Flat-Print Double-Flats & XY Cantilevers**: Add symmetric flats to ring bolts so they lie flat on the bed, and design snap arms in the XY plane so extruded paths carry bending loads.
- Reinforce unavoidable vertical snap fingers with `45°` rear gusset ribs (`>= 2.0–2.4 mm`) and root fillets.

## 5. High-Value Stop-Loss Test Prints
- Before committing multi-hour prints (`> 6 h`) or unverified material/clearance combos (e.g., PETG shrinkage), cut a small physical test piece:
  - Example: `Z = 0–16 mm` collar/thread slice, or an isolated coupler + pin pair.
  - Validate fit, click feel, and translucency on the test piece, then update the generator config before full-plate printing.
