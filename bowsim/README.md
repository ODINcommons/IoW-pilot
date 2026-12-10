# bowsim — programmable bow physics & design simulator

A Python engine, CLI and interactive workspace that predicts a bow's static,
dynamic and structural behaviour from any combination of geometry and materials. It covers
straight, working-recurve and static-recurve (siyah) bows, multi-layer laminates,
and natural or modern materials. Everything is scriptable for parameter sweeps
and design ranking.

> **Status: all five phases done.** It contains the geometry engine, the laminate
> and material system, the nonlinear static FEM solver (bracing + force-draw),
> the dynamic Newmark-β shot simulation (arrow speed, efficiency, virtual mass,
> dynamic string force, hand shock, dynamic stresses, animated playback),
> stress and viability checks, the JSON/Python API, sweeps with ranking and
> Pareto fronts, a constrained design optimiser, a full-bow model for tillered
> or asymmetric bows and off-centre nocking points, the CLI, a JSON web API with a
> browser workspace (`bowsim serve`), a Streamlit workspace, a plain-English wiki and
> a build-plan generator with full-size templates (`bowsim plan`). See the [roadmap](#roadmap).

> **New to bows or to engineering?** Start with the **[bowsim wiki](src/bowsim/wiki/Home.md)**:
> how a bow works, bow types, materials, design trade-offs, the shot, optimisation,
> tiller, every result explained in plain English, the limits of the model, building
> and safety. The same pages are in the workspace's **Learn** tab, and every result
> there has a **?** that opens its explanation.

![The web workspace](docs/example-output/workspace_results.png)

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
| Web service | **FastAPI + uvicorn** | A JSON API over the same engine (simulate, validate, background optimisation and sweep jobs with progress), documented at `/docs`. |
| Web workspace | **Plain ES-module JavaScript, Plotly (vendored), canvas** | Animated shot playback, synced chart cursors and side-by-side comparison. No build step and no Node toolchain: `pip install` is all it needs, and it works offline. The API is the contract, so a React (or any other) front end can be built on it later. |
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
│   ├── fullbow.py            # full (asymmetric) bow: both limbs, nocking point, statics + shot
│   ├── metrics.py            # performance, comfort, stress and viability outputs
│   ├── sweep.py              # sweeps (grid/zip), draw-weight normalisation, constraints, ranking, Pareto, CSV
│   ├── optimize.py           # optimiser: differential evolution, Nelder-Mead, multi-objective Pareto search
│   ├── plotting.py           # geometry/stress map, force-draw, energy, stresses, shot plots + GIF
│   ├── webdata.py            # results -> JSON payloads (shapes, stresses, shot frames) for the browser
│   ├── server.py             # FastAPI service: JSON API, background jobs, serves the workspace
│   ├── web/                  # browser workspace: index.html, app.js, bowview.js, charts.js, style.css
│   ├── wiki/                 # the plain-English wiki (Markdown + figures), also served in the Learn tab
│   ├── explain.py            # plain-English explanation of every result (tooltips, results reference)
│   ├── wikigen.py            # generated wiki pages and figures (`bowsim wiki`)
│   ├── mdlite.py             # small, safe Markdown renderer for the Learn tab
│   ├── buildplan.py          # build plans: plan.html, 1:1 tiled templates.pdf, cut list, costs (`bowsim plan`)
│   ├── buildknowledge.py     # editable workshop knowledge: equipment, processes, indicative costs, sourcing
│   ├── api.py                # simulate(), variant(), dotted-path helpers
│   └── cli.py                # bowsim run | sweep | optimize | plan | serve | wiki | schema | materials | golden
├── app/streamlit_app.py      # Streamlit workspace (the original UI)
├── examples/                 # 5 bows + sweep and optimiser specs
├── tests/                    # 109 tests: FD checks, beam theory, invariants, dynamics, optimiser, full bow, web API, wiki, build plans
└── docs/example-output/      # report PNGs for the examples
```

## 3. Quick start

```bash
cd bowsim
pip install -e ".[web,ui,test]"

bowsim serve                                          # web workspace at http://127.0.0.1:8765/

bowsim run examples/glass_recurve.json -o out/       # summary + out/*.results.json + report PNG
bowsim run examples/horn_bow_siyah.json -o out/ --gif # ... + animated shot (out/*.shot.gif)
bowsim run examples/yew_longbow.json --static         # skip the shot (statics only, faster)
bowsim run examples/tillered_longbow.json -o out/     # full asymmetric bow: tiller, nock angle, hand torque
bowsim sweep examples/sweeps/setback_vs_backing.json -o sweep.csv -j 4
bowsim materials                                      # material library
bowsim golden --riser-length 560                      # golden-ratio riser layout
bowsim optimize examples/optimize/recurve_speed.json -j 4 --save best.json --plot opt.png
bowsim schema > bow.schema.json                       # JSON Schema of the model
bowsim wiki --figures                                 # regenerate the wiki's generated pages and figures
bowsim plan best.json --skill beginner --tools hand --budget 250   # build plan + full-size templates
streamlit run app/streamlit_app.py                    # Streamlit workspace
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
front = bowsim.pareto(rows, ["-arrow_velocity_m_s", "max_stress_utilisation"])

# optimise: fastest 35 lbf design whose layers stay within their limits
opt = bowsim.optimize("examples/glass_recurve.json",
                      variables={"riser.setback_mm": {"min": -10, "max": 25},
                                 "limb.profile.1.turn_deg": {"min": 30, "max": 100},
                                 "limb.layers.1.thickness.mm.0": {"min": 2, "max": 6},
                                 "limb.layers.0.material": {"values": ["e_glass", "carbon_sm"]}},
                      objectives="-arrow_velocity_m_s",
                      constraints={"max_stress_utilisation": {"max": 1.0}},
                      normalize_draw_weight_lbf=35, budget=200)
opt.best["metrics"], opt.best_model.save("best.json")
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

## 6. Optimisation and Pareto fronts

`bowsim.optimize` (or `bowsim optimize spec.json`) searches a design space.

* **Variables:** any dotted model path. Give a range (`{"min", "max"}`, optionally
  `"integer": true`) or a set of options (`{"values": [...]}`) for materials,
  string types and so on. Tapers are reached by index, for example
  `limb.layers.1.thickness.mm.0`.
* **Objectives:** any metric, with `-` to maximise. Give one for a single best
  design, or several for a Pareto front (speed against stress against hand shock).
* **Constraints:** the same `min` / `max` / `equals` format as sweeps.
  `normalize_draw_weight_lbf` rescales every candidate's width to the target
  draw weight, so designs are compared at equal draw weight.
* **Methods:**
  * `de`: scipy differential evolution, the default for one objective. It
    handles constraints with Lampinen's feasibility rules and evaluates each
    generation in parallel.
  * `nelder-mead`: a local simplex search from the base design.
  * `pareto`: multi-objective differential evolution (DEMO), with Deb's
    constrained domination, non-dominated sorting and crowding distance. This is
    the default for several objectives.
  * `sample`: Latin-hypercube sampling.
* **Speed:** the shot is only simulated when an objective or constraint needs it.
  A static design costs about 1–2 s; with the shot and width normalisation, about 5 s.
* **Outputs:** the best design as a ready-to-run model JSON (`--save`), every
  evaluated design as CSV (`-o`), and a convergence and Pareto plot (`--plot`).
  The algorithms are tested against analytic problems with known optima and
  fronts (`tests/test_optimize.py`).

Sweeps can mark Pareto fronts too: add `"pareto": [objectives]` to a sweep spec,
or call `bowsim.pareto(rows, objectives, constraints)`. Each row gets a
`pareto_rank`, where 1 means it is on the front.

**Example** (`examples/optimize/recurve_speed.json`). The glass/maple recurve,
normalised to 35 lbf, is fast (54.0 m/s) but its maple core runs at 165 % of
its working limit. The optimiser searches over seven variables:

* setback and limb angle;
* recurve turn;
* back and belly glass thickness;
* the core taper at both ends.

The constraints are layers within their static limits (and within 110 % in
the shot), lateral stability, a stable brace and a maximum width of 55 mm.
After 245 designs (about 6 min on 4 cores) the best feasible design reaches:

* **53.2 m/s at 35 lbf**;
* layers at 95 % (static) and 98 % (dynamic) of their limits;
* 94.5 % efficiency.

It has thicker glass, a thinner and more strongly tapered core, a slightly
deflexed limb (−8.4°), a gentler recurve (57°) and limbs 19 % wider (52 mm at
the root). Staying within its limits costs only 0.8 m/s.

![Optimiser convergence](docs/example-output/recurve_speed.optimize.png)

`examples/optimize/speed_vs_stress_vs_shock.json` is a three-objective example.
It searches for the Pareto front of arrow speed, stress utilisation and hand
recoil.

## 7. The full bow: tiller, off-centre grip and nocking point

Add an `asymmetry` block to a model and bowsim simulates the whole bow instead
of a symmetric half:

```jsonc
"asymmetry": {
  "grip_offset_mm": 25,          // pivot (arrow pass) above the riser centre
  "nock_height_mm": 10,          // nocking point above the pivot line at brace
  "lower_limb": {"width": {...}} // any limb field that differs from `limb`
}
```

**Model** (`fullbow.py`).

* **Two limbs.** Each limb is a full limb model with its own clamped root,
  mesh and string half. The lower limb is solved in a mirrored frame. The
  riser is rigid and the grip offset shortens one riser half and lengthens
  the other.
* **Coupling.** The two halves are coupled only at the nocking point N.
  N is written in polar coordinates about the grip pivot: the draw `r` and
  the arrow-line angle `φ`.
* **The hand is a pivot.** It transmits no moment, so the draw force acts
  along the pivot line and the bow rotates in the hand until it balances
  (φ is free while drawing).
* **Bracing.** N is held at (brace height, nock height). The string slides
  through the nock, so both halves carry the same tension, while it is
  shortened to a straight string. The nocking point is then tied on: the
  string split is fixed for the draw.
* **Statics.** The same arc-length continuation, snap handling and exact
  stiffness (by static condensation) as the symmetric model. The tangent is
  checked against finite differences in the tests.
* **Shot.** The shot integrates both limbs and both components of the
  nock's motion. The arrow carries its full mass along its line and a third
  of it across (a shaft pivoting near its pile). The hand force (both
  components) and the hand torque about the pivot are recorded.
* **Validation.** A symmetric bow run through the full model reproduces the
  half-bow results to round-off (same string length, draw curve and launch
  speed to 4 digits).

**Extra outputs:**

* tiller: the perpendicular distance from the braced string to each limb
  root, upper minus lower;
* nock-line angle at brace and full draw, and how far the bow turns in the
  hand;
* upper and lower string tension;
* the nock's transverse speed at arrow exit (a measure of how cleanly the
  arrow leaves);
