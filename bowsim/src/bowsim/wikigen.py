"""Generated parts of the wiki: reference pages and figures.

``bowsim wiki`` rewrites the generated pages (results reference, material
library) from the code; ``bowsim wiki --figures`` also redraws the figures
from real simulations of the example bows.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from .explain import results_reference_md
from .materials import MATERIALS, STRING_MATERIALS

WIKI = Path(__file__).resolve().parent / "wiki"
FOOTER = ("*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. "
          "Carry the attribution.*")

# reference data-viz palette (light): categorical slots and chrome
S1, S2, S3, S4 = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID, AXIS, CRIT = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#dc3c3d"
RISER = "#d8ccb4"


def energy_density(m) -> float:
    """J/kg a material can store in bending before its weaker side reaches its
    limit: sigma^2 / (2 E rho), with sigma = min(tension, compression)."""
    s = min(m.sigma_t, m.sigma_c)
    return s * s / (2 * m.E * m.rho)


def material_library_md() -> str:
    rows = sorted(MATERIALS.items(), key=lambda kv: (kv[1].category, -energy_density(kv[1])))
    out = ["# Material library", "",
           "The materials bowsim knows, with the numbers it uses. Natural materials vary a "
           "lot from piece to piece (±30 % is normal), so treat these as typical values and "
           "override them with your own measurements in a model's `materials` block.", "",
           "> This page is generated from `src/bowsim/materials.py` by `bowsim wiki`. "
           "Edit that file, not this page.", "",
           "---", "",
           "## How to read the table", "",
           "* **Stiffness (E)** – how hard the material is to bend or stretch. Stiffer is not "
           "automatically better: a stiff material just needs to be thinner.",
           "* **Tension and compression limits** – the stress at which it starts to fail or "
           "take a permanent bend. The back of a limb is stretched (tension), the belly is "
           "squashed (compression); see [materials](materials.md).",
           "* **Density** – mass per volume. Light limbs make fast bows.",
           "* **Energy per kg** – how much energy a kilogram of the material can store in "
           "bending before its weaker side reaches its limit (σ² / 2Eρ, using the lower of the "
           "two limits). It is a rough figure of merit for limb materials: it explains why "
           "glass and carbon make such light, efficient limbs, and why yew was prized.", "",
           "---", "",
           "## Limb materials", "",
           "| Material | Key | Kind | Stiffness E (GPa) | Tension limit (MPa) | Compression limit (MPa) | Density (kg/m³) | Energy per kg (J/kg) | Notes |",
           "|---|---|---|---:|---:|---:|---:|---:|---|"]
    for k, m in rows:
        out.append(f"| {m.name} | `{k}` | {m.category} | {m.E / 1e9:.1f} | {m.sigma_t / 1e6:.0f} | "
                   f"{m.sigma_c / 1e6:.0f} | {m.rho:.0f} | {energy_density(m):.0f} | {m.notes} |")
    out += ["", "---", "", "## String materials", "",
            "| Material | Key | Notes |", "|---|---|---|"]
    for k, s in STRING_MATERIALS.items():
        out.append(f"| {s.name} | `{k}` | {s.notes} |")
    out += ["", "---", "", FOOTER, ""]
    return "\n".join(out)


GENERATED = {"results-reference.md": results_reference_md, "material-library.md": material_library_md}


def write_pages(wiki: Path = WIKI) -> list:
    written = []
    for name, fn in GENERATED.items():
        p = wiki / name
        p.write_text(fn(), encoding="utf-8")
        written.append(p)
    return written


# ---------------------------------------------------------------- reading the wiki in the app
# reading order of the Learn tab (any other page in the folder is listed after these)
ORDER = ["Home", "how-a-bow-works", "bow-types", "materials", "material-library",
         "design-trade-offs", "the-shot", "optimisation", "full-bow-and-tiller",
         "results-reference", "how-the-simulation-works", "using-the-workspace",
         "building-a-bow", "safety", "glossary"]


def pages(wiki: Path = WIKI) -> list:
    """``[{"slug", "title"}]`` in reading order."""
    from .mdlite import title_of
    found = {p.stem: p for p in wiki.glob("*.md")}
    slugs = [s for s in ORDER if s in found] + sorted(set(found) - set(ORDER))
    return [{"slug": s, "title": title_of(found[s].read_text(encoding="utf-8")) or s} for s in slugs]


def _app_link(url: str, slug: str) -> str:
    """Rewrite a wiki link for the in-app router: ``page.md#x`` -> ``#learn/page/x``."""
    if url.startswith(("http:", "https:", "mailto:")):
        return url
    if url.startswith("#"):
        return f"#learn/{slug}/{url[1:]}"
    path, _, anchor = url.partition("#")
    if path.endswith(".md") and "/" not in path:
        return f"#learn/{path[:-3]}" + (f"/{anchor}" if anchor else "")
    # anything else in the repository: point at it on GitHub
    return f"https://github.com/ODINcommons/IoW-pilot/blob/main/bowsim/src/bowsim/wiki/{url}"


