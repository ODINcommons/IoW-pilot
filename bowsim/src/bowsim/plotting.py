"""Matplotlib figures: geometry overlay with stress map, force-draw, energy, stresses."""

from __future__ import annotations

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize

from .metrics import StaticResults, N_PER_LBF, node_stresses, stress_ratios

C_UNBRACED = "#9aa0a6"
C_BRACED = "#1f6feb"
C_DRAWN = "#d1242f"
C_STRING = "#333333"


def _mirror(xy):
    return np.stack([xy[:, 0], -xy[:, 1]], 1)


def _belly_line(res, state):
    asm = res.assembly
    X, psi = asm.mesh.positions(state.u[:asm.mesh.n_dofs])
    nb = np.stack([np.sin(psi), -np.cos(psi)], 1)
    return X, X + asm.thickness[:, None] * nb


def _string_full(state):
    p = state.string_points
    if p is None:
        return None
    return np.vstack([_mirror(p)[::-1], p[1:]])


def plot_geometry(res: StaticResults, ax=None, intermediate: int = 4, stress=True):
    asm = res.assembly
    if ax is None:
        fig, ax = plt.subplots(figsize=(6, 9))
    # riser
    rx, ry = asm.riser.outline()
    ax.fill(np.concatenate([rx, rx[::-1]]), np.concatenate([ry, -ry[::-1]]),
            color="#d0c3a8", alpha=0.7, lw=0, zorder=1)
    # unbraced
    back, belly = _belly_line(res, res.unbraced)
    for b in (back, belly):
        ax.plot(b[:, 0], b[:, 1], color=C_UNBRACED, lw=1, zorder=2)
        ax.plot(b[:, 0], -b[:, 1], color=C_UNBRACED, lw=1, zorder=2)
    # intermediate draw states
    n = len(res.states)
    for k in np.linspace(0, n - 1, intermediate + 2).astype(int)[1:-1]:
        st = res.states[k]
        X, _ = _belly_line(res, st)
        ax.plot(X[:, 0], X[:, 1], color="#c9d1d9", lw=0.8, zorder=2)
        ax.plot(X[:, 0], -X[:, 1], color="#c9d1d9", lw=0.8, zorder=2)
        s = _string_full(st)
        ax.plot(s[:, 0], s[:, 1], color="#c9d1d9", lw=0.6, zorder=2)
    # braced
    X, Bl = _belly_line(res, res.braced)
    ax.plot(X[:, 0], X[:, 1], color=C_BRACED, lw=1.5, zorder=3, label="braced")
    ax.plot(X[:, 0], -X[:, 1], color=C_BRACED, lw=1.5, zorder=3)
    s = _string_full(res.braced)
    ax.plot(s[:, 0], s[:, 1], color=C_BRACED, lw=0.8, ls="--", zorder=3)
    # full draw, colour-coded by stress utilisation
    st = res.states[-1]
    X, Bl = _belly_line(res, st)
    if stress:
        ratio = stress_ratios(asm, node_stresses(asm, st)).max(axis=1)
        vmax = max(1.0, float(ratio.max()))
        mid = 0.5 * (X + Bl)
        segs = np.stack([mid[:-1], mid[1:]], 1)
        val = 0.5 * (ratio[:-1] + ratio[1:])
        for sign in (1, -1):
            sg = segs.copy(); sg[..., 1] *= sign
            lc = LineCollection(sg, cmap="turbo", norm=Normalize(0, vmax), linewidths=4, zorder=4)
            lc.set_array(val)
            ax.add_collection(lc)
        cb = plt.colorbar(lc, ax=ax, fraction=0.04, pad=0.02)
        cb.set_label("stress / working limit (full draw)")
    else:
        ax.plot(X[:, 0], X[:, 1], color=C_DRAWN, lw=2, zorder=4)
        ax.plot(X[:, 0], -X[:, 1], color=C_DRAWN, lw=2, zorder=4)
    s = _string_full(st)
    ax.plot(s[:, 0], s[:, 1], color=C_STRING, lw=1, zorder=4, label="full draw")
    ax.plot([0], [0], "k+", ms=10)
    ax.set_aspect("equal")
    ax.set_xlabel("x [m]  (toward archer →)")
    ax.set_ylabel("y [m]")
    ax.set_title(f"{asm.model.name}: unbraced / braced / drawn")
    ax.grid(alpha=0.3)
    ax.legend(loc="lower left", fontsize=8)
    return ax


