"""Static solver: bracing and force-draw curve.

Unknowns: all limb node DOFs ``q`` (the root node is clamped to the rigid
riser) plus ``x_C``, the string-centre position on the symmetry axis, and -
during bracing - the string rest length ``L0``.

Both phases are solved by path-following with Newton-Raphson.  A *path
parameter* ``p`` is either L0 (bracing) or x_C (drawing); the unknown vector
is ``z = [q, p]`` and equilibrium ``R(q, p) = 0`` is tracked with
pseudo-arc-length (Riks/Crisfield) continuation, so limit points and
snap-backs are followed instead of breaking the solver.

Bracing
-------
The string centre is held at the brace height ``B`` and the string starts
just taut (over-long, zero tension).  It is shortened along the equilibrium
path until the string leaves the centre vertically:

    lean = sin(angle of the first string segment) = 0

which (with positive tension) is exactly the free-string-centre equilibrium
of the braced bow.  The crossing is refined with an Illinois regula falsi.

Drawing
-------
L0 is fixed; x_C runs from B to the draw length D (displacement control).
Step lengths are capped so the curve is sampled at least ``steps`` times;
negative-stiffness regions (snapping recurves) pose no problem.  Draw force
F = dPi/dx_C and the *exact* curve stiffness dF/dx_C (static condensation of
the equilibrium tangent) are stored for every state.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Optional

import numpy as np
import scipy.linalg as sla

from .build import BowAssembly

STEP_TOL = 1e-11   # [m]/[rad] Newton increment regarded as converged


class SolverError(RuntimeError):
    pass


@dataclass
class State:
    xc: float
    u: np.ndarray                 # full DOF vector (limb + x_C)
    L0: float                     # half string rest length
    v: Optional[np.ndarray] = None  # reduced solver vector (masters + x_C)
    force: float = 0.0            # total draw force [N]
    stiffness: float = 0.0        # dF/dx [N/m]
    tension: float = 0.0          # string tension [N]
    energy_limbs: float = 0.0     # both limbs [J]
    energy_string: float = 0.0    # whole string [J]
    string_points: Optional[np.ndarray] = None   # half-string polyline incl. C
    contact_nodes: List[int] = field(default_factory=list)
    contact_kinds: List[str] = field(default_factory=list)
    stable: bool = True
    min_eig: float = np.nan
    iterations: int = 0


class StaticSolver:
    def __init__(self, asm: BowAssembly, tol: float = 1e-9, max_iter: int = 20):
        self.asm = asm
        self.mesh = asm.mesh
        self.string = asm.string
        self.nl = self.mesh.n_dofs              # full limb DOFs
        self.n_full = self.nl + 1               # + string centre
        # ---- rigid parts (siyah ears): slave nodes follow their master node
        # through an exact nonlinear rigid-body map -> no stiff modes at all.
        nn = self.mesh.n_nodes
        master = np.arange(nn)
        for j in range(1, nn):
            if asm.elem_rigid[j - 1]:
                master[j] = master[j - 1]
        self.master = master
        self.masters = np.array([j for j in range(nn) if master[j] == j])
        self.slaves = np.array([j for j in range(nn) if master[j] != j], dtype=int)
        pos = {k: i for i, k in enumerate(self.masters)}
        self.slave_master_red = np.array([pos[master[j]] for j in self.slaves], dtype=int)
        self.slave_d = (self.mesh.X0[self.slaves] - self.mesh.X0[master[self.slaves]]
                        if len(self.slaves) else np.zeros((0, 2)))
        nm = len(self.masters)
        self.n = 3 * nm + 1                     # reduced vector v = [masters..., x_C]
        self.ic = 3 * nm
        self.free = np.arange(3, 3 * nm)        # node 0 is clamped
        self.nf = len(self.free)
        self.red_to_full = np.concatenate([np.stack([3 * self.masters, 3 * self.masters + 1,
                                                     3 * self.masters + 2], 1).ravel(),
                                           [self.nl]])
        self.tol = tol
        self.max_iter = max_iter
        self.warnings: List[str] = []
        self.snaps: List[float] = []

    # ------------------------------------------------------------------ reduction
    def expand(self, v):
        """Reduced vector -> full DOF vector (limb + x_C)."""
        u = np.zeros(self.n_full)
        u[self.red_to_full] = v
        if len(self.slaves):
            km = self.slave_master_red
            th = v[3 * km + 2]
            c, s = np.cos(th), np.sin(th)
            d = self.slave_d
            Rd = np.stack([c * d[:, 0] - s * d[:, 1], s * d[:, 0] + c * d[:, 1]], 1)
            sj = self.slaves
            u[3 * sj] = v[3 * km] + Rd[:, 0] - d[:, 0]
            u[3 * sj + 1] = v[3 * km + 1] + Rd[:, 1] - d[:, 1]
            u[3 * sj + 2] = th
        return u

    def _jac(self, v):
        """J = du/dv (n_full x n) and the slave second-derivative vectors."""
        J = np.zeros((self.n_full, self.n))
        J[self.red_to_full, np.arange(self.n)] = 1.0
        d2 = None
        if len(self.slaves):
            km = self.slave_master_red
            th = v[3 * km + 2]
            c, s = np.cos(th), np.sin(th)
            d = self.slave_d
            dR = np.stack([-s * d[:, 0] - c * d[:, 1], c * d[:, 0] - s * d[:, 1]], 1)
            d2 = -np.stack([c * d[:, 0] - s * d[:, 1], s * d[:, 0] + c * d[:, 1]], 1)
            sj = self.slaves
            for i, (j, k) in enumerate(zip(sj, km)):
                J[3 * j, 3 * k] = 1.0
                J[3 * j + 1, 3 * k + 1] = 1.0
                J[3 * j, 3 * k + 2] = dR[i, 0]
                J[3 * j + 1, 3 * k + 2] = dR[i, 1]
                J[3 * j + 2, 3 * k + 2] = 1.0
        return J, d2

    def reduce_vec(self, v, f_full):
        if not len(self.slaves):
            return f_full[self.red_to_full]
        J, _ = self._jac(v)
        return J.T @ f_full

    # ------------------------------------------------------------------ assembly
    def system_full(self, u, L0, want_K=True):
        Eb, fb, Kb = self.mesh.assemble(u[:self.nl], want_K)
        Es, gs, Hs, info = self.string.evaluate(u, L0, want_K)
        f = gs.copy()
        f[:self.nl] += fb
        K = None
        if want_K:
            K = Hs.copy()
            K[:self.nl, :self.nl] += Kb
        return Eb, Es, f, K, info

    def system(self, v, L0, want_K=True):
        """Energies, reduced residual and reduced tangent for reduced vector v."""
        u = self.expand(v)
        Eb, Es, f, K, info = self.system_full(u, L0, want_K)
        info["u"] = u
        if not len(self.slaves):
            r = self.red_to_full
            return Eb, Es, f[r], (K[np.ix_(r, r)] if want_K else None), info
        J, d2 = self._jac(v)
        fr = J.T @ f
        Kr = None
        if want_K:
            Kr = J.T @ K @ J
            sj, km = self.slaves, self.slave_master_red
            for i, (j, k) in enumerate(zip(sj, km)):
                Kr[3 * k + 2, 3 * k + 2] += f[3 * j] * d2[i, 0] + f[3 * j + 1] * d2[i, 1]
        info["J"] = J
        return Eb, Es, fr, Kr, info

    def half_eval(self, v, cy, L0, want_K=True):
        """Extended evaluation used by the full (asymmetric) bow model.

        The string centre sits at (x_C, cy) instead of (x_C, 0).  As the
        string energy only depends on positions relative to C, this equals
        shifting every limb node by -cy for the string.  Returns reduced
        quantities over v_ext = [v, cy] (length n + 1), limb and string parts
        kept apart, plus the L0-derivatives the full model needs."""
        nl, nfu = self.nl, self.n_full
        u = self.expand(v)
        Eb, fb, Kb = self.mesh.assemble(u[:nl], want_K)
        us = u.copy()
        ny = np.arange(1, nl, 3)
        us[ny] -= cy
        Es, gs, Hs, info = self.string.evaluate(us, L0, want_K)
        ext = lambda g: np.append(g, -g[ny].sum())          # d/dcy = -sum over node y
        fb_e = np.zeros(nfu + 1); fb_e[:nl] = fb
        gs_e = ext(gs)
        G_e = ext(info["G"])
        dg_e = ext(self.string.dgrad_dL0(us, L0, info))
        Kb_e = Hs_e = None
        if want_K:
            Kb_e = np.zeros((nfu + 1, nfu + 1)); Kb_e[:nl, :nl] = Kb
            Hs_e = np.zeros((nfu + 1, nfu + 1)); Hs_e[:nfu, :nfu] = Hs
            col = -Hs[:, ny].sum(1)
            Hs_e[:nfu, nfu] = col; Hs_e[nfu, :nfu] = col
            Hs_e[nfu, nfu] = Hs[np.ix_(ny, ny)].sum()
        # reduction: J_ext = blockdiag(J, 1)
        if len(self.slaves):
            J, d2 = self._jac(v)
            Je = np.zeros((nfu + 1, self.n + 1)); Je[:nfu, :self.n] = J; Je[nfu, self.n] = 1.0
        else:
            J = d2 = Je = None
        r = np.append(self.red_to_full, nfu)

        def red_vec(g):
            return g[r] if Je is None else Je.T @ g

        def red_mat(H, g):
            if H is None:
                return None
            if Je is None:
                return H[np.ix_(r, r)]
            Hr = Je.T @ H @ Je
            for i, (j, k) in enumerate(zip(self.slaves, self.slave_master_red)):
                Hr[3 * k + 2, 3 * k + 2] += g[3 * j] * d2[i, 0] + g[3 * j + 1] * d2[i, 1]
            return Hr

        fac, EA, L = info["fac"], self.string.EA, info["L"]
        return {"Eb": Eb, "Es": Es,
                "fb": red_vec(fb_e), "fs": red_vec(gs_e),
                "Kb": red_mat(Kb_e, fb_e), "Ks": red_mat(Hs_e, gs_e),
                "G": red_vec(G_e), "dg": red_vec(dg_e),
                "dE": -0.5 * fac * EA * (L * L / (L0 * L0) - 1.0),     # dEs/dL0
                "d2E": fac * EA * L * L / L0 ** 3,                      # d2Es/dL0^2
                "info": info, "u": u, "J": J, "d2": d2, "fb_full": fb,
                "Kb_root": Kb[:3] if want_K else None}

    def _tol(self, info):
        return self.tol * max(1.0, abs(info["T"]))

    # ------------------------------------------------------------------ z <-> (u, L0)
    def _unpack(self, z, param, fixed):
        """fixed = L0 when drawing (param 'xc'), x_C when bracing (param 'L0')."""
        u = np.zeros(self.n)
        u[self.free] = z[:self.nf]
        if param == "xc":
            u[self.ic] = z[self.nf]
            return u, fixed
        u[self.ic] = fixed
        return u, z[self.nf]

    def _dR_dp(self, u, L0, K, info, param):
        if param == "xc":
            return K[self.free, self.ic]
        g = self.string.dgrad_dL0(info["u"], L0, info)
        return (info["J"].T @ g if "J" in info else g[self.red_to_full])[self.free]

    def _residual(self, z, t, z_ref, target, param, fixed, want_K=True):
        u, L0 = self._unpack(z, param, fixed)
        if L0 <= 0:
            raise SolverError("non-physical string length")
        Eb, Es, f, K, info = self.system(u, L0, want_K)
        r = np.concatenate([f[self.free], [t @ (z - z_ref) - target]])
        return r, u, L0, K, info

    def _check_physical(self, z, info, param):
        """Reject converged-but-absurd states (wandering onto non-physical
        branches): string strain beyond 5 % or a string centre far outside
        the [0, 2 D] window."""
        strain = info["L"] / (z[-1] if param == "L0" else self._L0_fixed) - 1.0
        if strain > 0.05:
            raise SolverError(f"non-physical state (string strain {strain*100:.1f} %)")
        xc = info["points"][0, 0]
        if not (-0.5 * self.asm.draw_length < xc < 2.0 * self.asm.draw_length):
            raise SolverError("non-physical state (string centre out of range)")

    def _corrector(self, z_pred, t, z_ref, param, fixed):
        """Newton on [R(q, p) = 0,  t.(z - z_ref) = t.(z_pred - z_ref)].

        Contact switches (string touching/leaving a bridge or the belly) make
        the tangent discontinuous; the residual-based backtracking and the
        best-iterate fallback keep Newton from chattering between active sets.
        """
        nf = self.nf
        z = z_pred.copy()
        target = t @ (z_pred - z_ref)
        r, u, L0, K, info = self._residual(z, t, z_ref, target, param, fixed)
        rn = np.linalg.norm(r)
        best = (rn, z, info)
        active = tuple(info["path"])
        switches = 0
        for it in range(self.max_iter):
            if np.linalg.norm(r[:nf]) < self._tol(info) and abs(r[nf]) < 1e-12:
                self._check_physical(z, info, param)
                return z, it
            J = np.empty((nf + 1, nf + 1))
            J[:nf, :nf] = K[np.ix_(self.free, self.free)]
            J[:nf, nf] = self._dR_dp(u, L0, K, info, param)
            J[nf, :] = t
            try:
                dz = -np.linalg.solve(J, r)
            except np.linalg.LinAlgError:
                raise SolverError("singular continuation system") from None
            if not np.all(np.isfinite(dz)):
                raise SolverError("non-finite Newton step")
            if np.abs(dz).max() < STEP_TOL:
                self._check_physical(z, info, param)
                return z + dz, it
            alpha = 1.0
            while True:
                zt = z + alpha * dz
                rt, ut, Lt, Kt, it_info = self._residual(zt, t, z_ref, target, param, fixed)
                rtn = np.linalg.norm(rt)
                if rtn < rn or alpha < 0.1 or it < 2:
                    break
                alpha *= 0.5
            z, r, rn, u, L0, K, info = zt, rt, rtn, ut, Lt, Kt, it_info
            if tuple(info["path"]) != active:
                active = tuple(info["path"])
                switches += 1
                if switches > 4:
                    # string contact set keeps flipping: let the caller cut the step
                    break
            if rn < best[0]:
                best = (rn, z, info)
        rn_best, z_best, info_best = best
        if rn_best < 1e-7 * max(1.0, abs(info_best["T"])):
            self._check_physical(z_best, info_best, param)
            return z_best, self.max_iter
        raise SolverError("corrector did not converge")

    def _minimize(self, z, param, fixed, max_iter=1000, max_step=0.02):
        """Energy-minimising modified Newton at a fixed path parameter (used to
        jump to the post-snap equilibrium when the path folds)."""
        z = z.copy()
        nf = self.nf
        for it in range(max_iter):
            u, L0 = self._unpack(z, param, fixed)
            Eb, Es, f, K, info = self.system(u, L0)
            r = f[self.free]
            if np.linalg.norm(r) < self._tol(info):
                return z
            Kff = K[np.ix_(self.free, self.free)]
            shift = 0.0
            scale = np.abs(np.diag(Kff)).max()
            while True:
                try:
                    cf = sla.cho_factor(Kff + shift * np.eye(nf))
                    break
                except (np.linalg.LinAlgError, sla.LinAlgError):
                    shift = max(2 * shift, 1e-8 * scale)
            dq = -sla.cho_solve(cf, r)
            big = np.abs(dq).max()
            if big > max_step:
                dq *= max_step / big
            if np.abs(dq).max() < STEP_TOL and shift == 0.0:
                z[:nf] += dq
                return z
            E0 = Eb + Es
            slope = float(r @ dq)
            alpha = 1.0
            while alpha > 1e-8:
                zt = z.copy(); zt[:nf] += alpha * dq
                ut, Lt = self._unpack(zt, param, fixed)
                Ebt, Est, _, _, _ = self.system(ut, Lt, want_K=False)
                if Ebt + Est <= E0 + 1e-4 * alpha * slope + 1e-13 * abs(E0):
                    break
                alpha *= 0.5
            z = zt
        raise SolverError("energy minimisation did not converge")

    def _tangent(self, z, param, fixed, t_prev=None, direction=-1.0):
        u, L0 = self._unpack(z, param, fixed)
        Eb, Es, f, K, info = self.system(u, L0)
        dR = self._dR_dp(u, L0, K, info, param)
        try:
            tu = -np.linalg.solve(K[np.ix_(self.free, self.free)], dR)
            t = np.concatenate([tu, [1.0]])
        except np.linalg.LinAlgError:
            t = np.zeros(self.nf + 1); t[-1] = 1.0
        if not np.all(np.isfinite(t)):
            t = np.zeros(self.nf + 1); t[-1] = 1.0
        t /= np.linalg.norm(t)
        if t_prev is None:
            if np.sign(t[-1]) != np.sign(direction):
                t = -t
        elif t @ t_prev < 0:
            t = -t
        return t

    def _continue(self, z, param, fixed, g: Callable, direction: float, ds: float,
                  max_dp: float = np.inf, on_step: Callable | None = None,
                  max_steps: int = 2000):
        """Follow the equilibrium path from z until g(z) changes sign from
        negative to >= 0.  Returns (z_end, n_limit_points)."""
        scale = abs(ds)
        ds_max = 40 * scale     # Newton converges in ~2 iterations: let steps grow
        self._L0_fixed = fixed if param == "xc" else None
        t = self._tangent(z, param, fixed, direction=direction)
        gz = g(z)
        limit_points = 0
        p_hist = []
        for _ in range(max_steps):
            p_hist.append(z[-1])
            stalled = (len(p_hist) > 25 and
                       abs(p_hist[-1] - p_hist[-26]) < 1e-3 * (max_dp if np.isfinite(max_dp) else scale))
            # cap the change of the path parameter per step
            if abs(t[-1]) > 0 and np.isfinite(max_dp):
                ds_eff = min(ds, max_dp / abs(t[-1]))
            else:
                ds_eff = ds
            snapped = False
            while True:
                if stalled:
                    ds_eff = 0.0
                try:
                    if stalled:
                        raise SolverError("stalled")
                    z_new, its = self._corrector(z + ds_eff * t, t, z, param, fixed)
                    break
                except SolverError:
                    ds_eff *= 0.5
                    ds = min(ds, ds_eff)
                    if ds_eff < 1e-6 * scale or stalled:
                        # the static path folds here (e.g. the string leaving a
                        # bridge lets an ear snap over): jump to the neighbouring
                        # equilibrium by energy minimisation at a slightly
                        # advanced path parameter
                        z_try = z.copy()
                        z_try[-1] += direction * 1e-3 * scale
                        z_new = self._minimize(z_try, param, fixed)
                        its, snapped = 5, True
                        ds = scale
                        p_hist.clear()
                        self.snaps.append(float(z_new[-1]))
                        break
            g_new = g(z_new)
            if g_new >= 0 > gz or abs(g_new) < 1e-11:
                return self._refine_crossing(z, gz, z_new, g_new, ds_eff, t, param, fixed, g), limit_points
            if snapped:
                t_new = self._tangent(z_new, param, fixed, direction=direction)
            else:
                t_new = self._tangent(z_new, param, fixed, t_prev=t)
            if not snapped and np.sign(t_new[-1]) != np.sign(t[-1]):
                limit_points += 1
            z, gz, t = z_new, g_new, t_new
            if on_step is not None:
                on_step(z)
            if its <= 3:
                ds = min(1.6 * ds, ds_max)
            elif its > 8:
                ds *= 0.6
        raise SolverError("path following did not reach its target")

    def _refine_crossing(self, z_lo, g_lo, z_hi, g_hi, s_hi, t, param, fixed, g):
        """Illinois regula falsi on the step length along tangent t from z_lo."""
        a_s, ga, b_s, gb = 0.0, g_lo, s_hi, g_hi
        z_best, g_best = z_hi, g_hi
        side = 0
        for _ in range(100):
            if abs(g_best) < 1e-11 or abs(b_s - a_s) < 1e-15:
                break
            c_s = b_s - gb * (b_s - a_s) / (gb - ga)
            zc, _ = self._corrector(z_lo + c_s * t, t, z_lo, param, fixed)
            gc = g(zc)
            if gc * gb < 0:
                a_s, ga = b_s, gb
                if side == -1:
                    gb *= 0.5
                side = -1
            else:
                if side == 1:
                    ga *= 0.5
                side = 1
            b_s, gb = c_s, gc
            z_best, g_best = zc, gc
        return z_best

    # ------------------------------------------------------------------ helpers
    def _lean(self, u, info):
        """h = sin(lean of the first string segment) (0 = vertical)."""
        pts = info["points"]
        d = pts[1] - pts[0]
        return d[0] / np.hypot(*d)

    def lean(self, v, L0):
        u = self.expand(v)
        info = self.string.evaluate(u, L0, want_K=False)[3]
        return self._lean(u, info)

    def make_state(self, u, L0):
        Eb, Es, f, K, info = self.system(u, L0)
        fr, ic = self.free, self.ic
        Kff = K[np.ix_(fr, fr)]
        try:
            cf = sla.cho_factor(Kff)
            stable = True
            kfc = sla.cho_solve(cf, K[fr, ic])
            min_eig = np.nan
        except (np.linalg.LinAlgError, sla.LinAlgError):
            stable = False
            kfc = np.linalg.lstsq(Kff, K[fr, ic], rcond=None)[0]
            min_eig = float(sla.eigvalsh(Kff, subset_by_index=[0, 0])[0])
        stiff = K[ic, ic] - K[ic, fr] @ kfc
        path = info["path"]
        return State(xc=u[ic], u=info["u"].copy(), v=u.copy(), L0=L0, force=2 * f[ic], stiffness=2 * stiff,
                     tension=info["T"], energy_limbs=2 * Eb, energy_string=2 * Es,
                     string_points=info["points"].copy(),
                     contact_nodes=[int(self.string.node[c]) for c in path[:-1]],
                     contact_kinds=[self.string.cands[c].kind for c in path[:-1]],
                     stable=stable, min_eig=min_eig)

    # ------------------------------------------------------------------ drivers
    def unbraced(self) -> State:
        v = np.zeros(self.n)
        v[self.ic] = self.asm.brace_height
        u = self.expand(v)
        L = self.string.length(u)
        return State(xc=v[self.ic], u=u, v=v, L0=L, string_points=None)

    def brace(self) -> State:
        B = self.asm.brace_height
        u = np.zeros(self.n)
        u[self.ic] = B
        P, _, _ = self.string.points(self.expand(u))
        if P[:, 0].max() >= B:
            raise SolverError(
                f"brace height {B*1e3:.1f} mm is not beyond the unbraced limb "
                f"(furthest belly point at x = {P[:, 0].max()*1e3:.1f} mm); increase it")
        L_taut = self.string.length(self.expand(u))
        z0 = np.concatenate([u[self.free], [L_taut]])

        def g(z):
            uu, L0 = self._unpack(z, "L0", B)
            return self.lean(uu, L0)

        z, limit_points = self._continue(z0, "L0", B, g, direction=-1.0, ds=0.004 * L_taut)
        if self.snaps:
            self.warnings.append("Bracing path folds (snap-through) - the limbs jump while being braced.")
            self.snaps = []
        u, L0 = self._unpack(z, "L0", B)
        if limit_points:
            self.warnings.append(
                f"Bracing path passes {limit_points} limit point(s) (snap-through): the limbs "
                "turn over while being braced; check the braced shape.")
        st = self.make_state(u, L0)
        if st.tension <= 0:
            raise SolverError("braced string has no tension - geometry cannot be braced")
        # braced-equilibrium stability: string centre free -> full Hessian must be PD
        Eb, Es, f, K, info = self.system(u, L0)
        idx = np.concatenate([self.free, [self.ic]])
        lam = float(sla.eigvalsh(K[np.ix_(idx, idx)], subset_by_index=[0, 0])[0])
        st.min_eig = lam
        st.stable = lam > 0
        if not st.stable:
            self.warnings.append(
                "Braced equilibrium is UNSTABLE (negative tangent eigenvalue): the limbs "
                "may flip/turn over when braced.")
        return st

    def draw(self, braced: State, n_steps: int | None = None) -> List[State]:
        D = self.asm.draw_length
        B = braced.xc
        n_steps = n_steps or self.asm.model.draw.steps
        L0 = braced.L0
        z0 = np.concatenate([braced.v[self.free], [B]])
        dx = (D - B) / n_steps
        states = [braced]

        def record(z):
            u, _ = self._unpack(z, "xc", L0)
            states.append(self.make_state(u, L0))

        z, limit_points = self._continue(
            z0, "xc", L0, lambda z: z[-1] - D, direction=+1.0, ds=dx,
            max_dp=dx, on_step=record)
        record(z)
        if limit_points:
            self.warnings.append(
                f"Force-draw path has {limit_points} snap-back/limit point(s).")
        if self.snaps:
            self.warnings.append(
                "Static path folds (snap-through) during the draw at x = " +
                ", ".join(f"{x*1e3:.1f}" for x in self.snaps) + " mm "
                "(e.g. string leaving a bridge); the bow jumps dynamically there.")
        unstable = [s.xc for s in states[1:] if not s.stable]
        if unstable:
            self.warnings.append(
                f"Limb equilibrium unstable (string centre held) between draw "
                f"{min(unstable)*1e3:.0f} and {max(unstable)*1e3:.0f} mm.")
        return states