def render_page(slug: str, wiki: Path = WIKI, img_url: str = "/wiki/img/") -> dict:
    """One wiki page as ``{"slug", "title", "html"}`` for the workspace."""
    from .mdlite import render, title_of
    if not re.fullmatch(r"[\w-]+", slug) or not (wiki / f"{slug}.md").is_file():
        raise KeyError(slug)
    md = (wiki / f"{slug}.md").read_text(encoding="utf-8")
    html = render(md, link=lambda u: _app_link(u, slug),
                  image=lambda u: img_url + u[4:] if u.startswith("img/") else u)
    return {"slug": slug, "title": title_of(md) or slug, "html": html}


# ---------------------------------------------------------------- figures
def _setup():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "svg.fonttype": "none", "font.family": "sans-serif", "font.size": 10,
        "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2,
        "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
        "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    })
    return plt


def _shape(res, state, which="back"):
    from .plotting import _limbs, _limb_lines
    out = []
    for a_, getu, sg in _limbs(res):
        back, belly = _limb_lines(a_, getu(state), sg)
        out.append(back if which == "back" else 0.5 * (back + belly))
    return out


def _string(state):
    from .plotting import _string_full
    return _string_full(state)


def _riser(ax, res):
    rx, ry = res.assembly.riser.outline()
    ax.fill(np.concatenate([rx, rx[::-1]]), np.concatenate([ry, -ry[::-1]]), color=RISER, lw=0, zorder=1)


def _dim(ax, p0, p1, text, off=(0, 0), color=INK2, ha="center", va="bottom"):
    ax.annotate("", xy=p1, xytext=p0, arrowprops=dict(arrowstyle="<|-|>", color=color, lw=1,
                                                       shrinkA=0, shrinkB=0, mutation_scale=8))
    mx, my = (p0[0] + p1[0]) / 2 + off[0], (p0[1] + p1[1]) / 2 + off[1]
    ax.text(mx, my, text, color=INK, ha=ha, va=va, fontsize=9.5)


def _label(ax, xy, xytext, text, ha="left"):
    ax.annotate(text, xy=xy, xytext=xytext, fontsize=9.5, color=INK, ha=ha, va="center",
                arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8, shrinkA=2, shrinkB=2))