* peak hand torque.

In both workspaces, "Full bow (asymmetric)" in the editor sets the nock height,
the grip offset and a lower-limb width factor for tillering.

![Tillered longbow](docs/example-output/tillered_longbow.report.png)

*`examples/tillered_longbow.json`: the yew longbow with the arrow pass 25 mm
above centre, the nocking point 10 mm high and an 8 % wider lower limb (1.0 mm
positive tiller). The bow turns 3.6° in the hand during the draw. The arrow
leaves at 50.1 m/s, with the nock moving 0.5 m/s across the arrow line and a
peak hand torque of 5.5 N·m. The shorter upper limb works harder (116 % of
its belly limit against 103 % for the lower limb). That is the usual reason
for a stiffer lower limb, and here the tiller is still not enough.*

## 8. Web workspace and JSON API

`bowsim serve` starts a local web service and opens the workspace in the browser
(`--port`, `--no-browser`, `-j` for the number of optimiser processes). It runs on
Windows, macOS and Linux with nothing but the Python packages.

**Workspace tabs:**

* **Editor (left).** Draw, riser, limb width and layers (material and thickness
  factor), siyah angle, string, arrow, shot and full-bow settings. Every change
  re-runs the simulation after a short pause; the previous result stays on screen,
  dimmed, until the new one arrives. Open and save model JSON from the top bar.
