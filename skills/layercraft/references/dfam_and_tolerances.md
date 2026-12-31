# DfAM & Tolerance Reference Rules

Distilled from real-world Code-CAD projects (`numpy` + `trimesh` + `manifold3d`) printed on Bambu Lab hardware.

## 1. Hardware-First Intake
- Lock target printer build volume, bed center (`bed_center_xy_mm`), and nozzle diameter first (default `0.4 mm` nozzle).
- **Minimum Dual-Wall Floor**: Keep structural/optical thin walls `>= 0.88–0.90 mm` for a `0.4 mm` nozzle to ensure at least 2 continuous perimeters and avoid single-wall pinholes.
- Measure physical COTS hardware (sockets, bolts, `1.75 mm` filament axle pins) before locking CAD dimensions.
- **Fine-Step Internal Reverse-Engineering Before Functional Redesign**: Before modifying an existing functional `.3mf`/STL (acoustic, fluidic, or compliant mechanisms), slice the reference mesh at `1–2 mm` Z intervals to measure actual internal bore diameters, throat bottlenecks, wall thicknesses, and total path length—never overwrite working internal geometry with textbook standard dimensions based on coarse single-layer checks.

## 2. Support-Free Geometry First
- Design overhangs, internal domes, and embossed reliefs at `>= 45°` from horizontal (e.g., `45°` gothic domes, `49°` relief bevels).
- **Self-Supporting Trapezoidal Threads**: Use `43.8°–44.3°` flank angles with fade-in/fade-out lead ends so threads print cleanly without support.
- **Pure-Round Exterior + Hidden `45°` Teardrop Bore Ceiling**: For arch-up circular bends, keep the exterior circular while morphing the internal bore apex into `45°` tangent walls truncated with a `<= 2.4 mm` flat micro-bridge (`>= 1.3 mm` solid apex wall) so bores print support-free with zero stringing.

## 3. Clearances & Fit Baselines (`0.4 mm` Nozzle)
- **Trapezoidal threads (radial clearance)**: `0.30–0.35 mm` single-side clearance (`M8` coarse hardware `0.30 mm`, large container threads `0.30–0.35 mm`).
- **Sliding / dovetail / PETG press-fit**: `0.25–0.45 mm` single-side clearance depending on friction target (`0.25 mm` snug PETG dovetail, `0.45 mm` easy slip fit).
- **Self-Compensating `2.0°` Morse Taper Press-Fit**: For glue-free airtight tubes or swappable mouthpieces (`L = 13 mm`, `tan 2° ≈ 0.0349`), size the male root `+0.10 mm` larger than the female entry radius so joints lock airtight across `7.8–12.4 mm` engagement despite `±0.08 mm` FDM tolerance drift.
- **FDM Press-Fit Airtightness Guardrail**: Mechanical lock on dry-fit FDM Morse tapers does not guarantee zero micro-leakage across layer ridges. Minimize modular joint count on acoustic/fluidic ducts, apply a thin film of petroleum jelly / slide grease during test assembly, and bond/seal once verified.
- **Deterministic Interference Check**: Verify `0.00 mm³` boolean intersection across assembly and rotation sweep angles, and positive engagement volume on snap detents / hard-stops.

## 4. XY Layer-Grain Mechanics
- Never orient high-tensile hooks, eye-bolts, cantilever snap arms, or retaining pins vertically along the Z axis where interlayer delamination happens.
- **Flat-Print Double-Flats & XY Cantilevers**: Add symmetric flats to ring bolts so they lie flat on the bed, and design snap arms in the XY plane so extruded paths carry bending loads.
- **Protected-Housing XY Cantilevers & Zero-Creep Side Detents**: Avoid cutting open cantilever arms into exposed load-bearing parts (e.g., knife blades). Keep the working part 100% solid with a shallow chamfered side pocket (`~0.5 mm` deep, `>= 1.4 mm` backing wall), hide the flexing XY cantilever leaf inside the thick outer housing, and leave `~0.10 mm` seated clearance inside the pocket for zero PLA creep. Keep bending strain $\varepsilon = 3h\delta / (2L^2) < 1.5\%$.
- Reinforce unavoidable vertical snap fingers with `45°` rear gusset ribs (`>= 2.0–2.4 mm`) and root fillets.

## 5. Single-Color Engraving, Alignment & Manifests
- **Dual-Depth Engraving**: Use `0.48–0.55 mm` shallow recesses (~3 layers at `0.16 mm`) for crisp shadow contrast without catching dust or feeling sharp; reserve `0.70–1.00 mm` for primary deep accents. Keep bottom-face markings un-mirrored when viewed from `-Z`, and align `bridge_angle` with the dominant stroke angle.
- **Hidden Mating-Face Identification Dots**: When batch-printing visually similar tolerance or size variants (`• / •• / •••`), stamp `0.48 mm` deep, `Ø1.5–1.6 mm` dots on hidden mating faces or necks so variants stay distinguishable without spoiling exterior aesthetics.
- **Datum Cubes for Boolean Alignment**: Add temporary out-of-body datum cubes to cutter STLs so `import_model` + `boolean_objects` align within `<= 0.001 mm` (the cubes vanish after boolean subtraction).
- **Manifest-Driven Single Source of Truth**: Export a `*_manifest.json` from the CAD generator carrying part coordinates, engraving polygons, and texture Z bands so downstream `.3mf` painting and G-code audit scripts never duplicate magic numbers.
- **`manifold3d` Gotchas**: Always normalize 2D `CrossSection` polygons to CCW winding (CW polygons silently return empty manifolds and poison downstream booleans). Avoid `revolve()` edges at `r = 0` or coincident radii with mismatched segment counts—use `Manifold.cylinder()` for collars/sockets and verify `trimesh.load_mesh(stl).is_watertight` after binary STL export.

## 6. Stability, Cooling & Stop-Loss Test Prints
- **Tall / Narrow Print Stability**: Target `>= 180 mm²` bed contact area (or add an outer brim: `5 mm` width, `0.12 mm` gap).
- **Cooling for Small Upper Features**: Prefer `by layer` printing (or batch multiple copies on one plate) so thin upper hooks, latches, and spires share layer cooling time.
- **High-Value Stop-Loss Test Prints**: Before committing multi-hour prints (`> 6 h`) or unverified material/texture/clearance combos, cut a small test piece or swatch plate (e.g., `Z = 0–16 mm` collar/thread slice, coupler + pin pair, or compact multi-texture swatch). Validate fit, click feel, and surface finish, then update the generator config before full-plate printing.
