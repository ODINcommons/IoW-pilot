"""Post-processing: performance metrics, stresses, viability & safety flags."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

import numpy as np

from .build import BowAssembly
from .statics import State

N_PER_LBF = 4.4482216152605
M_PER_IN = 0.0254
J_PER_FTLBF = 1.3558179483314


def node_stresses(asm: BowAssembly, state: State) -> np.ndarray:
    """Fibre stresses at every node: array (n_nodes, n_fibres) [Pa].
    End values of neighbouring elements are averaged at interior nodes."""
    eps, kap = asm.mesh.strains(state.u[:asm.mesh.n_dofs])
    n = asm.mesh.n_nodes
    nf = len(asm.node_sections[0].fibres)
    out = np.zeros((n, nf))
    cnt = np.zeros(n)
    for e in range(n - 1):
        for j, node in enumerate((e, e + 1)):
            out[node] += asm.node_sections[node].stresses(eps[e], kap[e, j])
            cnt[node] += 1
    return out / cnt[:, None]


def stress_ratios(asm: BowAssembly, sig: np.ndarray) -> np.ndarray:
    """sigma / sigma_limit (limit divided by the safety factor), tension and
    compression treated separately. Rigid regions are zeroed."""
    sf = asm.model.settings.safety_factor
    fib = asm.node_sections[0].fibres
    lim_t = np.array([f.material.sigma_t for f in fib]) / sf
    lim_c = np.array([f.material.sigma_c for f in fib]) / sf
    ratio = np.where(sig >= 0, sig / lim_t, -sig / lim_c)
    ratio[asm.node_rigid] = 0.0
    return ratio


@dataclass
class StaticResults:
    assembly: BowAssembly
    unbraced: State
    braced: State
    states: List[State]
    warnings: List[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    stress_full: np.ndarray | None = None     # (nodes, fibres) at full draw
    stress_max: np.ndarray | None = None      # max ratio over the draw (nodes, fibres)
    stress_brace: np.ndarray | None = None
    shot: object | None = None                # dynamics.ShotResult (None if not run)
    lower_assembly: BowAssembly | None = None  # full (asymmetric) bow: the lower limb
    stress_max_lower: np.ndarray | None = None
    stress_full_lower: np.ndarray | None = None

    @property
    def full_bow(self) -> bool:
        return self.lower_assembly is not None

    # convenient curve arrays -------------------------------------------------
    @property
    def draw(self):
        return np.array([s.xc for s in self.states])

    @property
    def force(self):
        return np.array([s.force for s in self.states])

    @property
    def stiffness(self):
        return np.array([s.stiffness for s in self.states])

    @property
    def tension(self):
        return np.array([s.tension for s in self.states])

    @property
    def energy(self):
        return np.array([s.energy_limbs + s.energy_string for s in self.states]) - \
            (self.braced.energy_limbs + self.braced.energy_string)

    def curves_dict(self):
        return {
            "draw_mm": (self.draw * 1e3).tolist(),
            "force_N": self.force.tolist(),
            "force_lbf": (self.force / N_PER_LBF).tolist(),
            "stiffness_N_per_mm": (self.stiffness * 1e-3).tolist(),
            "string_tension_N": self.tension.tolist(),
            "stored_energy_J": self.energy.tolist(),
        }

    def to_dict(self, curves=True):
        d = {"name": self.assembly.model.name, "metrics": self.metrics,
             "warnings": self.warnings}
        if curves:
            d["curves"] = self.curves_dict()
            if self.shot is not None and np.isfinite(self.shot.launch_velocity):
                d["shot"] = self.shot.to_dict(every=max(1, len(self.shot.t) // 400))
            asm = self.assembly
            d["limb"] = {
                "s_mm": (asm.s_nodes * 1e3).tolist(),
                "width_mm": (asm.width * 1e3).tolist(),
                "thickness_mm": (asm.thickness * 1e3).tolist(),
                "stress_ratio_max": self.stress_max.max(axis=1).tolist(),
            }
        return d


def compute_metrics(res: StaticResults) -> dict:
    asm = res.assembly
    m = asm.model
    x, F, k = res.draw, res.force, res.stiffness
    D, B = asm.draw_length, asm.brace_height
    FD = F[-1]
    A = float(np.trapezoid(F, x))
    A_energy = float(res.energy[-1])
    q = A / (D * FD) if FD > 0 else np.nan
    linear = 0.5 * (D - B) * FD
    hump = A - linear
    # late-draw stacking: mean slope over the last 2 inches
    mask = x >= D - 2 * M_PER_IN
    if mask.sum() >= 2:
        stack = (F[-1] - F[mask][0]) / (x[-1] - x[mask][0])
    else:
        stack = k[-1]

    # stresses (both limbs for a full bow)
    limbs = [("upper", asm, res.states)]
    if res.full_bow:
        class _Lower:
            def __init__(self, st):
                self.u = st.u_lower
        limbs.append(("lower", res.lower_assembly, [_Lower(st) for st in res.states]))
    layer_report = []
    lat_any, lat_s = False, []
    for limb_name, a_, sts in limbs:
        sig_states = [node_stresses(a_, s) for s in sts]
        smax_ratio = np.array([stress_ratios(a_, s) for s in sig_states]).max(axis=0)
        if limb_name == "upper":
            res.stress_max, res.stress_full, res.stress_brace = smax_ratio, sig_states[-1], sig_states[0]
        else:
            res.stress_max_lower, res.stress_full_lower = smax_ratio, sig_states[-1]
        fib = a_.node_sections[0].fibres
        tag = f"{limb_name} limb, " if res.full_bow else ""
        for li, mat in enumerate(a_.layer_materials):
            cols = [j for j, f in enumerate(fib) if f.layer == li]
            sig_all = np.array(sig_states)[:, :, cols]
            sig_all[:, a_.node_rigid, :] = 0
            smax, smin = float(sig_all.max()), float(sig_all.min())
            rmax = float(smax_ratio[:, cols].max())
            imax = int(np.unravel_index(smax_ratio[:, cols].argmax(), smax_ratio[:, cols].shape)[0])
            entry = {
                "layer": li, "material": mat.name,
                "max_tension_MPa": max(0.0, smax) / 1e6, "max_compression_MPa": max(0.0, -smin) / 1e6,
                "limit_tension_MPa": mat.sigma_t / 1e6 / m.settings.safety_factor,
                "limit_compression_MPa": mat.sigma_c / 1e6 / m.settings.safety_factor,
                "utilisation": rmax, "critical_s_mm": float(a_.s_nodes[imax] * 1e3),
                "ok": rmax <= 1.0,
            }
            if res.full_bow:
                entry["limb"] = limb_name
            layer_report.append(entry)
            if rmax > 1.0:
                res.warnings.append(
                    f"Layer {li} ({tag}{mat.name}) overstressed: {rmax*100:.0f}% of its working "
                    f"limit at s = {a_.s_nodes[imax]*1e3:.0f} mm.")
        # lateral stability: width < thickness on flexible parts
        lat = (a_.width < a_.thickness) & ~a_.node_rigid
        if lat.any():
            lat_any = True
            ss = (a_.s_nodes[lat] * 1e3).tolist()
            lat_s += ss
            res.warnings.append(
                f"Lateral stability: {tag}width < thickness at {lat.sum()} station(s) "
                f"(s = {min(ss):.0f}-{max(ss):.0f} mm); risk of limb twist.")
    lat = np.array([lat_any])

    unstable_draw = [s.xc for s in res.states if not s.stable]
    neg_slope = bool(np.any(k < 0))
    if neg_slope:
        res.warnings.append("Force-draw curve has a negative-slope region (let-off / snap).")

    if res.full_bow:
        limb_mass = asm.limb_mass + res.lower_assembly.limb_mass
        string_len = res.braced.L0
    else:
        limb_mass = 2 * asm.limb_mass
        string_len = 2 * res.braced.L0
    string_mass = string_len * asm.string_linear_density
    ma = m.arrow.mass_g * 1e-3

    metrics = {
        "draw_weight_N": FD, "draw_weight_lbf": FD / N_PER_LBF,
        "brace_height_mm": B * 1e3, "draw_length_mm": D * 1e3,
        "stored_energy_J": A, "stored_energy_ftlbf": A / J_PER_FTLBF,
        "stored_energy_check_J": A_energy,
        "energy_balance_error": abs(A - A_energy) / max(abs(A), 1e-12),
        "se_per_pdf_mm": A / FD * 1e3 if FD > 0 else np.nan,
        "se_per_pdf_in": A / FD / M_PER_IN if FD > 0 else np.nan,
        "static_quality_q": q,
        "hump_energy_J": hump, "hump_ratio": A / linear if linear > 0 else np.nan,
        "stacking_rate_N_per_mm": stack * 1e-3,
        "stacking_rate_lbf_per_in": stack / N_PER_LBF * M_PER_IN,
        "final_stiffness_N_per_mm": k[-1] * 1e-3,
        "string_tension_brace_N": res.braced.tension,
        "string_tension_full_draw_N": res.states[-1].tension,
        "string_tension_max_static_N": float(res.tension.max()),
        "string_length_mm": string_len * 1e3,
        "string_mass_g": string_mass * 1e3,
        "limb_mass_g": limb_mass * 1e3,
        "max_width_mm": float(max(a_.width[~a_.node_rigid].max() for _, a_, _ in limbs) * 1e3),
        "max_thickness_mm": float(max(a_.thickness[~a_.node_rigid].max() for _, a_, _ in limbs) * 1e3),
        "arrow_mass_g": ma * 1e3,
        "grains_per_lbf": (ma * 1e3 * 15.4324) / (FD / N_PER_LBF) if FD > 0 else np.nan,
        "max_stress_utilisation": float(max(res.stress_max.max(),
                                            res.stress_max_lower.max() if res.full_bow else 0.0)),
        "layers": layer_report,
        "braced_stable": res.braced.stable,
        "braced_min_eigenvalue": res.braced.min_eig,
        "unstable_draw_positions_mm": [x * 1e3 for x in unstable_draw],
        "lateral_stability_ok": not lat.any(),
        "lateral_unstable_s_mm": lat_s,
        "string_contact_at_brace": len(res.braced.contact_nodes) > 0,
        "negative_slope": neg_slope,
    }
    if res.full_bow:
        metrics.update(asymmetry_metrics(res))
    metrics.update(dynamic_metrics(res, A))
    res.metrics = metrics
    return metrics


def asymmetry_metrics(res: StaticResults) -> dict:
    """Full-bow quantities: tiller, nock line rotation, tension split."""
    b, d = res.braced, res.states[-1]
    asm_u, asm_l = res.assembly, res.lower_assembly
    # tiller: perpendicular distance from the braced string to each limb root
    # (pocket), upper minus lower; + = upper limb further from the string
    p = b.string_points
    a_, c_ = p[0], p[-1]                         # lower nock, upper nock
    t = (c_ - a_) / np.linalg.norm(c_ - a_)
    nrm = np.array([-t[1], t[0]])

    def dist(q):
        return abs((q - a_) @ nrm)
    root_u = asm_u.mesh.X0[0]
    root_l = asm_l.mesh.X0[0] * np.array([1.0, -1.0])
    return {
        "tiller_mm": (dist(root_u) - dist(root_l)) * 1e3,
        "nock_angle_brace_deg": float(np.degrees(b.phi)),
        "nock_angle_full_draw_deg": float(np.degrees(d.phi)),
        "bow_rotation_during_draw_deg": float(np.degrees(b.phi - d.phi)),
        "nock_height_full_draw_mm": d.y_nock * 1e3,
        "string_split_upper": b.sigma,
        "string_tension_upper_full_draw_N": d.tension_upper,
        "string_tension_lower_full_draw_N": d.tension_lower,
    }


DYNAMIC_KEYS = ("arrow_velocity_m_s", "arrow_velocity_fps", "arrow_energy_J", "efficiency",
                "virtual_mass_g", "exit_time_ms", "peak_string_force_N",
                "peak_string_force_post_exit_N", "string_force_ratio", "peak_grip_force_N",
                "peak_recoil_N", "limb_frequency_hz", "max_stress_utilisation_dynamic",
                "dynamic_energy_error", "nock_transverse_velocity_m_s", "peak_hand_torque_Nm")


def dynamic_metrics(res: StaticResults, A: float) -> dict:
    """Shot metrics.  efficiency = arrow kinetic energy / stored energy
    (= 1/2 m_a c_l^2 / A);  Klopsteg virtual mass K from A = 1/2 (m_a + K) c_l^2."""
    out = {k: None for k in DYNAMIC_KEYS}
    sh = res.shot
    if sh is None or not np.isfinite(sh.launch_velocity):
        return out
    asm = res.assembly
    ma = asm.model.arrow.mass_g * 1e-3
    c = sh.launch_velocity
    post = sh.t > sh.t_exit
    tot = sh.energy_potential + sh.energy_kinetic_bow + sh.energy_kinetic_arrow + \
        sh.energy_dissipated
    FD = res.force[-1]
    P = sh.grip_force
    out.update({
        "arrow_velocity_m_s": c, "arrow_velocity_fps": c / 0.3048,
        "arrow_energy_J": 0.5 * ma * c * c,
        "efficiency": 0.5 * ma * c * c / A if A > 0 else np.nan,
        "virtual_mass_g": (2 * A / (c * c) - ma) * 1e3,
        "exit_time_ms": sh.t_exit * 1e3,
        "peak_string_force_N": float(sh.string_force.max()),
        "peak_string_force_post_exit_N": float(sh.string_force[post].max()) if post.any() else np.nan,
        "string_force_ratio": float(sh.string_force.max() / FD) if FD > 0 else np.nan,
        # grip force: + pushes toward the target. Recoil = largest pull back toward
        # the archer (negative), after the hand's static push has been released.
        "peak_grip_force_N": float(np.abs(P).max()),
        "peak_recoil_N": float(max(0.0, -P.min())),
        "limb_frequency_hz": sh.omega0 / (2 * np.pi),
        "max_stress_utilisation_dynamic": float(max(
            sh.stress_max.max(), getattr(sh, "stress_max_lower", np.zeros(1)).max())),
        "dynamic_energy_error": float(np.ptp(tot) / A) if A > 0 else np.nan,
    })
    if getattr(sh, "full_bow", False):
        out["nock_transverse_velocity_m_s"] = float(sh.nock_transverse_velocity_exit)
        out["peak_hand_torque_Nm"] = float(np.abs(sh.grip_torque).max())
    static_max = max(res.stress_max.max(),
                     res.stress_max_lower.max() if res.stress_max_lower is not None else 0.0)
    dyn_max = out["max_stress_utilisation_dynamic"]
    if dyn_max > max(1.0, static_max * 1.05):
        lower = sh.stress_max.max() < dyn_max
        sm, a_ = (sh.stress_max_lower, res.lower_assembly) if lower else (sh.stress_max, asm)
        i = np.unravel_index(sm.argmax(), sm.shape)
        res.warnings.append(
            f"Dynamic stress during the shot reaches {dyn_max*100:.0f}% of the working limit "
            f"({'lower limb, ' if lower else ''}s = {a_.s_nodes[i[0]]*1e3:.0f} mm), "
            "above the static peak.")
    return out