* **Results.** Key numbers, warnings, and the bow's shape: unbraced, braced,
  the draw, and full draw coloured by stress utilisation. Hover over a limb for the
  position and utilisation. Charts of draw force, stiffness, stored energy, string
  tension and the layer stresses along the limb, with a table of every layer
  against its limits.
* **Shot.** Animated playback of the shot (play, scrub, slow-motion speed), with
  the limbs coloured by their instantaneous stress. Time cursors run across the
  arrow-velocity, string-force, hand-force and energy charts, and clicking a
  chart jumps playback to that moment.
* **Compare.** Pin up to four designs: side-by-side playback on the same scale and
  clock, overlaid force-draw, arrow-velocity and string-force curves, and a
  metrics table with differences from the first design. Pins are kept in the
  browser between sessions.
* **Optimise.** The optimiser of section 6 from the browser: variables, objectives,
  constraints and draw-weight normalisation. It shows live progress, every design
  evaluated, the best so far and the Pareto front. Any listed design can be
  loaded into the editor or pinned for comparison, and a run can be stopped early
  (the designs already evaluated are kept).
* **Model JSON.** The full model with defaults, editable, with schema validation.
* **Build plan.** A build plan for the current design, tailored to your experience,
  tools, budget, currency and paper size: preview it in the page or download the
  pack (plan, full-size templates, cut list). See section 9.
