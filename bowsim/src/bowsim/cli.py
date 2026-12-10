"""Command-line interface:  ``bowsim <command> ...``  (or ``python -m bowsim``).

    bowsim run examples/glass_recurve.json -o out/        # metrics + report PNG + JSON
    bowsim run examples/horn_bow_siyah.json -o out/ --gif # + animated shot playback
    bowsim sweep examples/sweeps/setback_vs_backing.json -o sweep.csv -j 4
    bowsim optimize examples/optimize/recurve_speed.json -j 4 --save best.json --plot opt.png
    bowsim schema > bow.schema.json
    bowsim materials
    bowsim golden --riser-length 560
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np


def _jsonable(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, float) and not np.isfinite(o):
        return None
    raise TypeError(type(o))


def _fmt(v):
    if isinstance(v, (bool, np.bool_)):
        return "yes" if v else "NO"
    if isinstance(v, (float, np.floating)):
        return f"{v:.4g}"
    return str(v)


def print_summary(res, stream=sys.stdout):
    m = res.metrics
    p = lambda *a: print(*a, file=stream)
    p(f"\n== {res.assembly.model.name} ==")
    rows = [
        ("Draw weight", f"{m['draw_weight_lbf']:.1f} lbf ({m['draw_weight_N']:.0f} N) @ {m['draw_length_mm']:.0f} mm"),
        ("Brace height", f"{m['brace_height_mm']:.0f} mm"),
        ("Stored energy", f"{m['stored_energy_J']:.2f} J ({m['stored_energy_ftlbf']:.1f} ft-lbf)"),
        ("SE / PDF", f"{m['se_per_pdf_in']:.2f} in ({m['se_per_pdf_mm']:.0f} mm)"),
        ("Static quality q", _fmt(m["static_quality_q"])),
        ("Hump ratio (A / linear)", _fmt(m["hump_ratio"])),
        ("Stacking (last 2 in)", f"{m['stacking_rate_lbf_per_in']:.2f} lbf/in"),
        ("String tension brace/full/max", f"{m['string_tension_brace_N']:.0f} / {m['string_tension_full_draw_N']:.0f} / {m['string_tension_max_static_N']:.0f} N"),
        ("String length (static)", f"{m['string_length_mm']:.0f} mm"),
        ("Limb mass (both)", f"{m['limb_mass_g']:.0f} g"),
        ("Arrow", f"{m['arrow_mass_g']:.0f} g ({m['grains_per_lbf']:.1f} gr/lbf)"),
        ("Max stress utilisation", f"{m['max_stress_utilisation']*100:.0f} %"),
        ("Braced stable", _fmt(m["braced_stable"])),
        ("Lateral stability", _fmt(m["lateral_stability_ok"])),
        ("Energy balance check", f"{m['energy_balance_error']:.1e}"),
    ]
    if m.get("tiller_mm") is not None:
        rows += [
            ("-- Full bow (asymmetric) --", ""),
            ("Tiller (upper - lower)", f"{m['tiller_mm']:.1f} mm"),
            ("Nock line angle brace/full", f"{m['nock_angle_brace_deg']:.2f} / {m['nock_angle_full_draw_deg']:.2f} deg "
                                           f"(bow turns {m['bow_rotation_during_draw_deg']:.2f} deg in the hand)"),
            ("String tension upper/lower", f"{m['string_tension_upper_full_draw_N']:.0f} / "
                                           f"{m['string_tension_lower_full_draw_N']:.0f} N at full draw"),
        ]
    if m.get("arrow_velocity_m_s") is not None:
        rows += [
            ("-- Shot (Newmark-beta) --", ""),
            ("Arrow velocity", f"{m['arrow_velocity_m_s']:.2f} m/s ({m['arrow_velocity_fps']:.1f} ft/s)"),
            ("Arrow kinetic energy", f"{m['arrow_energy_J']:.2f} J"),
            ("Efficiency (KE / A)", f"{m['efficiency']*100:.1f} %"),
            ("Virtual mass (Klopsteg)", f"{m['virtual_mass_g']:.1f} g"),
            ("Arrow exit time", f"{m['exit_time_ms']:.2f} ms"),
            ("Peak string force", f"{m['peak_string_force_N']:.0f} N (x{m['string_force_ratio']:.1f} draw weight), "
                                  f"{m['peak_string_force_post_exit_N']:.0f} N after exit"),
            ("Grip: peak |force| / recoil", f"{m['peak_grip_force_N']:.0f} / {m['peak_recoil_N']:.0f} N"),
            ("Limb 1st frequency", f"{m['limb_frequency_hz']:.1f} Hz"),
            ("Max dynamic stress utilisation", f"{m['max_stress_utilisation_dynamic']*100:.0f} %"),
            ("Dynamic energy balance", f"{m['dynamic_energy_error']:.1e}"),
        ]
        if m.get("nock_transverse_velocity_m_s") is not None:
            rows += [("Nock transverse speed at exit", f"{m['nock_transverse_velocity_m_s']:.2f} m/s"),
                     ("Peak hand torque", f"{m['peak_hand_torque_Nm']:.1f} N m")]
    w = max(len(a) for a, _ in rows)
    for a, b in rows:
        p(f"  {a:<{w}}  {b}")
    p("  Layers:")
    for L in m["layers"]:
        lim = f"{L['limb'][:2]} " if "limb" in L else ""
        p(f"    {lim}[{L['layer']}] {L['material']:<34} tension {L['max_tension_MPa']:7.1f}/{L['limit_tension_MPa']:.0f} MPa"
          f"  compression {L['max_compression_MPa']:7.1f}/{L['limit_compression_MPa']:.0f} MPa"
          f"  -> {L['utilisation']*100:5.0f} % {'ok' if L['ok'] else 'OVERSTRESSED'}")
    if res.warnings:
        p("  Warnings:")
        for wtxt in res.warnings:
            p(f"    ! {wtxt}")
    if m.get("arrow_velocity_m_s") is None:
        p("  (Shot simulation not run.)")


def cmd_run(a):
    from .api import simulate
    from .plotting import report_figure
    res = simulate(a.model, draw_steps=a.steps, dynamics=False if a.static else None)
    print_summary(res)
    if a.output:
        out = Path(a.output)
        out.mkdir(parents=True, exist_ok=True)
        stem = Path(a.model).stem
        (out / f"{stem}.results.json").write_text(json.dumps(res.to_dict(), indent=2, default=_jsonable))
        if not a.no_plot:
            report_figure(res, out / f"{stem}.report.png")
        print(f"\n  wrote {out}/{stem}.results.json" + ("" if a.no_plot else f" and {stem}.report.png"))
        if a.gif and res.shot is not None and np.isfinite(res.shot.launch_velocity):
            from .plotting import shot_animation
            shot_animation(res, out / f"{stem}.shot.gif")
            print(f"  wrote {out}/{stem}.shot.gif")


def cmd_sweep(a):
    from .sweep import run_spec, rows_to_csv
    rows, ranked = run_spec(a.spec, processes=a.jobs, progress=not a.quiet)
    spec = json.loads(Path(a.spec).read_text())
    keys = spec.get("rank_by", "-stored_energy_J")
    keys = [keys] if isinstance(keys, str) else keys
    n_fail = sum(r["status"] != "ok" for r in rows)
    print(f"\n{len(rows)} designs, {len(ranked)} feasible, {n_fail} failed. Ranked by {keys}:")
    for r in ranked[: a.top]:
        ms = ", ".join(f"{k.lstrip('-')}={_fmt(r['metrics'].get(k.lstrip('-')))}" for k in keys)
        extra = f"  [width x{r['width_scale']:.3f}]" if "width_scale" in r else ""
        print(f"  #{r['rank']:<3} {r['params']}  ->  {ms}{extra}")
    if a.output:
        order = ranked + [r for r in rows if r not in ranked]
        rows_to_csv(order, a.output)
        print(f"wrote {a.output}")


def cmd_optimize(a):
    from .optimize import run_optimize_spec
    from .sweep import rows_to_csv
    res = run_optimize_spec(a.spec, processes=a.jobs, progress=not a.quiet,
                            budget=a.budget, method=a.method, seed=a.seed)
    print(f"\n{res.method}: {res.n_evals} designs evaluated ({res.message}).")
    objs = res.objectives
    fmt_m = lambda r: ", ".join(f"{k.lstrip('-')}={_fmt(r['metrics'].get(k.lstrip('-')))}" for k in objs)
    if res.best is None:
        print("No feasible design found - relax the constraints or widen the variable ranges.")
    else:
        b = res.best
        ws = f"  [width x{b['width_scale']:.3f}]" if b.get("width_scale") else ""
        print(f"Best ({objs[0]}): {b['params']}{ws}\n   -> {fmt_m(b)}")
    if len(objs) > 1:
        print(f"Pareto front ({len(res.front)} designs):")
        for r in res.front[: a.top]:
            print(f"  {r['params']}  ->  {fmt_m(r)}")
    if a.output:
        rows_to_csv(res.history, a.output)
        print(f"wrote {a.output} (all evaluated designs)")
    if a.save and res.best_model is not None:
        res.best_model.save(a.save)
        print(f"wrote {a.save} (best design, ready for `bowsim run`)")
    if a.plot:
        from .plotting import plot_optimization
        plot_optimization(res, a.plot)
        print(f"wrote {a.plot}")


def cmd_schema(a):
    from .model import BowModel
    print(json.dumps(BowModel.model_json_schema(), indent=2))


def cmd_materials(a):
    from .materials import library_as_dict
    lib = library_as_dict()
    if a.json:
        print(json.dumps(lib, indent=2))
        return
    print(f"{'key':<18} {'name':<38} {'E GPa':>7} {'rho':>6} {'sig_t':>6} {'sig_c':>6}")
    for k, m in lib["materials"].items():
        print(f"{k:<18} {m['name']:<38} {m['E_GPa']:7.1f} {m['rho']:6.0f} {m['sigma_t_MPa']:6.0f} {m['sigma_c_MPa']:6.0f}")
    print(f"\n{'string':<12} {'name':<30} {'EA/strand N':>12} {'kg/m/strand':>12} {'zeta':>6}")
    for k, s in lib["strings"].items():
        print(f"{k:<12} {s['name']:<30} {s['strand_EA']:12.0f} {s['strand_density']:12.2e} {s['damping_ratio']:6.2f}")


def cmd_golden(a):
    from .geometry import golden_riser_layout
    g = golden_riser_layout(a.riser_length * 1e-3, a.grip_width * 1e-3)
    print(f"phi = {g['phi']:.5f}")
    print(f"riser length          {g['riser_length']*1e3:7.1f} mm")
    print(f"shelf split L1=L/phi  {g['shelf_split_L1']*1e3:7.1f} mm (from the lower end)")
    print(f"shelf above grip      {g['shelf_height_above_grip']*1e3:7.1f} mm")
    print(f"grip oval w x d       {g['grip_width']*1e3:.1f} x {g['grip_depth']*1e3:.1f} mm (d/w = phi)")
    print(f"fadeout length L/phi^4{g['fadeout_length']*1e3:7.1f} mm")
    for i, e in enumerate(g["ellipses"]):
        print(f"ellipse {i}: {2*e['semi_major']*1e3:6.1f} x {2*e['semi_minor']*1e3:6.1f} mm")


def cmd_serve(a):
    try:
        from .server import serve
    except ImportError as e:
        sys.exit(f"The web workspace needs FastAPI and uvicorn: pip install -e \".[web]\"  ({e})")
    serve(a.host, a.port, open_browser=not a.no_browser, examples_dir=a.examples,
          processes=a.jobs)


def cmd_plan(a):
    from pathlib import Path
    from .buildplan import BuilderProfile, make_plan
    prof = BuilderProfile(skill=a.skill, tools=a.tools, budget=a.budget, currency=a.currency,
                          paper=a.paper, string=a.string, region=a.region)
    plan = make_plan(a.model, prof)
    out = Path(a.output or (Path(a.model).stem + "-plan"))
    if a.zip:
        out = out.with_suffix(".zip")
        out.write_bytes(plan.zip())
        print(f"wrote {out}")
    else:
        for p in plan.write(out):
            print(f"wrote {p}")
    c = plan.data["costs"]
    print(f"{plan.data['design']['archetype_name']}: indicative cost {c['symbol']}{c['low']:,}–"
          f"{c['symbol']}{c['high']:,} (estimates as of {c['as_of']}, not quotes)")
    for w in plan.data["warnings"]:
        if w["level"] != "note":
            print(f"{w['level'].upper()}: {w['text']}")


def cmd_wiki(a):
    from pathlib import Path
    from . import wikigen
    for p in wikigen.write_pages():
        print(f"wrote {p}")
    if a.figures:
        ex = Path(a.examples) if a.examples else Path(__file__).resolve().parents[2] / "examples"
        if not ex.is_dir():
            sys.exit(f"no examples folder at {ex}: pass --examples")
        wikigen.make_figures(ex)
    print(f"the wiki is in {wikigen.WIKI} (start at Home.md), and in the workspace's Learn tab")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bowsim", description="Bow physics & design simulator")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="simulate one bow (brace, force-draw, shot)")
    r.add_argument("model")
    r.add_argument("-o", "--output", help="directory for results JSON + report PNG")
    r.add_argument("--steps", type=int, default=None, help="override draw steps")
    r.add_argument("--no-plot", action="store_true")
    r.add_argument("--static", action="store_true", help="skip the shot simulation")
    r.add_argument("--gif", action="store_true", help="also write an animated GIF of the shot")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("sweep", help="run a parameter sweep spec and rank the designs")
    s.add_argument("spec")
    s.add_argument("-o", "--output", help="CSV file")
    s.add_argument("-j", "--jobs", type=int, default=None)
    s.add_argument("--top", type=int, default=10)
    s.add_argument("-q", "--quiet", action="store_true")
    s.set_defaults(fn=cmd_sweep)
    o = sub.add_parser("optimize", help="optimise a design (DE / Nelder-Mead / Pareto)")
    o.add_argument("spec")
    o.add_argument("-o", "--output", help="CSV of every evaluated design")
    o.add_argument("--save", help="write the best design as a bow JSON")
    o.add_argument("--plot", help="convergence / Pareto plot PNG")
    o.add_argument("-j", "--jobs", type=int, default=None)
    o.add_argument("--budget", type=int, default=None, help="override the number of designs")
    o.add_argument("--method", default=None, choices=["de", "nelder-mead", "pareto", "sample"])
    o.add_argument("--seed", type=int, default=None)
    o.add_argument("--top", type=int, default=15)
    o.add_argument("-q", "--quiet", action="store_true")
    o.set_defaults(fn=cmd_optimize)
    w = sub.add_parser("serve", help="start the web workspace and JSON API")
    w.add_argument("--host", default="127.0.0.1")
    w.add_argument("--port", type=int, default=8765)
    w.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    w.add_argument("--examples", default=None, help="folder of example bow JSON files")
    w.add_argument("-j", "--jobs", type=int, default=None,
                   help="processes for optimisation/sweep jobs (default: all cores)")
    w.set_defaults(fn=cmd_serve)
    pl = sub.add_parser("plan", help="build plan: plan.html, full-size templates.pdf, cut list")
    pl.add_argument("model")
    pl.add_argument("-o", "--output", help="output folder (default: <model>-plan)")
    pl.add_argument("--skill", default="beginner", choices=["beginner", "some", "experienced"])
    pl.add_argument("--tools", default="basic_power", choices=["hand", "basic_power", "workshop"])
    pl.add_argument("--budget", type=float, default=None, help="in --currency")
    pl.add_argument("--currency", default="GBP", choices=["GBP", "USD", "EUR"])
    pl.add_argument("--paper", default="A4", choices=["A4", "Letter"])
    pl.add_argument("--string", default="buy", choices=["buy", "make"])
    pl.add_argument("--region", default="UK", help='"UK" or "" for general notes')
    pl.add_argument("--zip", action="store_true", help="write one ZIP instead of a folder")
    pl.set_defaults(fn=cmd_plan)
    wk = sub.add_parser("wiki", help="regenerate the wiki's generated pages (and figures)")
    wk.add_argument("--figures", action="store_true",
                    help="also redraw the figures from simulations (about 30 s)")
    wk.add_argument("--examples", default=None, help="folder of the example bow JSON files")
    wk.set_defaults(fn=cmd_wiki)
    sc = sub.add_parser("schema", help="print the bow model JSON Schema")
    sc.set_defaults(fn=cmd_schema)
    m = sub.add_parser("materials", help="list the material library")
    m.add_argument("--json", action="store_true")
    m.set_defaults(fn=cmd_materials)
    g = sub.add_parser("golden", help="golden-ratio riser layout")
    g.add_argument("--riser-length", type=float, default=560.0, help="mm")
    g.add_argument("--grip-width", type=float, default=30.0, help="mm")
    g.set_defaults(fn=cmd_golden)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