def fig_anatomy(res, path):
    plt = _setup()
    fig, ax = plt.subplots(figsize=(7.2, 7.6))
    ax.grid(False); ax.set_axis_off()
    _riser(ax, res)
    for X in _shape(res, res.unbraced):
        ax.plot(X[:, 0], X[:, 1], color=AXIS, lw=1.2)
    for X in _shape(res, res.braced):
        ax.plot(X[:, 0], X[:, 1], color=S1, lw=2.2)
    sb = _string(res.braced)
    ax.plot(sb[:, 0], sb[:, 1], color=S1, lw=1)
    full = res.states[-1]
    for X in _shape(res, full):
        ax.plot(X[:, 0], X[:, 1], color=INK2, lw=1, ls=(0, (4, 3)))
    sf = _string(full)
    ax.plot(sf[:, 0], sf[:, 1], color=INK2, lw=0.8, ls=(0, (4, 3)))
    B, D = res.assembly.brace_height, res.assembly.draw_length
    up = _shape(res, res.braced)[0]
    tip = up[-1]
    ax.plot([0], [0], marker="+", color=INK, ms=12, mew=1.5)
    # arrow at full draw
    ax.annotate("", xy=(-0.33, 0), xytext=(D, 0),
                arrowprops=dict(arrowstyle="-|>", color=S2, lw=2, mutation_scale=14))
    _dim(ax, (0, -0.06), (B, -0.06), "brace height", off=(0, -0.012), va="top")
    _dim(ax, (0, -0.86), (D, -0.86), "draw length (pivot to string at full draw)", off=(0, -0.012), va="top")
    rL = res.assembly.riser.half_length
    _label(ax, (-0.02, 0.02), (-0.33, 0.16), "grip and pivot point")
    _label(ax, (-0.01, rL * 0.6), (-0.33, 0.32), "riser (handle)")
    i = len(up) // 3
    _label(ax, (up[i, 0], up[i, 1]), (-0.33, 0.52), "limb: back faces the target,\nbelly faces the archer")
    _label(ax, (tip[0], tip[1]), (-0.33, 0.80), "limb tip and string nock")
    _label(ax, ((sb[-1, 0] + B) / 2 + 0.01, 0.55), (0.34, 0.60), "string (braced)")
    _label(ax, (D * 0.98, 0.04), (0.56, 0.24), "nocking point:\nthe arrow clips on here")
    _label(ax, (-0.25, 0.005), (-0.33, -0.22), "arrow (pointing at the target)")
    from matplotlib.lines import Line2D
    ax.legend([Line2D([], [], color=AXIS, lw=1.2), Line2D([], [], color=S1, lw=2.2),
               Line2D([], [], color=INK2, lw=1, ls=(0, (4, 3)))],
              ["unbraced (unstrung)", "braced (strung)", "full draw"], loc="upper right",
              fontsize=9, labelcolor=INK2)
    ax.set_aspect("equal")
    ax.set_xlim(-0.36, D + 0.06); ax.set_ylim(-0.95, 0.95)
    ax.set_title("Parts of a bow (glass/maple recurve, side view)", fontsize=11, color=INK, loc="left")
    fig.savefig(path, bbox_inches="tight"); plt.close(fig)


