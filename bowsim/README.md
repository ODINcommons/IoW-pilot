# bowsim — programmable bow physics & design simulator

A Python engine, CLI and interactive workspace that predicts a bow's static and
structural behaviour from any combination of geometry and materials. It covers
straight, working-recurve and static-recurve (siyah) bows, multi-layer laminates,
and natural or modern materials. Everything is scriptable for parameter sweeps
and design ranking.

> **Status: MVP (phase 1 of 4).** It contains the geometry engine, the laminate
> and material system, the nonlinear static FEM solver (bracing + force-draw),
> stress and viability checks, the JSON/Python API, sweeps with ranking, the CLI
> and a Streamlit workspace. The dynamic Newmark-β shot simulation (arrow speed,
> efficiency, virtual mass, hand shock) is phase 2. See the [roadmap](#roadmap).

![Horn-wood-sinew bow with siyahs](docs/example-output/horn_bow_siyah.report.png)

*A static-recurve composite bow. Left: unbraced (grey), braced (blue) and
full draw, coloured by stress utilisation; the rigid siyahs are dark. Right:
the force-draw curve shows the classic siyah behaviour. Draw force rises
steeply while the string rides the bridges, the bridges lift off at about
205 mm, then a long, flat, "pre-loaded" curve follows (hump ratio 1.21,
q = 0.48).*

---

## 1. Tech stack (proposal and what was built)

| Layer | Choice | Why |
|---|---|---|
| Numerical core | **Python 3.10+, NumPy, SciPy** | Dense small systems (≈150 DOF) are solved fastest with LAPACK. Vectorised element routines; about 0.3–2 s per bow. |
| Schema / API | **pydantic v2** | One schema for JSON files, Python objects and auto-generated JSON Schema (`bowsim schema`). Validation errors name the offending field. |
| Plots / reports | **Matplotlib** | Headless PNG reports from the CLI and in batch sweeps. |
| Interactive UI (MVP) | **Streamlit** | A working workspace in about 250 lines that calls the same API. |
| Batch | `concurrent.futures` process pool | Parameter sweeps scale across cores. BLAS is pinned to one thread per process, because multithreaded BLAS only slows down matrices this small. |
| Later (phase 4) | FastAPI + React/Plotly front end | Animated shot playback and richer interaction. The JSON schema is already the API contract. |
| Possible later speed-up | Numba or a banded/sparse solver | Only if sweeps of more than about 10⁴ designs become routine. |

## 2. Project structure

```
bowsim/
├── pyproject.toml            # pip install -e .[ui,test]  ->  `bowsim` CLI
├── src/bowsim/
│   ├── model.py              # pydantic schema: BowModel (JSON <-> Python), user units (mm, deg, GPa, MPa, g)
│   ├── materials.py          # preset library: natural, modern/aerospace, strings (editable)
│   ├── geometry.py           # profile segments, PCHIP tapers, riser, golden-ratio layout, meshing
│   ├── section.py            # laminate stiffness C_ee/C_ek/C_kk, shaped sections (alpha_D), fibre stresses
│   ├── fem.py                # corotational 2-D Euler-Bernoulli beam (vectorised, consistent tangent)
│   ├── string.py             # tension-only string, convex-hull contact walk over belly/bridge/nock points
│   ├── build.py              # BowModel -> discrete half-bow assembly
│   ├── statics.py            # bracing + force-draw by arc-length path following, snap handling
│   ├── metrics.py            # performance, comfort, stress and viability outputs
│   ├── sweep.py              # sweeps (grid/zip), draw-weight normalisation, constraints, ranking, CSV
│   ├── plotting.py           # geometry/stress map, force-draw, energy, layer stresses
│   ├── api.py                # simulate(), variant(), dotted-path helpers
│   └── cli.py                # bowsim run | sweep | schema | materials | golden
├── app/streamlit_app.py      # interactive workspace
├── examples/                 # 4 bows + sweep specs
├── tests/                    # 37 tests: FE/tangent/string FD checks, beam theory, invariants
└── docs/example-output/      # report PNGs for the examples
```

## 3. Quick start

```bash
cd bowsim
pip install -e ".[ui,test]"

bowsim run examples/glass_recurve.json -o out/       # summary + out/*.results.json + report PNG
bowsim sweep examples/sweeps/setback_vs_backing.json -o sweep.csv -j 4
bowsim materials                                      # material library
bowsim golden --riser-length 560                      # golden-ratio riser layout
bowsim schema > bow.schema.json                       # JSON Schema of the model
streamlit run app/streamlit_app.py                    # interactive workspace
pytest                                                # test suite (about 20 s)
```

Python:

```python
import bowsim

res = bowsim.simulate("examples/horn_bow_siyah.json")
res.metrics["draw_weight_lbf"], res.metrics["static_quality_q"]
res.draw, res.force, res.stiffness          # force-draw curve and exact dF/dx (SI)

# vary anything by dotted path
m2 = bowsim.variant(res.assembly.model, **{"limb.siyah.angle_deg": 35, "riser.setback_mm": 15})

# sweep + rank (each design normalised to 35 lbf by scaling limb width)
rows = bowsim.sweep("examples/glass_recurve.json",
                    {"riser.setback_mm": {"linspace": [0, 25, 6]},
                     "limb.layers.0.material": ["e_glass", "carbon_sm"]},
                    normalize_draw_weight_lbf=35)
best = bowsim.rank(rows, by=["-static_quality_q"],
                   constraints={"max_stress_utilisation": {"max": 1.0}})
```

### Model file (abridged)

```jsonc
{
  "riser": {"length_mm": 533, "setback_mm": 10, "limb_angle_deg": -12,
            "fadeout_mm": 40, "golden_layout": false},
  "limb": {
    "profile": [                                     // chained segments from the pocket outward
      {"type": "line", "length_mm": 260},
      {"type": "arc", "length_mm": 160, "turn_deg": 75},              // + = toward the back
      {"type": "spiral", "length_mm": 190, "turn_deg": 80},           // golden/Fibonacci spiral
      {"type": "clothoid", "length_mm": 100, "k0_per_m": 0, "k1_per_m": 8},
      {"type": "curvature_spline", "length_mm": 120, "pos": [0, 0.5, 1], "curvature_per_m": [0, 3, 6]},
      {"type": "kink", "turn_deg": 20}
    ],
    "width": {"pos": [0, 0.6, 1], "mm": [44, 32, 14]},             // PCHIP taper over relative arc length
    "layers": [                                                      // back -> belly
      {"material": "e_glass", "thickness": 0.8},
      {"material": "hard_maple", "thickness": {"pos": [0, 1], "mm": [3.4, 2.3]}},
      {"material": "e_glass", "thickness": 0.8}
    ],
    "section": {"shape": "laminate"},               // or elliptical | d_shape | ring (+ alpha override)
    "siyah": {"length_mm": 170, "angle_deg": 50, "bridge_height_mm": 10, "mass_g": 18}
  },
  "string": {"material": "fastflight", "strands": 16},
  "draw": {"brace_height_mm": 210, "draw_length_mm": 711, "steps": 80},
  "arrow": {"mass_g": 26},
  "materials": {"my_osage": {"base": "osage", "E_GPa": 12.4}},     // custom / overridden materials
  "settings": {"safety_factor": 1.2}
}
```

## 4. Physics and numerics (phase 1)

**Coordinates.** The grip pivot is the origin. y runs along the bow and x points
toward the archer, which is the draw direction. Brace height and draw length are
measured from the pivot. The profile curve is the limb *back*; positive turns
bend toward the back (reflex/recurve). A positive riser `setback_mm` is
*reflex*: the pockets sit toward the target, so the limbs are further from a
string at a given brace height.

**Sections.** For each layer, `C_ee = Σ E_i A_i`, `C_ek = −Σ E_i A_i y_i` and
`C_kk = Σ E_i I_i` about the back. Fibre stress is `σ = E_i (ε − κ y)` at both
faces of every layer. Shaped single-material sections use
`α_D = I / (A e²)`: rectangle 1/3, ellipse 0.250, D-shape 0.255 and ring 0.453,
each with an editable area factor and centroid. Tapers use monotone PCHIP
(Fritsch–Carlson) interpolation, which never overshoots its knots, so dimensions
stay strictly positive. PCHIP is C¹ rather than C². No cubic spline can be both
C² and shape-preserving in general, so positivity was chosen.

**Limb elements.** Corotational 2-D Euler–Bernoulli beams with the coupled
axial–bending laminate law and a consistent tangent (material plus geometric
stiffness, verified against finite differences). The riser is rigid and clamps
the limb root. A fadeout zone stiffens the root with a smooth multiplier.
**Rigid siyahs are exact.** Their nodes are slaved to the ear-base node through
a nonlinear rigid-body map rather than penalised with a huge stiffness, which
keeps the tangent well conditioned.

**String.** A tension-only linear-elastic string with `EA = strands × strand EA`
and an energy `½ EA/L₀ (L − L₀)²`. Compression stiffness is near zero (×1e-9).
Its path is the taut convex chain, found by a gift-wrapping hull walk from the
string centre through candidate points rigidly attached to limb nodes: belly
surfaces, string bridges and the nock. That chain gives working-recurve belly
contact and siyah-bridge contact with exact gradient and Hessian.

**Bracing.** The string centre is held at brace height and the string starts
just taut (over-long). It is shortened along the equilibrium path using
**pseudo-arc-length continuation** in (limb DOFs, string length), so limbs that
turn over or snap during bracing are followed rather than lost. The path stops
where the string leaves the centre vertically, which means zero load on the
string centre. Illinois regula falsi refines that crossing to 1e-11.

**Draw.** The string-centre position is the controlled parameter, again with
arc-length continuation, so negative slopes and snap-backs are handled. When the
static path genuinely *folds* (for example a string leaving a bridge lets an ear
snap), the solver jumps to the neighbouring equilibrium by energy-minimising
modified Newton and records a warning. The curve stiffness dF/dx is exact,
obtained by static condensation of the equilibrium tangent.

**Verification (in `tests/`).** The suite checks:

* Tangents against finite differences (element about 1e-8, string about 1e-10).
* Small-deflection cantilever against PL³/3EI.
* Large tip moment rolling the beam into the exact quarter circle.
* Energy balance ∫F dx = ΔΠ (error below 1e-4).
* Exact stiffness against differences of F.
* Zero string-centre load at brace.
* Mesh convergence (0.2% from 60 to 120 elements).
* Width scaling changes force but not stress.
* Golden-spiral curvature ratio of φ per quarter turn.

### Outputs (every run)

| Group | Quantities |
|---|---|
| Performance | Draw weight, stored energy A (also checked by energy balance), SE/PDF, Klopsteg/Kooi static quality `q = A / (D·F(D))` |
| Comfort | Full force-draw and stiffness curve, hump energy and hump ratio (A against a linear F-D), late-draw stacking (lbf/in over the last 2"), string tension at brace, full draw and maximum |
| Structure | Fibre stresses for every layer and face along the limb, utilisation against the working limits (with safety factor), critical location per layer |
| Viability flags | Overstressed layers, lateral stability (width < thickness), braced-equilibrium stability (eigenvalue of the free-string tangent), snap/limit points while bracing or drawing, unstable draw states, unbraceable geometry |
| Pending (phase 2) | Arrow launch velocity, kinetic energy, efficiency η, Klopsteg virtual mass, peak dynamic string force, recoil/hand-shock P(t) |

### Material data

The presets in `materials.py` are **indicative** (natural materials vary by ±30%).
Calibrate them against your own stock and override them per model in
`"materials"`. One known modelling caveat: wood cores laminated between glass or
carbon run at the facing strain. The maple core in the glass example is
therefore flagged at about 165% of its *unconfined* compressive limit. Treat
that flag as conservative for confined cores, not as a predicted failure.

## Roadmap

1. **Phase 1 (this MVP).** Geometry, laminates, materials, static FEM, force-draw, stresses, flags, API, sweeps, CLI, Streamlit.
2. **Phase 2: dynamics.**
   * Lumped mass and inertia (already assembled in `build.py`), plus 1/3 of the string mass at each tip and at the centre.
   * Arrow as a point mass on the string centre until `a_arrow + F_clamp/m_a ≤ 0`.
   * Implicit Newmark-β (average acceleration) with Newton iterations, using the existing tangent.
   * Adaptive time step from the characteristic frequency.
   * Rayleigh damping `D = αK` calibrated from the first limb mode ω₀ and ζ₀, plus string Kelvin–Voigt damping.
   * Run on to 1.5× the launch time to capture peak string force, limb vibration and riser reaction (hand shock).
   * Outputs: c_l, KE, η, virtual mass and time series.
3. **Phase 3: asymmetry and optimiser.**
   * A full-bow model for tillered/asymmetric limbs and nocking-point offset.
   * Gradient-free optimisation (scipy `differential_evolution` / Nelder–Mead) over sweep paths, with constraints.
   * Pareto ranking (speed against stress against hand shock).
4. **Phase 4: front end.** FastAPI service and a React/Plotly workspace with animated shot playback and side-by-side design comparison.

## Licence

Part of the ODINcommons/IoW-pilot repository and released under that
repository's **CC BY-SA 4.0** licence (see `../LICENSE`). Developed with AI
assistance (Claude Code).