def plot_force_draw(res: StaticResults, ax=None, units="lbf"):
    if ax is None:
        _, ax = plt.subplots(figsize=(7, 4.5))
    x = res.draw * 1e3
    if units == "lbf":
        F, lab = res.force / N_PER_LBF, "draw force [lbf]"
    else:
        F, lab = res.force, "draw force [N]"
    ax.plot(x, F, color=C_DRAWN, lw=2, label="force")
    B, D = x[0], x[-1]
    ax.plot([B, D], [0, F[-1]], color="#888", ls=":", lw=1, label="linear reference")
    ax.fill_between(x, F, np.interp(x, [B, D], [0, F[-1]]), color=C_DRAWN, alpha=0.08)
    ax.set_xlabel("draw (pivot → string) [mm]")
    ax.set_ylabel(lab)
    ax2 = ax.twinx()
    ax2.plot(x, res.stiffness * 1e-3, color=C_BRACED, lw=1, ls="--", label="stiffness dF/dx")
    ax2.set_ylabel("stiffness [N/mm]", color=C_BRACED)
    m = res.metrics
    ax.set_title(f"Force-draw  |  {m['draw_weight_lbf']:.1f} lbf @ {D:.0f} mm, "
                 f"E = {m['stored_energy_J']:.1f} J, q = {m['static_quality_q']:.3f}")
    ax.grid(alpha=0.3)
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8)
    return ax


def plot_energy(res: StaticResults, ax=None):
    if ax is None:
        _, ax = plt.subplots(figsize=(7, 4))
    x = res.draw * 1e3
    ax.plot(x, res.energy, color="#8250df", lw=2, label="stored energy (total)")
    El = np.array([s.energy_limbs for s in res.states]) - res.braced.energy_limbs
    Es = np.array([s.energy_string for s in res.states]) - res.braced.energy_string
    ax.plot(x, El, color="#8250df", lw=1, ls="--", label="limbs")
    ax.plot(x, Es, color="#8250df", lw=1, ls=":", label="string")
    ax.set_xlabel("draw [mm]"); ax.set_ylabel("energy [J]")
    ax2 = ax.twinx()
    ax2.plot(x, res.tension, color="#666", lw=1, label="string tension")
    ax2.set_ylabel("string tension [N]", color="#666")
    ax.grid(alpha=0.3)
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, fontsize=8, loc="upper left")
    ax.set_title("Stored energy and string tension")
    return ax


def plot_stress(res: StaticResults, ax=None):
    asm = res.assembly
    if ax is None:
        _, ax = plt.subplots(figsize=(7, 4))
    s = asm.s_nodes * 1e3
    sig = res.stress_full / 1e6
    fib = asm.node_sections[0].fibres
    colors = plt.cm.tab10(np.arange(len(asm.layer_materials)))
    for j, f in enumerate(fib):
        ax.plot(s, sig[:, j], color=colors[f.layer], lw=1.5 if f.where == "back" else 1,
                ls="-" if f.where == "back" else "--",
                label=f"L{f.layer} {f.material.name} ({f.where} face)")
    sf = asm.model.settings.safety_factor
    for li, mat in enumerate(asm.layer_materials):
        ax.axhline(mat.sigma_t / 1e6 / sf, color=colors[li], lw=0.6, ls=":")
        ax.axhline(-mat.sigma_c / 1e6 / sf, color=colors[li], lw=0.6, ls=":")
    for a, b in asm.profile.rigid_ranges:
        ax.axvspan(a * 1e3, b * 1e3, color="#ddd", alpha=0.6)
    ax.set_xlabel("arc length from limb root s [mm]")
    ax.set_ylabel("stress at full draw [MPa]  (+ tension)")
    ax.set_title("Layer stresses at full draw (dotted: working limits)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7, ncol=1)
    return ax


# ---------------------------------------------------------------- shot (dynamics)
def _has_shot(res):
    sh = getattr(res, "shot", None)
    return sh is not None and np.isfinite(sh.launch_velocity)


def plot_shot(res: StaticResults, ax=None):
    """Arrow velocity, string force and grip (hand) force against time."""
    sh = res.shot
    if ax is None:
        _, ax = plt.subplots(figsize=(7, 4))
    t = sh.t * 1e3
    ax.plot(t, sh.arrow_vel, color=C_DRAWN, lw=2, label="arrow velocity")
    ax.set_xlabel("time after release [ms]")
    ax.set_ylabel("arrow velocity [m/s]", color=C_DRAWN)
    ax.axvline(sh.t_exit * 1e3, color="#555", lw=0.8, ls=":")
    ax.text(sh.t_exit * 1e3, 0.02, " arrow exit", transform=ax.get_xaxis_transform(),
            fontsize=8, color="#555")
    ax2 = ax.twinx()
    ax2.plot(t, sh.string_force, color=C_STRING, lw=1, label="string force")
    ax2.plot(t, sh.grip_force, color=C_BRACED, lw=1, ls="--",
             label="grip force (+ toward target)")
    ax2.axhline(0, color="#aaa", lw=0.5)
    ax2.set_ylabel("force [N]")
    m = res.metrics
    ax.set_title(f"Shot  |  c = {sh.launch_velocity:.1f} m/s "
                 f"({sh.launch_velocity / 0.3048:.0f} ft/s), efficiency "
                 f"{m['efficiency'] * 100:.1f} %, virtual mass {m['virtual_mass_g']:.1f} g")
    ax.grid(alpha=0.3)
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, fontsize=8, loc="upper left")
    return ax