def fig_force_draw(res_list, names, path):
    plt = _setup()
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    for i, (res, nm) in enumerate(zip(res_list, names)):
        x = res.draw * 1e3
        F = res.force / 4.4482216
        c = [S1, S2][i]
        ax.plot(x, F, color=c, lw=2, label=nm)
        if i == 0:
            ax.fill_between(x, 0, F, color=c, alpha=0.12, lw=0)
            ax.text(x[len(x) * 2 // 3], F[len(x) * 2 // 3] * 0.35,
                    "shaded area =\nstored energy", color=INK, ha="center", fontsize=9.5)
            ax.annotate(f"draw weight:\n{F[-1]:.0f} lbf at full draw", xy=(x[-1], F[-1]),
                        xytext=(x[-1] + 12, F[-1] - 12), fontsize=9.5, color=INK, va="center",
                        arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
            ax.annotate("brace height:\nthe curve starts here", xy=(x[0], 0), xytext=(x[0] - 70, 24),
                        fontsize=9.5, color=INK, arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
        ax.text(x[-1] + 6, F[-1], nm, color=INK, va="center", fontsize=9.5)
    ax.set_xlabel("draw: distance from the grip to the string [mm]")
    ax.set_ylabel("pull on the string [lbf]")
    ax.set_xlim(left=90, right=max(r.draw[-1] for r in res_list) * 1e3 + 160)
    ax.set_ylim(bottom=0)
    ax.set_title("The force-draw curve: how hard you pull at each point of the draw",
                 fontsize=11, color=INK, loc="left")
    fig.savefig(path, bbox_inches="tight"); plt.close(fig)


def fig_back_belly(path):
    plt = _setup()
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    ax.grid(False); ax.set_axis_off()
    th = np.linspace(-0.55, 0.55, 80)
    R = 3.0
    for r0, r1, col, lab in [(R + 0.18, R + 0.12, S1, "back (fibreglass): stretched → tension"),
                             (R + 0.12, R - 0.12, "#d9b38c", "core (wood): bends with it"),
                             (R - 0.12, R - 0.18, S1, "belly (fibreglass): squashed → compression")]:
        xo, yo = r0 * np.sin(th), r0 * np.cos(th) - R
        xi, yi = r1 * np.sin(th[::-1]), r1 * np.cos(th[::-1]) - R
        ax.fill(np.concatenate([xo, xi]), np.concatenate([yo, yi]), color=col, lw=0, alpha=0.9)
    ax.plot((R) * np.sin(th), (R) * np.cos(th) - R, color=INK2, lw=0.8, ls=(0, (3, 3)))
    ax.text(0, 0.30, "back: stretched (tension)", ha="center", color=INK, fontsize=10)
    ax.text(0, -0.62, "belly: squashed (compression)", ha="center", color=INK, fontsize=10)
    ax.text(0, -0.82, "blue: fibreglass   tan: maple core", ha="center", color=INK2, fontsize=9)
    ax.text(1.75, -0.30, "middle: neither\n(neutral axis)", ha="left", color=INK2, fontsize=9)
    for s in (-1, 1):
        ax.annotate("", xy=(s * 1.75, 0.05), xytext=(s * 1.35, 0.13),
                    arrowprops=dict(arrowstyle="-|>", color=CRIT, lw=1.4))
        ax.annotate("", xy=(s * 1.30, -0.37), xytext=(s * 1.70, -0.47),
                    arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.4))
    ax.set_xlim(-2.2, 2.6); ax.set_ylim(-0.9, 0.48); ax.set_aspect("equal")
    ax.set_title("Why the back and the belly need different materials (a bent laminated limb)",
                 fontsize=11, color=INK, loc="left")
    fig.savefig(path, bbox_inches="tight"); plt.close(fig)


def fig_bow_types(results, names, path):
    plt = _setup()
    fig, axs = plt.subplots(1, len(results), figsize=(2.0 * len(results), 4.6), sharey=True,
                            layout="constrained")
    for ax, res, nm in zip(axs, results, names):
        ax.grid(False); ax.set_axis_off()
        _riser(ax, res) if not res.full_bow else None
        for X in _shape(res, res.unbraced):
            ax.plot(X[:, 0], X[:, 1], color=AXIS, lw=1)
        for X in _shape(res, res.braced):
            ax.plot(X[:, 0], X[:, 1], color=S1, lw=2)
        s = _string(res.braced)
        ax.plot(s[:, 0], s[:, 1], color=S1, lw=0.8)
        for X in _shape(res, res.states[-1]):
            ax.plot(X[:, 0], X[:, 1], color=INK2, lw=1, ls=(0, (4, 3)))
        s = _string(res.states[-1])
        ax.plot(s[:, 0], s[:, 1], color=INK2, lw=0.6, ls=(0, (4, 3)))
        ax.set_aspect("equal"); ax.set_xlim(-0.35, 0.78); ax.set_ylim(-0.98, 0.98)
        ax.set_title(nm, fontsize=9.5, color=INK)
    fig.suptitle("Bow types simulated in bowsim: unbraced (grey), braced (blue), full draw (dashed)",
                 fontsize=11, color=INK, x=0.01, ha="left")
    fig.savefig(path, bbox_inches="tight"); plt.close(fig)


def fig_shot(res, path, n=6):
    from .plotting import _limb_lines
    plt = _setup()
    sh = res.shot
    times = np.linspace(0, sh.t_exit * 1.25, n)
    fig, axs = plt.subplots(1, n, figsize=(1.5 * n, 3.9), sharey=True, layout="constrained")
    for ax, t in zip(axs, times):
        k = int(np.argmin([abs(s["t"] - t) for s in sh.snapshots]))
        snap = sh.snapshots[k]
        ax.grid(False); ax.set_axis_off()
        _riser(ax, res)
        for sg in (1.0, -1.0):
            X, _ = _limb_lines(res.assembly, snap["u"], sg)
            ax.plot(X[:, 0], X[:, 1], color=S1, lw=2)
        p = snap["string"]
        s = np.vstack([p[::-1] * [1, -1], p[1:]])
        ax.plot(s[:, 0], s[:, 1], color=INK, lw=0.8)
        travel = float(np.interp(snap["t"], sh.t, sh.arrow_pos))
        nock = sh.xc[0] - travel
        ax.plot([nock, nock - res.assembly.draw_length - 0.05], [0, 0], color=S2, lw=2)
        ax.set_aspect("equal"); ax.set_xlim(-0.3, 0.75); ax.set_ylim(-0.85, 0.85)
        v = abs(float(np.interp(snap["t"], sh.t, sh.arrow_vel)))
        ax.set_title(f"{snap['t'] * 1e3:.1f} ms\n{v:.0f} m/s" + ("" if snap["attached"] else "\narrow away"),
                     fontsize=9, color=INK)
    fig.suptitle(f"The shot, frame by frame ({res.assembly.model.name}; the arrow leaves at "
                 f"{sh.t_exit * 1e3:.1f} ms)", fontsize=11, color=INK, x=0.01, ha="left")
    fig.savefig(path, bbox_inches="tight"); plt.close(fig)


def fig_pareto(rows, path):
    from .sweep import pareto
    plt = _setup()
    ok = [r for r in rows if r["status"] == "ok"]
    front = pareto(ok, ["-stored_energy_J", "max_stress_utilisation"])
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    x = [r["metrics"]["max_stress_utilisation"] * 100 for r in ok]
    y = [r["metrics"]["stored_energy_J"] for r in ok]
    ax.scatter(x, y, s=28, facecolors="none", edgecolors=AXIS, linewidths=1.3, label="a design")
    fx = [r["metrics"]["max_stress_utilisation"] * 100 for r in front]
    fy = [r["metrics"]["stored_energy_J"] for r in front]
    o = np.argsort(fx)
    ax.plot(np.array(fx)[o], np.array(fy)[o], color=S1, lw=2, marker="o", ms=6,
            label="Pareto front: no other design is better on both")
    ax.axvline(100, color=CRIT, lw=1)
    ax.text(101, min(y), "100 % of the safe limit", color=INK, fontsize=9, va="bottom")
    ax.set_xlabel("highest stress, % of the safe limit (lower is safer)")
    ax.set_ylabel("stored energy [J] (higher is more powerful)")
    ax.set_title(f"{len(ok)} variations of the glass recurve, all at 35 lbf", fontsize=11,
                 color=INK, loc="left")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.16), fontsize=9, ncol=2)
    fig.savefig(path, bbox_inches="tight"); plt.close(fig)