* **Learn.** The [wiki](src/bowsim/wiki/Home.md), rendered in the app. Every result
  tile and comparison row has a **?** linking to its plain-English entry, and a
  hover tooltip with the one-line version.

**Colour.** Stress uses one blue ramp from 0 to 100 % of the working limit, and
the status red (with a ⚠ label) above it, instead of a rainbow scale. Pinned
designs keep their colour when others are removed. There is a dark theme.

![Comparing three bows](docs/example-output/workspace_compare.png)

**API** (interactive documentation at `http://127.0.0.1:8765/docs`):

| Endpoint | Does |
|---|---|
| `GET /api/info` | version, examples, material library, metric names |
| `GET /api/examples/{name}`, `GET /api/schema` | an example model; the model's JSON Schema |
| `POST /api/validate` `{"model"}` | the model with defaults, or field-by-field errors (422) |
| `POST /api/simulate` `{"model", "dynamics"?, "frames"?}` | metrics, curves, shapes with stresses, layer stresses, shot time series and playback frames (cached) |
| `POST /api/jobs` `{"kind": "optimize" \| "sweep", "spec"}` | start a background job; `spec` is an optimiser or sweep spec whose `base` is a model |
| `GET /api/jobs/{id}?since=n` | status, progress, the designs evaluated after `n`, the result |
| `POST /api/jobs/{id}/cancel` | stop early, keeping the finished designs |
| `GET /api/jobs/{id}/model/{eval}` | the model of any evaluated design, ready to simulate or save |
| `POST /api/plan` `{"model", "profile", "format": "json" \| "zip"}` | a build plan (data and HTML) or the whole pack as a ZIP |
| `GET /api/wiki`, `GET /api/wiki/{page}` | the wiki's pages in reading order; one page as HTML (figures under `/wiki/img/`) |

```python
import httpx, json
m = json.load(open("examples/yew_longbow.json"))
r = httpx.post("http://127.0.0.1:8765/api/simulate", json={"model": m}, timeout=60).json()
r["metrics"]["arrow_velocity_m_s"], len(r["shot"]["frames"])
```

From Python, `bowsim.sweep` and `bowsim.optimize` also take a callable
`progress`, called after each design; raising `bowsim.sweep.Cancelled` from it
stops the run and keeps the results so far.

## 9. Build plans

