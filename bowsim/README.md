# bowsim — programmable bow physics & design simulator

A Python engine, CLI and interactive workspace that predicts a bow's static,
dynamic and structural behaviour from any combination of geometry and materials. It covers
straight, working-recurve and static-recurve (siyah) bows, multi-layer laminates,
and natural or modern materials. Everything is scriptable for parameter sweeps
and design ranking.

> **Status: phase 2 of 4.** It contains the geometry engine, the laminate
> and material system, the nonlinear static FEM solver (bracing + force-draw),
> the dynamic Newmark-β shot simulation (arrow speed, efficiency, virtual mass,
> dynamic string force, hand shock, dynamic stresses, animated playback),
> stress and viability checks, the JSON/Python API, sweeps with ranking, the CLI
> and a Streamlit workspace. See the [roadmap](#roadmap).

![Horn-wood-sinew bow with siyahs](docs/example-output/horn_bow_siyah.report.png)

*A static-recurve composite bow. Left: unbraced (grey), braced (blue) and
full draw, coloured by stress utilisation; the rigid siyahs are dark. Right:
the force-draw curve shows the classic siyah behaviour. Draw force rises
steeply while the string rides the bridges, the bridges lift off at about
205 mm, then a long, flat, "pre-loaded" curve follows (hump ratio 1.21,
q = 0.48). Bottom: the shot. The arrow leaves at 22.9 ms at 47 m/s; the heavy
siyahs keep a third of the energy (efficiency 66 %, virtual mass 15 g) and the
string force peaks at 5× the draw weight after the arrow has gone.*

<img src="docs/example-output/horn_bow_siyah.shot.gif" width="260" alt="Shot playback of the siyah bow">

*Shot playback (`bowsim run … --gif`), coloured by the instantaneous stress utilisation.*

---

## 1. Tech stack (proposal and what was built)

| Layer | Choice | Why |
|---|---|---|
| Numerical core | **Python 3.10+, NumPy, SciPy** | Dense small systems (≈150 DOF) are solved fastest with LAPACK. Vectorised element routines; about 0.3–2 s per bow. |
| Schema / API | **pydantic v2** | One schema for JSON files, Python objects and auto-generated JSON Schema (`bowsim schema`). Validation errors name the offending field. |
| Plots / reports | **Matplotlib** | Headless PNG reports from the CLI and in batch sweeps. |
| Interactive UI | **Streamlit** | A working workspace in about 250 lines that calls the same API, with shot playback (frame scrubber and animated GIF). |
| Batch | `concurrent.futures` process pool | Parameter sweeps scale across cores. BLAS is pinned to one thread per process, because multithreaded BLAS only slows down matrices this small. |
| Later (phase 4) | FastAPI + React/Plotly front end | Smoother in-browser playback and richer interaction. The JSON schema is already the API contract. |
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
│   ├── dynamics.py           # shot: implicit Newmark-beta, arrow separation, damping, adaptive dt
│   ├── metrics.py            # performance, comfort, stress and viability outputs
│   ├── sweep.py              # sweeps (grid/zip), draw-weight normalisation, constraints, ranking, CSV
│   ├── plotting.py           # geometry/stress map, force-draw, energy, stresses, shot plots + GIF
│   ├── api.py                # simulate(), variant(), dotted-path helpers
│   └── cli.py                # bowsim run | sweep | schema | materials | golden
├── app/streamlit_app.py      # interactive workspace
├── examples/                 # 4 bows + sweep specs
├── tests/                    # 59 tests: FE/tangent/string FD checks, beam theory, invariants, dynamics
└── docs/example-output/      # report PNGs for the examples
```

## 3. Quick start

```bash
cd bowsim
pip install -e ".[ui,test]"

bowsim run examples/glass_recurve.json -o out/       # summary + out/*.results.json + report PNG
bowsim run examples/horn_bow_siyah.json -o out/ --gif # ... + animated shot (out/*.shot.gif)
bowsim run examples/yew_longbow.json --static         # skip the shot (statics only, faster)
bowsim sweep examples/sweeps/setback_vs_backing.json -o sweep.csv -j 4
bowsim materials                                      # material library
bowsim golden --riser-length 560                      # golden-ratio riser layout
bowsim schema > bow.schema.json                       # JSON Schema of the model
streamlit run app/streamlit_app.py                    # interactive workspace
pytest                                                # test suite (about 1.5 min)
```

Python:

```python
import bowsim

res = bowsim.simulate("examples/horn_bow_siyah.json")
res.metrics["draw_weight_lbf"], res.metrics["static_quality_q"]
res.draw, res.force, res.stiffness          # force-draw curve and exact dF/dx (SI)
res.metrics["arrow_velocity_m_s"], res.metrics["efficiency"], res.metrics["virtual_mass_g"]
sh = res.shot                               # time series of the shot (SI)
sh.t, sh.arrow_vel, sh.string_force, sh.grip_force, sh.t_exit, sh.snapshots

# vary anything by dotted path
m2 = bowsim.variant(res.assembly.model, **{"limb.siyah.angle_deg": 35, "riser.setback_mm": 15})

# sweep + rank (each design normalised to 35 lbf by scaling limb width)
rows = bowsim.sweep("examples/glass_recurve.json",
                    {"riser.setback_mm": {"linspace": [0, 25, 6]},
                     "limb.layers.0.material": ["e_glass", "carbon_sm"]},
                    normalize_draw_weight_lbf=35)
best = bowsim.rank(rows, by=["-arrow_velocity_m_s"],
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
  "string": {"material": "fastflight", "strands": 16,
             "serving_mass_g": 2, "tip_mass_g": 1},          // extra masses (dynamics only)
  "draw": {"brace_height_mm": 210, "draw_length_mm": 711, "steps": 80},
  "arrow": {"mass_g": 26, "nock_clamp_N": 0},
  "dynamics": {"enabled": true, "limb_damping_ratio": 0.02, "time_span_factor": 1.5},
  "materials": {"my_osage": {"base": "osage", "E_GPa": 12.4}},     // custom / overridden materials
  "settings": {"safety_factor": 1.2}
}
```

## 4. Physics and numerics: statics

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

## 5. Physics and numerics: the shot

**Start.** The bow is released from the static full-draw state with zero velocity.
The string centre x_C becomes a free unknown; everything else uses the static
solver's reduced coordinates, so rigid siyahs stay exactly rigid.

**Masses.** Lumped node masses and rotary inertias of the limb. Rigid ears get
their exact rigid-body mass (`Jᵀ M J`) plus the centripetal terms of the slaved
nodes. The string mass m_s is lumped 1/3 at each tip and 1/3 at the centre;
optional `serving_mass_g` (centre) and `tip_mass_g` (per tip) add servings,
nocking point and silencers. The arrow is a point mass on the string centre.

**Damping.** Limbs: stiffness-proportional Rayleigh damping `D = αK`,
`α = 2ζ₀/ω₀`, where ω₀ is the first natural frequency of the unbraced limb
(`dynamics.limb_damping_ratio`, default ζ₀ = 0.02). String: Kelvin–Voigt
dash-pot `T = k(L − L₀) + η L̇` while taut, `η = 2ζ_s √(k m_s/2)` with ζ_s from
the string material (or `string.damping_ratio`).

**Integrator.** Implicit Newmark-β, average acceleration (β = ¼, γ = ½), which
is unconditionally stable and adds no numerical damping. Each step is solved by
Newton iterations on the exact tangent `M/(βΔt²) + γC/(βΔt) + K`. The step is
capped at `T₁/steps_per_period` (T₁ = first period of the drawn bow with arrow)
and adapted by the local error estimate `Δt²(β − 1/6)|aₙ₊₁ − aₙ|`. A step is
halved and repeated if Newton fails.

**Arrow separation.** The arrow leaves the string when
`a_arrow + F_clamp/m_a ≤ 0` (`arrow.nock_clamp_N`). The step that crosses this
is cut back to land on the crossing. Launch velocity c_l is the string-centre
speed at that instant. The simulation then runs on to `time_span_factor × t_exit`
(default 1.5) to catch the post-exit string-force peak, limb vibration and
hand shock.

**Derived quantities.**
* Efficiency `η = ½ m_a c_l² / A`, the arrow's share of the stored energy. The
  spec wrote `m_a c_l²/A`: that is Kooi's half-bow notation, where m_a is the
  arrow mass carried by one limb. Both give the same number.
* Klopsteg virtual mass K from `A = ½ (m_a + K) c_l²`.
* Grip force P(t): the force of the hand on the bow (minus twice the x-reaction
  at the limb root, damping included). At t = 0 it equals the draw weight.
  *Recoil* is its largest negative value, where the bow pulls back toward the
  archer.
* Dynamic stresses: the same fibre-stress check at every time step.

**Verification** (`tests/test_dynamics.py`):
* Energy balance (elastic + kinetic + dissipated = A) within 1e-4.
* Undamped runs conserve energy.
* Time-step convergence: launch velocity changes by less than 1e-4 when the step is refined 8×.
* Cantilever first frequency within 1% of `1.875² √(EI/ρAL⁴)`.
* The grip force at release equals the draw weight.
* Physical trends: a heavier arrow is slower and more efficient; a nock clamp delays exit.

**Example results** (arrow mass from each example file):

| Bow | Draw weight | Arrow | c_l | η | Virtual mass | Peak string force |
|---|---|---|---|---|---|---|
| Yew longbow | 43.4 lbf | 35 g | 49.5 m/s (162 ft/s) | 78 % | 9.6 g | 715 N |
| Glass/maple recurve | 32.8 lbf | 26 g | 52.4 m/s (172 ft/s) | 94 % | 1.5 g | 464 N |
| Horn bow with siyahs | 33.1 lbf | 30 g | 47.1 m/s (154 ft/s) | 66 % | 15.3 g | 755 N |
| Carbon golden recurve | 33.8 lbf | 25 g | 54.3 m/s (178 ft/s) | 96 % | 1.2 g | 387 N |

**What these numbers leave out.** The model is idealised, so predicted
efficiencies are upper bounds. Measured efficiencies of similar bows are
typically 5–15 points lower. Missing losses:
* Air drag on the limbs.
* Material hysteresis beyond the chosen ζ₀.
* Riser and hand compliance: the riser is held rigidly, so P(t) is the reaction
  of a perfectly firm grip, not the acceleration the hand feels.
* Nock fit and arrow flex.
* String mass and serving: the defaults use bare-strand mass only. Add
  `serving_mass_g` and `tip_mass_g` for a realistic virtual mass (real strings
  weigh 2–3× their strands).

Use the numbers to compare designs; calibrate them against a chronograph before
treating them as absolute.

### Outputs (every run)

| Group | Quantities |
|---|---|
| Performance | Draw weight, stored energy A (also checked by energy balance), SE/PDF, Klopsteg/Kooi static quality `q = A / (D·F(D))` |
| Comfort | Full force-draw and stiffness curve, hump energy and hump ratio (A against a linear F-D), late-draw stacking (lbf/in over the last 2"), string tension at brace, full draw and maximum |
| Structure | Fibre stresses for every layer and face along the limb, utilisation against the working limits (with safety factor), critical location per layer |
| Viability flags | Overstressed layers, lateral stability (width < thickness), braced-equilibrium stability (eigenvalue of the free-string tangent), snap/limit points while bracing or drawing, unstable draw states, unbraceable geometry |
| Shot (dynamics) | Arrow launch velocity (m/s, ft/s), arrow kinetic energy, efficiency η, Klopsteg virtual mass, exit time, peak string force (overall and after exit, and as a multiple of draw weight), grip force P(t) with peak and recoil, limb first frequency, dynamic stress utilisation, dynamic energy-balance error, time series and shape snapshots for playback |

### Material data

The presets in `materials.py` are **indicative** (natural materials vary by ±30%).
Calibrate them against your own stock and override them per model in
`"materials"`. One known modelling caveat: wood cores laminated between glass or
carbon run at the facing strain. The maple core in the glass example is
therefore flagged at about 165% of its *unconfined* compressive limit. Treat
that flag as conservative for confined cores, not as a predicted failure.

## Roadmap

1. **Phase 1 (done).** Geometry, laminates, materials, static FEM, force-draw, stresses, flags, API, sweeps, CLI, Streamlit.
2. **Phase 2: dynamics (done).** Newmark-β shot with arrow separation, Rayleigh and string damping, adaptive time step; c_l, η, virtual mass, dynamic string force, grip force/recoil, dynamic stresses; shot plots, GIF and UI playback; dynamic outputs in sweeps. Possible next refinements: riser mass and a compliant hand model for felt hand shock; a distributed (multi-node) string for string-wave effects.
3. **Phase 3: asymmetry and optimiser.**
   * A full-bow model for tillered/asymmetric limbs and nocking-point offset.
   * Gradient-free optimisation (scipy `differential_evolution` / Nelder–Mead) over sweep paths, with constraints.
   * Pareto ranking (speed against stress against hand shock).
4. **Phase 4: front end.** FastAPI service and a React/Plotly workspace with animated shot playback and side-by-side design comparison.

## Licence

Part of the ODINcommons/IoW-pilot repository and released under that
repository's **CC BY-SA 4.0** licence (see `../LICENSE`). Developed with AI
assistance (Claude Code).