def fig_tiller(res, path):
    plt = _setup()
    fig, ax = plt.subplots(figsize=(6.4, 5.6))
    ax.grid(False); ax.set_axis_off()
    from .plotting import _riser_fill
    _riser_fill(ax, res)
    b = res.braced
    for X in _shape(res, b):
        ax.plot(X[:, 0], X[:, 1], color=S1, lw=2)
    s = _string(b)
    ax.plot(s[:, 0], s[:, 1], color=INK, lw=1)
    ax.plot([0], [0], marker="+", color=INK, ms=12, mew=1.5)
    ax.plot([0, b.x_nock], [0, b.y_nock], color=S2, lw=1.5)
    ax.plot([b.x_nock], [b.y_nock], "o", color=S2, ms=5)
    up, lo = _shape(res, b)
    p = s
    a_, c_ = p[0], p[-1]
    t = (c_ - a_) / np.linalg.norm(c_ - a_)
    nrm = np.array([-t[1], t[0]])
    for root, lab in [(up[0], "upper"), (lo[0], "lower")]:
        d = (root - a_) @ nrm
        foot = root - d * nrm
        ax.annotate("", xy=foot, xytext=root, arrowprops=dict(arrowstyle="<|-|>", color=INK2, lw=1,
                                                                 mutation_scale=8, shrinkA=0, shrinkB=0))
        ax.text(foot[0] + 0.012, foot[1] + (0.035 if lab == "upper" else -0.035),
                f"{lab} limb root to string:\n{abs(d) * 1e3:.1f} mm", ha="left", va="center",
                fontsize=9.5, color=INK)
    m = res.metrics
    ax.annotate("nocking point (10 mm above the\nline from the pivot, square to the string)",
                xy=(b.x_nock, b.y_nock), xytext=(b.x_nock + 0.012, b.y_nock + 0.10), fontsize=9.5,
                color=INK, arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
    ax.text(-0.01, -0.02, "pivot", fontsize=9.5, color=INK, ha="right", va="top")
    ax.set_title(f"Tiller: distance from the string to each limb root\n(upper − lower = "
                 f"{m['tiller_mm']:.1f} mm on the tillered longbow)", fontsize=11, color=INK, loc="left")
    ax.set_aspect("equal"); ax.set_xlim(-0.08, 0.42); ax.set_ylim(-0.25, 0.25)
    fig.savefig(path, bbox_inches="tight"); plt.close(fig)


def make_figures(examples: Path, wiki: Path = WIKI, progress=print):
    from .api import simulate, as_model
    from .sweep import sweep
    img = wiki / "img"
    img.mkdir(exist_ok=True)
    ex = {n: simulate(examples / f"{n}.json") for n in
          ("glass_recurve", "yew_longbow", "horn_bow_siyah", "carbon_golden_recurve", "tillered_longbow")}
    progress("simulated the examples")
    fig_anatomy(ex["glass_recurve"], img / "anatomy.svg")
    fig_force_draw([ex["glass_recurve"], ex["yew_longbow"]], ["glass recurve", "yew longbow"],
                   img / "force-draw.svg")
    fig_back_belly(img / "back-belly.svg")
    fig_bow_types([ex["yew_longbow"], ex["glass_recurve"], ex["carbon_golden_recurve"], ex["horn_bow_siyah"]],
                  ["Yew longbow\n(self bow)", "Glass/maple\nrecurve", "Carbon\nrecurve",
                   "Horn bow\nwith siyahs"], img / "bow-types.svg")
    fig_shot(ex["glass_recurve"], img / "shot-frames.svg")
    fig_tiller(ex["tillered_longbow"], img / "tiller.svg")
    progress("drawing the Pareto example (a small sweep)")
    base = as_model(examples / "glass_recurve.json")
    rows = sweep(base, {"limb.layers.0.thickness": list(np.linspace(0.4, 1.0, 6)),
                        "limb.layers.1.thickness.mm.0": list(np.linspace(1.5, 4.5, 6))},
                 normalize_draw_weight_lbf=35,
                 outputs=["stored_energy_J", "max_stress_utilisation", "draw_weight_lbf"])
    fig_pareto(rows, img / "pareto.svg")
    progress(f"figures written to {img}")