`bowsim plan design.json` (or the workspace's **Build plan** tab, or `POST /api/plan`)
turns a design into a build pack for a particular builder:

| Option | Values |
|---|---|
| `--skill` | `beginner`, `some`, `experienced` |
| `--tools` | `hand`, `basic_power`, `workshop` |
| `--budget`, `--currency` | a number; `GBP`, `USD`, `EUR` (indicative conversion) |
| `--paper` | `A4`, `Letter` |
| `--string` | `buy`, `make` |
| `--region` | `UK`, or `""` for general notes |

The pack (a folder, or one ZIP with `--zip`):

* **`plan.html`**: a self-contained, printable plan. Warnings first (a design over
  its stress limits gets a "do not build" notice; the confined-core caveat of
  section 10 gets a caution), then the specification, materials and cut list,
  equipment with the option for the builder's tools and the alternatives, the
  process step by step with alternatives and quality checks tied to the
  simulation (station thicknesses, brace height, tiller, the force at each
  tillering stage, predicted arrow speed), tillering and station tables,
  indicative costs against the budget, sourcing guidance, safety, and the
  licence and attribution.
* **`templates.pdf`**: full-size (1:1) templates tiled over the chosen paper with
  overlap, alignment crosses on a shared 50 mm grid and a 100 mm scale-check bar
  on every sheet: the side profile (the form line for laminated bows), the plan
  view with widths at every station, and the riser, plus the station and
  tillering tables.
* **`cutlist.csv`**, **`plan.json`** (every number in the plan) and **`design.json`**.

The bow's construction family is inferred from its layers: horn or sinew is a
composite bow, glass or carbon a fibreglass/carbon laminate, one wood (or yew
sapwood on heartwood) a self bow, several woods a laminated wood bow.

**What a plan is not.** The workshop knowledge in `buildknowledge.py` (equipment,
processes, costs, sourcing) is a first draft, as of 2026-12-10, written from general
bow-making knowledge. Costs are rough budgeting ranges, not quotes, and have not been
checked against suppliers. Sourcing names kinds of supplier, never businesses. All
of it is plain data, so corrections from practising bowyers can go straight in.

**Licence.** Plans embed project text and are released, like the rest of the
repository, under CC BY-SA 4.0: anyone may share, adapt or sell them with attribution
and under the same licence. Each plan carries the notice and the design's ID.

## 10. Material data

The presets in `materials.py` are **indicative** (natural materials vary by ±30%).
Calibrate them against your own stock and override them per model in
`"materials"`. One known modelling caveat: wood cores laminated between glass or
carbon run at the facing strain. The maple core in the glass example is
therefore flagged at about 165% of its *unconfined* compressive limit. Treat
that flag as conservative for confined cores, not as a predicted failure.

## Roadmap

1. **Phase 1 (done).** Geometry, laminates, materials, static FEM, force-draw, stresses, flags, API, sweeps, CLI, Streamlit.
2. **Phase 2: dynamics (done).** Newmark-β shot with arrow separation, Rayleigh and string damping, adaptive time step; c_l, η, virtual mass, dynamic string force, grip force/recoil, dynamic stresses; shot plots, GIF and UI playback; dynamic outputs in sweeps. Possible next refinements: riser mass and a compliant hand model for felt hand shock; a distributed (multi-node) string for string-wave effects.
3. **Phase 3: optimiser and asymmetry (done).**
   * Optimiser: differential evolution and Nelder–Mead with constraints, a multi-objective Pareto search, Pareto ranking in sweeps, CLI and UI.
   * Full-bow model: tillered or asymmetric limbs, off-centre grip and nocking point, in statics and the shot; tiller, nock-line rotation, transverse nock speed and hand torque.
4. **Phase 4: front end (done).** FastAPI service with background optimisation and sweep jobs, and a browser workspace (plain JavaScript and Plotly, no build step) with live editing, animated shot playback, side-by-side comparison of up to four designs and the optimiser.

5. **Learning and building (done).** A plain-English [wiki](src/bowsim/wiki/Home.md) in the repository and in the workspace's Learn tab, with a "?" on every result; build plans with full-size tiled templates, cut list, process, tillering targets and indicative costs (`bowsim plan`, the Build plan tab, `/api/plan`).

Possible next steps: a riser mass and compliant hand model for felt hand shock; a
multi-node string for string-wave effects; three-dimensional limb twist (lateral
stability beyond the width ≥ thickness check); calibration of the material presets
against chronograph and draw-board measurements.

## Licence

Part of the ODINcommons/IoW-pilot repository and released under that
repository's **CC BY-SA 4.0** licence (see `../LICENSE`). Developed with AI
assistance (Claude Code).
