"""Dynamic shot simulation: implicit Newmark-beta with adaptive time stepping.

The bow is released from the static full-draw state.  The arrow is a point
mass riding on the string centre until the nock can no longer hold it:

    a_arrow + F_clamp / m_a <= 0        (a_arrow measured in the shot direction)

after which it flies on at its launch velocity c_l while the bow keeps
vibrating.  The run continues to ``time_span_factor`` x the launch time to
capture the post-exit peak string force and the hand-shock (grip reaction).

Half-bow model (same reduced coordinates as the static solver, so rigid
siyah ears stay exact): every energy and the string-centre force are half
of the whole bow's.

Masses
    limb: lumped node masses and rotary inertias; rigid ears carry their
    rigid-body mass via the consistent reduced mass J^T M J plus the
    centripetal terms of the slaved nodes.  String mass m_s is lumped
    m_s/3 at each tip and m_s/3 at the centre (m_s/6 in the half model, as
    the centre is shared); the arrow adds m_a/2 to the centre while attached.

Damping
    limbs: stiffness-proportional Rayleigh damping D = alpha K with
    alpha = 2 zeta_0 / omega_0, omega_0 = first natural frequency of the
    unbraced limb.  string: Kelvin-Voigt dash-pot  T = k (L - L0) + eta L'
    (only while taut), eta = 2 zeta_s sqrt(k m_s/2).

Integrator
    Newmark average acceleration (beta = 1/4, gamma = 1/2: unconditionally
    stable, no numerical dissipation), Newton iterations on the exact
    tangent.  The step is capped at T_1 / steps_per_period (T_1 = first
    period of the drawn bow with arrow) and refined by the local error
    estimate  e = dt^2 (beta - 1/6) (a_{n+1} - a_n).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
import scipy.linalg as sla

from .build import BowAssembly
from .statics import StaticSolver, State, SolverError

BETA, GAMMA = 0.25, 0.5


@dataclass
class ShotResult:
    t: np.ndarray                    # time [s]
    xc: np.ndarray                   # string-centre position [m]
    vc: np.ndarray                   # string-centre velocity [m/s] (+ = toward archer)
    ac: np.ndarray                   # string-centre acceleration [m/s^2]
    arrow_pos: np.ndarray            # arrow travel from full draw, shot direction [m]
    arrow_vel: np.ndarray            # arrow speed, shot direction [m/s]
    string_force: np.ndarray         # string tension incl. damping [N]
    grip_force: np.ndarray           # force of the hand on the bow, + toward the target [N]
    energy_potential: np.ndarray     # whole bow, relative to braced [J]
    energy_kinetic_bow: np.ndarray   # limbs + string [J]
    energy_kinetic_arrow: np.ndarray
    energy_dissipated: np.ndarray
    t_exit: float
    launch_velocity: float
    omega0: float                    # first natural frequency of the unbraced limb [rad/s]
    omega1: float                    # first frequency of the drawn bow with arrow [rad/s]
    stress_max: Optional[np.ndarray] = None   # max stress ratio over the shot (nodes, fibres)
    stress_max_post_exit: Optional[np.ndarray] = None
    snapshots: List[dict] = field(default_factory=list)   # t, u (full), string points
    n_steps: int = 0
    n_rejected: int = 0
    warnings: List[str] = field(default_factory=list)

    def to_dict(self, every: int = 1):
        sl = slice(None, None, every)
        return {k: getattr(self, k)[sl].tolist() for k in
                ("t", "xc", "vc", "arrow_pos", "arrow_vel", "string_force", "grip_force",
                 "energy_potential", "energy_kinetic_bow", "energy_kinetic_arrow",
                 "energy_dissipated")} | {"t_exit": self.t_exit,
                                           "launch_velocity": self.launch_velocity}


def limb_mass_vector(S: StaticSolver, extra_tip: float = 0.0) -> np.ndarray:
    """Lumped limb masses / inertias on the full DOF vector (x_C entry zero);
    ``extra_tip`` is added to the translational mass of the tip node."""
    asm = S.asm
    mf = np.zeros(S.n_full)
    mf[0:S.nl:3] = asm.node_mass
    mf[1:S.nl:3] = asm.node_mass
    mf[2:S.nl:3] = asm.node_inertia
    tip = asm.mesh.n_nodes - 1
    mf[3 * tip] += extra_tip
    mf[3 * tip + 1] += extra_tip
    return mf


def reduced_mass(S: StaticSolver, J, m_full):
    if J is None:
        return np.diag(m_full[S.red_to_full])
    return (J.T * m_full) @ J


def centripetal(S: StaticSolver, vel, J, d2, m_full):
    """Inertia force of slaved (rigid-ear) nodes due to the master's spin."""
    if J is None:
        return np.zeros(S.n)
    km = S.slave_master_red
    w2 = vel[3 * km + 2] ** 2
    acc = np.zeros(S.n_full)
    acc[3 * S.slaves] = d2[:, 0] * w2
    acc[3 * S.slaves + 1] = d2[:, 1] * w2
    return J.T @ (m_full * acc)