def plot_shot_energy(res: StaticResults, ax=None):
    """Where the stored energy goes during the shot."""
    sh = res.shot
    if ax is None:
        _, ax = plt.subplots(figsize=(7, 4))
    t = sh.t * 1e3
    parts = [sh.energy_potential, sh.energy_kinetic_bow, sh.energy_kinetic_arrow,
             sh.energy_dissipated]
    labels = ["elastic (bow + string)", "kinetic: limbs + string", "kinetic: arrow",
              "dissipated (damping)"]
    colors = ["#8250df", "#1f6feb", C_DRAWN, "#9aa0a6"]
    ax.stackplot(t, *parts, labels=labels, colors=colors, alpha=0.8)
    ax.axvline(sh.t_exit * 1e3, color="#555", lw=0.8, ls=":")
    ax.set_xlabel("time after release [ms]"); ax.set_ylabel("energy [J]")
    ax.set_title("Energy partition during the shot")
    ax.legend(fontsize=7, loc="lower left")
    ax.grid(alpha=0.3)
    return ax


def plot_shot_frame(res: StaticResults, k: int, ax=None, stress=True, trail=True):
    """Bow shape at shot snapshot ``k`` (for playback); optional faint trail of
    earlier frames.  Stress colouring uses the frame's own utilisation."""
    asm = res.assembly
    sh = res.shot
    if ax is None:
        _, ax = plt.subplots(figsize=(5, 8))
    rx, ry = asm.riser.outline()
    ax.fill(np.concatenate([rx, rx[::-1]]), np.concatenate([ry, -ry[::-1]]),
            color="#d0c3a8", alpha=0.7, lw=0, zorder=1)
    nd = asm.mesh.n_dofs
    if trail:
        for j in range(0, k, max(1, k // 6) if k else 1):
            X, _ = asm.mesh.positions(sh.snapshots[j]["u"][:nd])
            ax.plot(X[:, 0], X[:, 1], color="#e1e4e8", lw=0.7, zorder=2)
            ax.plot(X[:, 0], -X[:, 1], color="#e1e4e8", lw=0.7, zorder=2)
    snap = sh.snapshots[k]
    u = snap["u"]
    X, psi = asm.mesh.positions(u[:nd])
    nb = np.stack([np.sin(psi), -np.cos(psi)], 1)
    mid = X + 0.5 * asm.thickness[:, None] * nb
    if stress:
        class _S: pass
        st = _S(); st.u = u
        ratio = stress_ratios(asm, node_stresses(asm, st)).max(axis=1)
        segs = np.stack([mid[:-1], mid[1:]], 1)
        val = 0.5 * (ratio[:-1] + ratio[1:])
        vmax = max(1.0, float(sh.stress_max.max()))
        for sign in (1, -1):
            sg = segs.copy(); sg[..., 1] *= sign
            lc = LineCollection(sg, cmap="turbo", norm=Normalize(0, vmax), linewidths=4, zorder=4)
            lc.set_array(val)
            ax.add_collection(lc)
    else:
        ax.plot(mid[:, 0], mid[:, 1], color=C_DRAWN, lw=2, zorder=4)
        ax.plot(mid[:, 0], -mid[:, 1], color=C_DRAWN, lw=2, zorder=4)
    p = snap["string"]
    s = np.vstack([_mirror(p)[::-1], p[1:]])
    ax.plot(s[:, 0], s[:, 1], color=C_STRING, lw=1, zorder=5)
    # arrow (shaft drawn from the nock toward the target)
    t = snap["t"]
    if snap["attached"]:
        nock = p[0, 0]
    else:
        nock = sh.xc[0] - (sh.xc[0] - np.interp(sh.t_exit, sh.t, sh.xc)) - \
            sh.launch_velocity * (t - sh.t_exit)
    L_arrow = asm.draw_length + 0.05
    ax.plot([nock, nock - L_arrow], [0, 0], color="#2da44e", lw=2, zorder=6)
    ax.set_aspect("equal")
    Xb, _ = asm.mesh.positions(res.braced.u[:nd])
    lim_y = 1.08 * float(max(np.abs(Xb[:, 1]).max(), np.abs(X[:, 1]).max()))
    ax.set_ylim(-lim_y, lim_y)
    ax.set_xlim(-0.35, asm.draw_length + 0.05)
    ax.set_title(f"t = {t * 1e3:.2f} ms" + ("" if snap["attached"] else "  (arrow away)"))
    ax.grid(alpha=0.3)
    return ax


def report_figure(res: StaticResults, path=None):
    if not _has_shot(res):
        fig = plt.figure(figsize=(15, 10), constrained_layout=True)
        gs = fig.add_gridspec(3, 2, width_ratios=[1, 1.4])
        plot_geometry(res, fig.add_subplot(gs[:, 0]))
        plot_force_draw(res, fig.add_subplot(gs[0, 1]))
        plot_energy(res, fig.add_subplot(gs[1, 1]))
        plot_stress(res, fig.add_subplot(gs[2, 1]))
    else:
        fig = plt.figure(figsize=(15, 13), constrained_layout=True)
        gs = fig.add_gridspec(4, 2, width_ratios=[1, 1.4])
        plot_geometry(res, fig.add_subplot(gs[:3, 0]))
        plot_shot_energy(res, fig.add_subplot(gs[3, 0]))
        plot_force_draw(res, fig.add_subplot(gs[0, 1]))
        plot_energy(res, fig.add_subplot(gs[1, 1]))
        plot_stress(res, fig.add_subplot(gs[2, 1]))
        plot_shot(res, fig.add_subplot(gs[3, 1]))
    if path:
        fig.savefig(path, dpi=110)
        plt.close(fig)
    return fig


def shot_animation(res: StaticResults, path, fps: int = 12, dpi: int = 70, stress=True):
    """Write the shot playback as an animated GIF (``path`` may be a file
    name or a binary file object).  Uses the stored snapshots."""
    from matplotlib.animation import FuncAnimation, PillowWriter
    sh = res.shot
    fig, ax = plt.subplots(figsize=(4.5, 7))

    def frame(k):
        ax.clear()
        plot_shot_frame(res, k, ax, stress=stress, trail=False)
        ax.set_xlabel("x [m]")
        return []

    anim = FuncAnimation(fig, frame, frames=len(sh.snapshots), interval=1000 / fps)
    if isinstance(path, (str, bytes)) or hasattr(path, "__fspath__"):
        anim.save(path, writer=PillowWriter(fps=fps), dpi=dpi)
    else:   # file-like: go through a temporary file (PillowWriter needs a path)
        import os, tempfile
        fd, tmp = tempfile.mkstemp(suffix=".gif")
        os.close(fd)
        try:
            anim.save(tmp, writer=PillowWriter(fps=fps), dpi=dpi)
            with open(tmp, "rb") as f:
                path.write(f.read())
        finally:
            os.remove(tmp)
    plt.close(fig)