def limb_frequency(S: StaticSolver) -> float:
    """First natural frequency [rad/s] of the unbraced limb (no string),
    clamped at the riser."""
    v = np.zeros(S.n)
    e = S.half_eval(v, 0.0, 1.0)
    m = S.ic
    K = e["Kb"][:m, :m]
    J, _ = S._jac(v) if len(S.slaves) else (None, None)
    mf = limb_mass_vector(S)
    mf[S.nl] = 1.0
    M = reduced_mass(S, J, mf)[:m, :m]
    fr = S.free
    lam = sla.eigh(K[np.ix_(fr, fr)], M[np.ix_(fr, fr)], eigvals_only=True,
                   subset_by_index=[0, 0])[0]
    return float(np.sqrt(max(lam, 1e-12)))


class DynamicSolver:
    def __init__(self, asm: BowAssembly, statics: StaticSolver, braced: State, drawn: State):
        self.asm = asm
        self.S = statics
        self.braced = braced
        self.drawn = drawn
        self.L0 = drawn.L0
        m = asm.model
        dyn = m.dynamics
        self.spec = dyn
        S = statics
        self.n = S.n
        self.ic = S.ic
        self.F = np.concatenate([S.free, [S.ic]])        # dynamic unknowns
        self.has_slaves = len(S.slaves) > 0
        self.nl = S.nl
        # ---- full lumped mass vector (limb nodes + string centre)
        mf = np.zeros(S.n_full)
        mf[0:self.nl:3] = asm.node_mass
        mf[1:self.nl:3] = asm.node_mass
        mf[2:self.nl:3] = asm.node_inertia
        self.m_string = asm.string_linear_density * 2 * self.L0      # whole string
        tip = asm.mesh.n_nodes - 1
        mf[3 * tip] += self.m_string / 3
        mf[3 * tip + 1] += self.m_string / 3
        mf[self.nl] += self.m_string / 6
        mf[3 * tip] += m.string.tip_mass_g * 1e-3
        mf[3 * tip + 1] += m.string.tip_mass_g * 1e-3
        mf[self.nl] += m.string.serving_mass_g * 1e-3 / 2
        self.m_full_bow = mf
        self.m_arrow = m.arrow.mass_g * 1e-3
        self.F_clamp = m.arrow.nock_clamp_N
        # ---- string damping
        k_half = asm.string_EA / self.L0
        zs = m.string.damping_ratio if m.string.damping_ratio is not None else \
            asm.string_material.damping_ratio
        self.eta = 2 * zs * np.sqrt(k_half * self.m_string / 2)
        # ---- limb Rayleigh damping from the unbraced limb's first mode
        self.omega0 = self._limb_frequency()
        self.alpha = 2 * dyn.limb_damping_ratio / self.omega0

    # ------------------------------------------------------------------ kinematics
    def _J(self, v):
        if not self.has_slaves:
            return None, None
        return self.S._jac(v)

    def _reduce_mass(self, J, m_full):
        if J is None:
            return np.diag(m_full[self.S.red_to_full])
        return (J.T * m_full) @ J

    def _centripetal(self, v, vel, J, d2, m_full):
        if J is None:
            return np.zeros(self.n)
        S = self.S
        km = S.slave_master_red
        w2 = vel[3 * km + 2] ** 2
        acc = np.zeros(S.n_full)
        acc[3 * S.slaves] = d2[:, 0] * w2
        acc[3 * S.slaves + 1] = d2[:, 1] * w2
        return J.T @ (m_full * acc)

    def _reduce(self, J, f_full, K_full=None, d2=None, f_for_geo=None):
        r = self.S.red_to_full
        if J is None:
            return f_full[r], (K_full[np.ix_(r, r)] if K_full is not None else None)
        fr = J.T @ f_full
        Kr = None
        if K_full is not None:
            Kr = J.T @ K_full @ J
            S = self.S
            fg = f_full if f_for_geo is None else f_for_geo
            for i, (j, k) in enumerate(zip(S.slaves, S.slave_master_red)):
                Kr[3 * k + 2, 3 * k + 2] += fg[3 * j] * d2[i, 0] + fg[3 * j + 1] * d2[i, 1]
        return fr, Kr

    def pieces(self, v, want_K=True):
        S = self.S
        u = S.expand(v)
        Eb, fb, Kb = S.mesh.assemble(u[:self.nl], want_K)
        Es, gs, Hs, info = S.string.evaluate(u, self.L0, want_K)
        fb_f = np.zeros(S.n_full); fb_f[:self.nl] = fb
        Kb_f = None
        if want_K:
            Kb_f = np.zeros((S.n_full, S.n_full)); Kb_f[:self.nl, :self.nl] = Kb
        J, d2 = self._J(v)
        fb_r, Kb_r = self._reduce(J, fb_f, Kb_f, d2)
        fs_r, Hs_r = self._reduce(J, gs, Hs if want_K else None, d2)
        G_r = J.T @ info["G"] if J is not None else info["G"][S.red_to_full]
        return dict(u=u, Eb=Eb, Es=Es, fb=fb_r, Kb=Kb_r, fs=fs_r, Ks=Hs_r, G=G_r,
                    info=info, J=J, d2=d2, fb_full=fb_f, Kb_full=Kb_f)

    def _limb_frequency(self):
        return limb_frequency(self.S)

    # ------------------------------------------------------------------ forces
    def _string_damping(self, p, vel):
        """Kelvin-Voigt string damping force (reduced) and its velocity Jacobian."""
        if p["info"]["fac"] < 1.0:          # slack string: no dash-pot either
            return np.zeros(self.n), 0.0, 0.0
        Ldot = float(p["G"] @ vel)
        return self.eta * Ldot * p["G"], Ldot, self.eta

    def residual(self, v, vel, acc, m_full, want_K=True):
        p = self.pieces(v, want_K)
        J, d2 = p["J"], p["d2"]
        M = self._reduce_mass(J, m_full)
        f_in = p["fb"] + p["fs"]
        fd_s, Ldot, eta = self._string_damping(p, vel)
        f_d = self.alpha * (p["Kb"] @ vel if p["Kb"] is not None else 0.0) + fd_s
        f_c = self._centripetal(v, vel, J, d2, m_full)
        R = M @ acc + f_c + f_d + f_in
        p.update(M=M, R=R, f_d=f_d, Ldot=Ldot, eta=eta)
        return p

    # ------------------------------------------------------------------ helpers
    def _consistent_acc(self, v, vel, m_full):
        p = self.residual(v, vel, np.zeros(self.n), m_full)
        F = self.F
        a = np.zeros(self.n)
        a[F] = -np.linalg.solve(p["M"][np.ix_(F, F)], p["R"][F])
        return a

    def _first_frequency(self, v, m_full):
        p = self.pieces(v)
        J, _ = self._J(v)
        M = self._reduce_mass(J, m_full)
        F = self.F
        K = (p["Kb"] + p["Ks"])[np.ix_(F, F)]
        lam = sla.eigh(K, M[np.ix_(F, F)], eigvals_only=True)
        lam = lam[lam > 1e-6]
        return float(np.sqrt(lam[0])) if len(lam) else self.omega0

    def _grip_force(self, p, vel):
        """Force of the hand on the bow along the shot direction (+ toward the
        target), both limbs: minus twice the x-reaction at the clamped root."""
        if p["J"] is not None:
            u_dot = p["J"] @ vel
        else:
            u_dot = np.zeros(self.S.n_full)
            u_dot[self.S.red_to_full] = vel
        reac = p["fb_full"][0] + self.alpha * (p["Kb_full"][0] @ u_dot)
        return -2.0 * reac

    # ------------------------------------------------------------------ main loop
    def run(self) -> ShotResult:
        S, F, ic = self.S, self.F, self.ic
        spec = self.spec
        m_att = self.m_full_bow.copy()
        m_att[self.nl] += self.m_arrow / 2
        v = self.drawn.v.copy()
        vel = np.zeros(self.n)
        acc = self._consistent_acc(v, vel, m_att)
        omega1 = self._first_frequency(v, m_att)
        T1 = 2 * np.pi / omega1
        dt_max = T1 / spec.steps_per_period
        dt_min = dt_max * 1e-6
        dt = dt_max / 4
        stroke = self.asm.draw_length - self.asm.brace_height
        tol = spec.tolerance * stroke
        attached = True
        m_full = m_att
        t = 0.0
        t_exit = None
        c_l = None
        x0_arrow = v[ic]
        t_end = spec.max_time_s
        warnings: List[str] = []

        rec = {k: [] for k in ("t", "xc", "vc", "ac", "apos", "avel", "Fs", "P",
                               "Ep", "Ekb", "Eka", "Ed")}
        E_diss = 0.0
        Pi_brace = self.braced.energy_limbs + self.braced.energy_string

        def record(p):
            M_bow = self._reduce_mass(p["J"], self.m_full_bow)
            Ekb = 2 * 0.5 * vel @ M_bow @ vel
            if attached:
                apos, avel = x0_arrow - v[ic], -vel[ic]
            else:
                apos = x0_arrow - x_exit + c_l * (t - t_exit)
                avel = c_l
            info = p["info"]
            T = info["T"] + (p["eta"] * p["Ldot"] if info["fac"] >= 1.0 else 0.0)
            rec["t"].append(t); rec["xc"].append(v[ic]); rec["vc"].append(vel[ic])
            rec["ac"].append(acc[ic]); rec["apos"].append(apos); rec["avel"].append(avel)
            rec["Fs"].append(T); rec["P"].append(self._grip_force(p, vel))
            rec["Ep"].append(2 * (p["Eb"] + p["Es"]) - Pi_brace)
            rec["Ekb"].append(Ekb); rec["Eka"].append(0.5 * self.m_arrow * avel ** 2)
            rec["Ed"].append(E_diss)
            track_stress(p)

        from .metrics import node_stresses, stress_ratios
        asm = self.asm
        smax = [np.zeros((asm.mesh.n_nodes, len(asm.node_sections[0].fibres)))]
        smax_post = [smax[0].copy()]

        class _U:                      # minimal state stand-in for node_stresses
            pass

        def track_stress(p):
            st = _U(); st.u = p["u"]
            r = stress_ratios(asm, node_stresses(asm, st))
            np.maximum(smax[0], r, out=smax[0])
            if not attached:
                np.maximum(smax_post[0], r, out=smax_post[0])

        snaps = []
        next_snap = [0.0]
        snap_dt = [None]

        def snapshot(p):
            if snap_dt[0] is None or t >= next_snap[0] - 1e-15:
                snaps.append({"t": t, "u": p["u"].copy(), "string": p["info"]["points"].copy(),
                              "attached": attached})
                if snap_dt[0] is not None:
                    next_snap[0] += snap_dt[0]

        p0 = self.residual(v, vel, acc, m_full)
        record(p0)
        snapshot(p0)
        # rough snapshot spacing until the exit time is known: ~quarter period
        snap_dt[0] = (T1 / 4) / (spec.snapshots / 2)
        next_snap[0] = snap_dt[0]

        n_steps = n_rej = 0
        x_exit = None
        f_d_prev = p0["f_d"]
        while True:
            if t_exit is not None and t >= spec.time_span_factor * t_exit - 1e-15:
                break
            if t >= t_end:
                warnings.append(f"Shot simulation stopped at max_time_s = {t_end} s "
                                "before the arrow left the string.")
                break
            if t_exit is not None:
                dt = min(dt, spec.time_span_factor * t_exit - t)
            dt = min(dt, dt_max)
            ok, out = self._step(v, vel, acc, dt, m_full)
            if not ok:
                n_rej += 1
                dt *= 0.5
                if dt < dt_min:
                    raise SolverError("shot simulation: time step underflow")
                continue
            v1, vel1, acc1, p1, err = out
            if err > 4 * tol and dt > 4 * dt_min:
                n_rej += 1
                dt *= max(0.2, 0.9 * (tol / err) ** (1 / 3))
                continue
            # arrow separation inside this step?
            if attached:
                g0 = -acc[ic] + self.F_clamp / self.m_arrow
                g1 = -acc1[ic] + self.F_clamp / self.m_arrow
                if g1 <= 0 < g0:
                    frac = g0 / (g0 - g1)
                    if frac < 0.98 and dt * frac > dt_min:
                        dt = dt * frac
                        continue                       # redo the step, landing on exit
                    # accept and separate
                    E_diss += 2 * 0.5 * dt * (vel @ f_d_prev + vel1 @ p1["f_d"])
                    v, vel, acc, t = v1, vel1, acc1, t + dt
                    attached = False
                    t_exit, c_l, x_exit = t, -vel[ic], v[ic]
                    m_full = self.m_full_bow
                    acc = self._consistent_acc(v, vel, m_full)
                    p1 = self.residual(v, vel, acc, m_full)
                    f_d_prev = p1["f_d"]
                    record(p1); snapshot(p1)
                    snap_dt[0] = spec.time_span_factor * t_exit / spec.snapshots
                    next_snap[0] = t + snap_dt[0]
                    n_steps += 1
                    continue
            E_diss += 2 * 0.5 * dt * (vel @ f_d_prev + vel1 @ p1["f_d"])
            v, vel, acc, t = v1, vel1, acc1, t + dt
            f_d_prev = p1["f_d"]
            record(p1); snapshot(p1)
            n_steps += 1
            # error-controlled step growth
            fac = 2.0 if err == 0 else min(2.0, max(0.5, 0.9 * (tol / err) ** (1 / 3)))
            dt = min(dt * fac, dt_max)

        arr = {k: np.asarray(x) for k, x in rec.items()}
        if t_exit is None:
            t_exit, c_l = float("nan"), float("nan")
        return ShotResult(
            t=arr["t"], xc=arr["xc"], vc=arr["vc"], ac=arr["ac"], arrow_pos=arr["apos"],
            arrow_vel=arr["avel"], string_force=arr["Fs"], grip_force=arr["P"],
            energy_potential=arr["Ep"], energy_kinetic_bow=arr["Ekb"],
            energy_kinetic_arrow=arr["Eka"], energy_dissipated=arr["Ed"],
            t_exit=t_exit, launch_velocity=c_l, omega0=self.omega0, omega1=omega1,
            stress_max=smax[0], stress_max_post_exit=smax_post[0],
            snapshots=snaps, n_steps=n_steps, n_rejected=n_rej, warnings=warnings)

    def _step(self, v_n, vel_n, acc_n, dt, m_full, max_iter=12):
        """One Newmark step; returns (ok, (v, vel, acc, pieces, error_estimate))."""
        F = self.F
        c_a = 1.0 / (BETA * dt * dt)
        c_v = GAMMA / (BETA * dt)
        v = v_n + dt * vel_n + dt * dt * 0.5 * acc_n          # average-acceleration predictor
        v = v.copy()
        for it in range(max_iter):
            acc = c_a * (v - v_n - dt * vel_n) - (0.5 / BETA - 1.0) * acc_n
            vel = vel_n + dt * ((1 - GAMMA) * acc_n + GAMMA * acc)
            p = self.residual(v, vel, acc, m_full)
            R = p["R"][F]
            C = self.alpha * p["Kb"]
            if p["eta"]:
                C = C + p["eta"] * np.outer(p["G"], p["G"])
            Keff = (c_a * p["M"] + c_v * C + p["Kb"] + p["Ks"])[np.ix_(F, F)]
            try:
                dv = -np.linalg.solve(Keff, R)
            except np.linalg.LinAlgError:
                return False, None
            if not np.all(np.isfinite(dv)):
                return False, None
            v[F] += dv
            if np.abs(dv).max() < 1e-11:
                acc = c_a * (v - v_n - dt * vel_n) - (0.5 / BETA - 1.0) * acc_n
                vel = vel_n + dt * ((1 - GAMMA) * acc_n + GAMMA * acc)
                p = self.residual(v, vel, acc, m_full)
                err = dt * dt * (BETA - 1.0 / 6.0) * np.abs(acc - acc_n)[F].max()
                return True, (v, vel, acc, p, abs(err))
        return False, None


def simulate_shot(asm: BowAssembly, statics: StaticSolver, braced: State, drawn: State) -> ShotResult:
    return DynamicSolver(asm, statics, braced, drawn).run()
