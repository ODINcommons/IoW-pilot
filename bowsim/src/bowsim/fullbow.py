"""Full (asymmetric) bow: upper and lower limb, off-centre grip, nocking point
off the pivot line.

Model
-----
Each limb is a half-bow system of its own (the lower one in a mirrored
frame, so it looks like an upper limb), with its own clamped root, mesh and
string half.  The two halves meet at the nocking point N = (x_N, y_N), the
only coupling.  The string energy of a half depends only on positions
relative to N, so a half with N off the axis is the symmetric half with
every limb node shifted by -y_N (``StaticSolver.half_eval``).

The nocking point is described in polar coordinates about the grip pivot,
N = r (cos phi, sin phi):  r is the draw (pivot -> nock distance) and phi
the angle of the arrow line in the bow frame.  The bow hand is a pivot: it
transmits no moment, so the draw force acts along the pivot line and phi is
free while drawing (the bow rotates in the hand until dPi/dphi = 0).

Unknowns  w = [upper limb, lower limb, r, phi, sigma]  plus the total string
rest length L0, split L0_u = sigma L0 and L0_l = (1 - sigma) L0.

Bracing:  N is held at (B, h) (brace height, nock height) and the string is
shortened with sigma free - the string slides through the nock, so both
halves carry the same tension - until the string is straight through N.  N
is then a free equilibrium point; the nocking point is "tied on" (sigma
fixed).

Drawing:  r runs from the braced |N| to the draw length D with phi free;
draw force F = dPi/dr and the exact stiffness dF/dr by static condensation.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
import scipy.linalg as sla

from .build import BowAssembly, build
from .model import BowModel
from .statics import StaticSolver, State, SolverError

MM = 1e-3


def build_halves(model: BowModel):
    """Upper and lower limb assemblies of an asymmetric model."""
    a = model.asymmetry
    d = model.model_dump(mode="json")
    d["asymmetry"] = None
    L = d["riser"]["length_mm"]
    g = a.grip_offset_mm
    if not (abs(g) < 0.5 * L):
        raise ValueError("grip_offset_mm must lie within the riser")
    up = copy.deepcopy(d)
    up["riser"]["length_mm"] = L - 2 * g
    lo = copy.deepcopy(d)
    lo["riser"]["length_mm"] = L + 2 * g
    for k, v in a.lower_limb.items():
        if k not in lo["limb"]:
            raise ValueError(f"asymmetry.lower_limb: unknown limb field {k!r}")
        lo["limb"][k] = v
    asm_u = build(BowModel.model_validate(up))
    asm_l = build(BowModel.model_validate(lo))
    asm_u.model = model        # keep the full model for reporting
    asm_l.model = model
    return asm_u, asm_l


@dataclass
class FullState(State):
    phi: float = 0.0                 # angle of the arrow line in the bow frame [rad]
    x_nock: float = 0.0
    y_nock: float = 0.0
    sigma: float = 0.5
    u_lower: Optional[np.ndarray] = None
    tension_upper: float = 0.0
    tension_lower: float = 0.0
    contact_nodes_lower: List[int] = field(default_factory=list)


class FullBowSolver(StaticSolver):
    """Path-following statics of the full bow (re-uses the continuation,
    corrector and snap handling of :class:`StaticSolver`)."""

    def __init__(self, asm_u: BowAssembly, asm_l: BowAssembly, nock_height: float,
                 tol: float = 1e-9, max_iter: int = 20):
        self.asm = asm_u
        self.asm_l = asm_l
        self.halves = [StaticSolver(asm_u, tol, max_iter), StaticSolver(asm_l, tol, max_iter)]
        self.sign = (1.0, -1.0)
        self.h = nock_height
        self.tol, self.max_iter = tol, max_iter
        self.warnings: List[str] = []
        self.snaps: List[float] = []
        nu, nl_ = self.halves[0].ic, self.halves[1].ic        # 3 * masters per half
        self.nm3 = (nu, nl_)
        self.off = (0, nu)
        self.ir, self.iphi, self.isig = nu + nl_, nu + nl_ + 1, nu + nl_ + 2
        self.n = nu + nl_ + 3
        self.ic = self.ir
        self.limb_free = np.concatenate([np.arange(3, nu), nu + np.arange(3, nl_)])
        self._w_fixed = np.zeros(self.n)
        self._phase("brace")

    # ------------------------------------------------------------------ phases
    def _phase(self, which):
        extra = self.isig if which == "brace" else self.iphi
        self.free = np.concatenate([self.limb_free, [extra]])
        self.nf = len(self.free)

    def _unpack(self, z, param, fixed):
        w = self._w_fixed.copy()
        w[self.free] = z[:self.nf]
        if param == "xc":
            w[self.ir] = z[self.nf]
            return w, fixed
        return w, z[self.nf]

    # ------------------------------------------------------------------ system
    def split(self, w):
        return [np.append(w[o:o + m], 0.0) for o, m in zip(self.off, self.nm3)]

    def nock(self, w):
        r, ph = w[self.ir], w[self.iphi]
        return r * np.cos(ph), r * np.sin(ph)

    def system(self, w, L0, want_K=True):
        n, ir, ip, isg = self.n, self.ir, self.iphi, self.isig
        r, ph, sig = w[ir], w[ip], w[isg]
        c, s = np.cos(ph), np.sin(ph)
        x, y = r * c, r * s
        f = np.zeros(n)
        K = np.zeros((n, n)) if want_K else None
        dfdL0 = np.zeros(n)
        fxy = np.zeros(2); Kxy = np.zeros((2, 2)); Kwxy = np.zeros((n, 2))
        Ksig_xy = np.zeros(2); dfdL0_xy = np.zeros(2)
        Eb = Es = 0.0
        evals = []
        for hlf, S in enumerate(self.halves):
            sg = self.sign[hlf]
            frac = sig if hlf == 0 else 1.0 - sig          # L0_h / L0
            dL = L0 if hlf == 0 else -L0                    # dL0_h / dsigma
            L0h = frac * L0
            if L0h <= 0:
                raise SolverError("non-physical string split")
            o, m = self.off[hlf], self.nm3[hlf]
            v = np.append(w[o:o + m], x)
            e = S.half_eval(v, sg * y, L0h, want_K)
            evals.append(e)
            Eb += e["Eb"]; Es += e["Es"]
            ft = e["fb"] + e["fs"]                          # [masters, x_C, cy]
            sl = slice(o, o + m)
            f[sl] = ft[:m]
            fxy += (ft[m], sg * ft[m + 1])
            f[isg] += dL * e["dE"]
            dg = e["dg"]
            dfdL0[sl] = frac * dg[:m]
            dfdL0_xy += frac * np.array([dg[m], sg * dg[m + 1]])
            dfdL0[isg] += (1 if hlf == 0 else -1) * e["dE"] + dL * frac * e["d2E"]
            if want_K:
                Kt = e["Kb"] + e["Ks"]
                K[sl, sl] = Kt[:m, :m]
                Kwxy[sl, 0] = Kt[:m, m]
                Kwxy[sl, 1] = sg * Kt[:m, m + 1]
                Kxy += np.array([[Kt[m, m], sg * Kt[m, m + 1]],
                                 [sg * Kt[m + 1, m], Kt[m + 1, m + 1]]])
                K[isg, sl] = K[sl, isg] = dL * dg[:m]
                Ksig_xy += dL * np.array([dg[m], sg * dg[m + 1]])
                K[isg, isg] += dL * dL * e["d2E"]
        P = np.array([[c, -r * s], [s, r * c]])                 # d(x, y)/d(r, phi)
        f[[ir, ip]] = P.T @ fxy
        dfdL0[[ir, ip]] = P.T @ dfdL0_xy
        if want_K:
            Kw = Kwxy @ P
            K[:, [ir, ip]] = Kw
            K[[ir, ip], :] = Kw.T
            gx, gy = fxy
            Krp = P.T @ Kxy @ P + np.array([[0.0, -gx * s + gy * c],
                                            [-gx * s + gy * c, -r * (gx * c + gy * s)]])
            K[np.ix_([ir, ip], [ir, ip])] = Krp
            ks = Ksig_xy @ P
            K[isg, [ir, ip]] = ks
            K[[ir, ip], isg] = ks
        iu, il = evals[0]["info"], evals[1]["info"]
        info = {"T": max(iu["T"], il["T"]), "L": iu["L"] + il["L"],
                "path": (tuple(iu["path"]), tuple(il["path"])),
                "halves": evals, "dfdL0": dfdL0, "x": x, "y": y, "L0": L0, "sigma": sig}
        return Eb, Es, f, K, info

    # ------------------------------------------------------------------ continuation hooks
    def _dR_dp(self, w, L0, K, info, param):
        if param == "xc":
            return K[self.free, self.ir]
        return info["dfdL0"][self.free]

    def _check_physical(self, z, info, param):
        L0 = info["L0"]
        for hlf, e in enumerate(info["halves"]):
            L0h = (info["sigma"] if hlf == 0 else 1 - info["sigma"]) * L0
            if e["info"]["L"] / L0h - 1.0 > 0.05:
                raise SolverError("non-physical state (string strain above 5 %)")
        D = self.asm.draw_length
        if not (-0.5 * D < info["x"] < 2.0 * D) or abs(info["y"]) > 0.5 * D:
            raise SolverError("non-physical state (nocking point out of range)")

    def lean(self, w, L0):
        """Mean x-direction of the string leaving N (0 = straight string)."""
        _, _, _, _, info = self.system(w, L0, want_K=False)
        out = 0.0
        for e in info["halves"]:
            p = e["info"]["points"]
            d = p[1] - p[0]
            out += 0.5 * d[0] / np.hypot(*d)
        return out

    # ------------------------------------------------------------------ states
    def string_polyline(self, info):
        """Whole string in the bow frame: lower nock -> N -> upper nock."""
        x, y = info["x"], info["y"]
        pu = info["halves"][0]["info"]["points"].copy()
        pl = info["halves"][1]["info"]["points"].copy()
        pu[:, 1] += y                              # half frame -> bow frame
        pl[:, 1] = -(pl[:, 1] - y)                 # mirrored lower half (cy = -y)
        return np.vstack([pl[::-1], pu[1:]])

    def make_state(self, w, L0):
        Eb, Es, f, K, info = self.system(w, L0)
        fr, ir = self.free, self.ir
        draw_free = np.concatenate([self.limb_free, [self.iphi]])
        Kff = K[np.ix_(draw_free, draw_free)]
        try:
            cf = sla.cho_factor(Kff)
            kfc = sla.cho_solve(cf, K[draw_free, ir])
            stable, min_eig = True, np.nan
        except (np.linalg.LinAlgError, sla.LinAlgError):
            kfc = np.linalg.lstsq(Kff, K[draw_free, ir], rcond=None)[0]
            stable = False
            min_eig = float(sla.eigvalsh(Kff, subset_by_index=[0, 0])[0])
        eu, el = info["halves"]
        Su, Sl = self.halves
        return FullState(
            xc=float(w[ir]), u=eu["u"].copy(), v=w.copy(), L0=L0, force=float(f[ir]),
            stiffness=float(K[ir, ir] - K[ir, draw_free] @ kfc),
            tension=max(eu["info"]["T"], el["info"]["T"]),
            energy_limbs=Eb, energy_string=Es, string_points=self.string_polyline(info),
            contact_nodes=[int(Su.string.node[c]) for c in eu["info"]["path"][:-1]],
            contact_kinds=[Su.string.cands[c].kind for c in eu["info"]["path"][:-1]],
            stable=stable, min_eig=min_eig,
            phi=float(w[self.iphi]), x_nock=info["x"], y_nock=info["y"],
            sigma=float(w[self.isig]), u_lower=el["u"].copy(),
            tension_upper=eu["info"]["T"], tension_lower=el["info"]["T"],
            contact_nodes_lower=[int(Sl.string.node[c]) for c in el["info"]["path"][:-1]])

    # ------------------------------------------------------------------ drivers
    def unbraced(self) -> FullState:
        w = np.zeros(self.n)
        B = self.asm.brace_height
        w[self.ir], w[self.iphi] = np.hypot(B, self.h), np.arctan2(self.h, B)
        lens = []
        for hlf, S in enumerate(self.halves):
            v = np.append(np.zeros(self.nm3[hlf]), B)
            lens.append(S.half_eval(v, self.sign[hlf] * self.h, 1.0, want_K=False)["info"]["L"])
        w[self.isig] = lens[0] / sum(lens)
        return FullState(xc=float(w[self.ir]), u=np.zeros(self.halves[0].n_full), v=w,
                         L0=sum(lens), u_lower=np.zeros(self.halves[1].n_full),
                         phi=float(w[self.iphi]), x_nock=B, y_nock=self.h, sigma=float(w[self.isig]))

    def brace(self) -> FullState:
        B = self.asm.brace_height
        for hlf, S in enumerate(self.halves):
            v = np.zeros(S.n); v[S.ic] = B
            P, _, _ = S.string.points(S.expand(v))
            if P[:, 0].max() >= B:
                raise SolverError(
                    f"brace height {B*1e3:.1f} mm is not beyond the unbraced "
                    f"{'upper' if hlf == 0 else 'lower'} limb (furthest belly point at "
                    f"x = {P[:, 0].max()*1e3:.1f} mm); increase it")
        st0 = self.unbraced()
        self._w_fixed = st0.v.copy()
        self._phase("brace")
        z0 = np.concatenate([st0.v[self.free], [st0.L0]])

        def g(z):
            w, L0 = self._unpack(z, "L0", None)
            return self.lean(w, L0)

        z, limit_points = self._continue(z0, "L0", None, g, direction=-1.0, ds=0.002 * st0.L0)
        if self.snaps:
            self.warnings.append("Bracing path folds (snap-through) - the limbs jump while being braced.")
            self.snaps = []
        if limit_points:
            self.warnings.append(f"Bracing path passes {limit_points} limit point(s) (snap-through).")
        w, L0 = self._unpack(z, "L0", None)
        st = self.make_state(w, L0)
        if st.tension <= 0:
            raise SolverError("braced string has no tension - geometry cannot be braced")
        # stability with the nocking point free (sigma now fixed)
        _, _, _, K, _ = self.system(w, L0)
        idx = np.concatenate([self.limb_free, [self.ir, self.iphi]])
        lam = float(sla.eigvalsh(K[np.ix_(idx, idx)], subset_by_index=[0, 0])[0])
        st.min_eig, st.stable = lam, lam > 0
        if not st.stable:
            self.warnings.append("Braced equilibrium is UNSTABLE (negative tangent eigenvalue).")
        return st

    def draw(self, braced: FullState, n_steps: int | None = None) -> List[FullState]:
        D = self.asm.draw_length
        rB = braced.xc
        if D <= rB:
            raise SolverError("draw length must exceed the braced nock distance")
        n_steps = n_steps or self.asm.model.draw.steps
        L0 = braced.L0
        self._w_fixed = braced.v.copy()
        self._phase("draw")
        z0 = np.concatenate([braced.v[self.free], [rB]])
        dx = (D - rB) / n_steps
        states = [braced]

        def record(z):
            w, _ = self._unpack(z, "xc", L0)
            states.append(self.make_state(w, L0))

        z, limit_points = self._continue(z0, "xc", L0, lambda z: z[-1] - D, direction=+1.0,
                                         ds=dx, max_dp=dx, on_step=record)
        record(z)
        if limit_points:
            self.warnings.append(f"Force-draw path has {limit_points} snap-back/limit point(s).")
        if self.snaps:
            self.warnings.append("Static path folds (snap-through) during the draw.")
            self.snaps = []
        return states


# ====================================================================== dynamics
class FullBowDynamics:
    """Newmark-beta shot of the full bow (same integrator, damping, arrow
    separation and error control as :class:`bowsim.dynamics.DynamicSolver`).

    Unknowns: both limbs plus the nocking point (x_N, y_N).  The riser is held
    rigidly at the grip; the hand force (both components) and the hand torque
    about the pivot are recorded.  The arrow is a rigid shaft on the rest: at
    the nock it has its full mass along the arrow line and a third of it
    across (a shaft pivoting about a point near its far end)."""

    def __init__(self, solver: FullBowSolver, braced: FullState, drawn: FullState):
        from .dynamics import limb_mass_vector, limb_frequency
        self.F = solver
        self.braced, self.drawn = braced, drawn
        m = solver.asm.model
        self.model = m
        self.spec = m.dynamics
        Su, Sl = solver.halves
        nu, nl_ = solver.nm3
        self.off = (0, nu)
        self.ix, self.iy = nu + nl_, nu + nl_ + 1
        self.n = nu + nl_ + 2
        self.free = np.concatenate([solver.limb_free, [self.ix, self.iy]])
        self.L0 = drawn.L0
        self.L0h = (drawn.sigma * self.L0, (1 - drawn.sigma) * self.L0)
        asm = solver.asm
        self.m_string = asm.string_linear_density * self.L0
        tipm = self.m_string / 3 + m.string.tip_mass_g * 1e-3
        self.mf = [limb_mass_vector(S, tipm) for S in solver.halves]
        self.m_nock = self.m_string / 3 + m.string.serving_mass_g * 1e-3
        self.m_arrow = m.arrow.mass_g * 1e-3
        self.F_clamp = m.arrow.nock_clamp_N
        zs = m.string.damping_ratio if m.string.damping_ratio is not None else \
            asm.string_material.damping_ratio
        self.eta = [2 * zs * np.sqrt(asm.string_EA / L0h * self.m_string / 2) for L0h in self.L0h]
        self.omega0 = [limb_frequency(S) for S in solver.halves]
        self.alpha = [2 * self.spec.limb_damping_ratio / w0 for w0 in self.omega0]
        xN, yN = drawn.x_nock, drawn.y_nock
        self.e_a = np.array([xN, yN]) / np.hypot(xN, yN)        # pivot -> nock (arrow line)
        ea = self.e_a
        self.M_arrow = self.m_arrow * (np.outer(ea, ea) + (np.eye(2) - np.outer(ea, ea)) / 3)
        # root positions in the bow frame (for the hand torque)
        self.root = [Su.mesh.X0[0].copy(), Sl.mesh.X0[0] * np.array([1.0, -1.0])]

    # ------------------------------------------------------------------ assembly
    def pieces(self, g, want_K=True):
        from .dynamics import reduced_mass
        Fs = self.F
        n, ix, iy = self.n, self.ix, self.iy
        x, y = g[ix], g[iy]
        out = {"Eb": 0.0, "Es": 0.0, "fb": np.zeros(n), "fs": np.zeros(n), "halves": [],
               "Gs": [], "M": np.zeros((n, n))}
        if want_K:
            out["Kb"] = [np.zeros((n, n)), np.zeros((n, n))]
            out["Ks"] = np.zeros((n, n))
        for h, S in enumerate(Fs.halves):
            sg = Fs.sign[h]
            o, m = self.off[h], Fs.nm3[h]
            v = np.append(g[o:o + m], x)
            e = S.half_eval(v, sg * y, self.L0h[h], want_K)
            out["halves"].append(e)
            out["Eb"] += e["Eb"]; out["Es"] += e["Es"]
            idx = np.concatenate([np.arange(o, o + m), [ix, iy]])
            sgn = np.ones(m + 2); sgn[m + 1] = sg                  # cy = sg * y
            out["fb"][idx] += sgn * e["fb"]
            out["fs"][idx] += sgn * e["fs"]
            G = np.zeros(n); G[idx] = sgn * e["G"]
            out["Gs"].append(G)
            if want_K:
                out["Kb"][h][np.ix_(idx, idx)] += np.outer(sgn, sgn) * e["Kb"]
                out["Ks"][np.ix_(idx, idx)] += np.outer(sgn, sgn) * e["Ks"]
            Mh = reduced_mass(S, e["J"], self.mf[h])                # (n_h, n_h): masters + x_C
            out["M"][o:o + m, o:o + m] = Mh[:m, :m]
        return out

    def residual(self, g, vel, acc, attached, want_K=True):
        from .dynamics import centripetal
        p = self.pieces(g, want_K)
        M = p["M"]
        ix, iy = self.ix, self.iy
        M[ix, ix] += self.m_nock; M[iy, iy] += self.m_nock
        if attached:
            M[np.ix_([ix, iy], [ix, iy])] += self.M_arrow
        f_c = np.zeros(self.n)
        for h, S in enumerate(self.F.halves):
            e = p["halves"][h]
            if e["J"] is not None:
                o, m = self.off[h], self.F.nm3[h]
                vh = np.append(vel[o:o + m], 0.0)
                f_c[o:o + m] += centripetal(S, vh, e["J"], e["d2"], self.mf[h])[:m]
        f_d = np.zeros(self.n)
        C = np.zeros((self.n, self.n)) if want_K else None
        Ldot = []
        for h in range(2):
            if want_K:
                f_d += self.alpha[h] * (p["Kb"][h] @ vel)
                C += self.alpha[h] * p["Kb"][h]
            G = p["Gs"][h]
            taut = p["halves"][h]["info"]["fac"] >= 1.0
            ld = float(G @ vel)
            Ldot.append(ld)
            if taut:
                f_d += self.eta[h] * ld * G
                if want_K:
                    C += self.eta[h] * np.outer(G, G)
        p.update(M=M, R=M @ acc + f_c + f_d + p["fb"] + p["fs"], f_d=f_d, C=C, Ldot=Ldot)
        return p

    def hand(self, p, g, vel):
        """Force of the hand on the bow (x, y) and its torque about the pivot."""
        F = np.zeros(2)
        T = 0.0
        for h, S in enumerate(self.F.halves):
            e = p["halves"][h]
            o, m = self.off[h], self.F.nm3[h]
            vh = np.append(vel[o:o + m], vel[self.ix])
            if e["J"] is not None:
                udot = e["J"] @ vh
            else:
                udot = np.zeros(S.n_full); udot[S.red_to_full] = vh
            reac = e["fb_full"][:3] + self.alpha[h] * (e["Kb_root"] @ udot[:S.nl])
            sg = self.F.sign[h]
            Rx, Ry, Mz = reac[0], sg * reac[1], sg * reac[2]
            F += (Rx, Ry)
            px, py = self.root[h]
            T += px * Ry - py * Rx + Mz
        return F, T

    def _step(self, g_n, vel_n, acc_n, dt, attached, max_iter=12):
        from .dynamics import BETA, GAMMA
        fr = self.free
        c_a, c_v = 1.0 / (BETA * dt * dt), GAMMA / (BETA * dt)
        g = g_n + dt * vel_n + 0.5 * dt * dt * acc_n
        for _ in range(max_iter):
            acc = c_a * (g - g_n - dt * vel_n) - (0.5 / BETA - 1.0) * acc_n
            vel = vel_n + dt * ((1 - GAMMA) * acc_n + GAMMA * acc)
            p = self.residual(g, vel, acc, attached)
            Keff = (c_a * p["M"] + c_v * p["C"] + p["Kb"][0] + p["Kb"][1] + p["Ks"])[np.ix_(fr, fr)]
            try:
                dg = -np.linalg.solve(Keff, p["R"][fr])
            except np.linalg.LinAlgError:
                return False, None
            if not np.all(np.isfinite(dg)):
                return False, None
            g = g.copy(); g[fr] += dg
            if np.abs(dg).max() < 1e-11:
                acc = c_a * (g - g_n - dt * vel_n) - (0.5 / BETA - 1.0) * acc_n
                vel = vel_n + dt * ((1 - GAMMA) * acc_n + GAMMA * acc)
                p = self.residual(g, vel, acc, attached)
                err = dt * dt * (BETA - 1.0 / 6.0) * np.abs(acc - acc_n)[fr].max()
                return True, (g, vel, acc, p, abs(err))
        return False, None

    def _consistent_acc(self, g, vel, attached):
        p = self.residual(g, vel, np.zeros(self.n), attached)
        fr = self.free
        a = np.zeros(self.n)
        a[fr] = -np.linalg.solve(p["M"][np.ix_(fr, fr)], p["R"][fr])
        return a

    def run(self):
        from .dynamics import ShotResult
        from .metrics import node_stresses, stress_ratios
        Fs, spec = self.F, self.spec
        ix, iy, fr = self.ix, self.iy, self.free
        dr = self.drawn
        g = np.zeros(self.n)
        for h in range(2):
            o, m = self.off[h], Fs.nm3[h]
            g[o:o + m] = dr.v[Fs.off[h]:Fs.off[h] + m]
        g[ix], g[iy] = dr.x_nock, dr.y_nock
        vel = np.zeros(self.n)
        attached = True
        acc = self._consistent_acc(g, vel, attached)
        # first period of the drawn bow with arrow (nock free)
        p0 = self.residual(g, vel, acc, attached)
        Kt = (p0["Kb"][0] + p0["Kb"][1] + p0["Ks"])[np.ix_(fr, fr)]
        lam = sla.eigh(Kt, p0["M"][np.ix_(fr, fr)], eigvals_only=True)
        lam = lam[lam > 1e-6]
        omega1 = float(np.sqrt(lam[0])) if len(lam) else min(self.omega0)
        T1 = 2 * np.pi / omega1
        dt_max = T1 / spec.steps_per_period
        dt_min, dt = dt_max * 1e-6, dt_max / 4
        ea = self.e_a
        tol = spec.tolerance * (Fs.asm.draw_length - Fs.asm.brace_height)
        Pi_brace = self.braced.energy_limbs + self.braced.energy_string
        asm_l = Fs.asm_l
        nfib = len(Fs.asm.node_sections[0].fibres), len(asm_l.node_sections[0].fibres)
        smax = [np.zeros((Fs.asm.mesh.n_nodes, nfib[0])), np.zeros((asm_l.mesh.n_nodes, nfib[1]))]

        class _U:
            pass

        rec = {k: [] for k in ("t", "xc", "vc", "ac", "apos", "avel", "Fs", "P", "Py", "Tq",
                               "Ep", "Ekb", "Eka", "Ed", "vt")}
        st = {"t": 0.0, "Ed": 0.0, "t_exit": None, "c": None, "x_exit": None}
        snaps = []
        nxt = {"t": 0.0, "dt": None}

        def record(p):
            t = st["t"]
            vN = vel[[ix, iy]]
            M_bow = p["M"].copy()
            if attached:
                M_bow[np.ix_([ix, iy], [ix, iy])] -= self.M_arrow
                apos = float((dr_xy - g[[ix, iy]]) @ ea)
                avel = float(-vN @ ea)
                Eka = 0.5 * vN @ self.M_arrow @ vN
            else:
                apos = st["x_exit"] + st["c"] * (t - st["t_exit"])
                avel = st["c"]
                Eka = st["Eka_exit"]          # the free arrow keeps its kinetic energy
            T = max(e["info"]["T"] + (self.eta[h] * p["Ldot"][h] if e["info"]["fac"] >= 1 else 0.0)
                    for h, e in enumerate(p["halves"]))
            Fh, Tq = self.hand(p, g, vel)
            rec["t"].append(t); rec["xc"].append(g[ix]); rec["vc"].append(vel[ix])
            rec["ac"].append(float(acc[[ix, iy]] @ ea)); rec["apos"].append(apos)
            rec["avel"].append(avel); rec["Fs"].append(T)
            rec["P"].append(-Fh[0]); rec["Py"].append(Fh[1]); rec["Tq"].append(Tq)
            rec["Ep"].append(p["Eb"] + p["Es"] - Pi_brace)
            rec["Ekb"].append(0.5 * vel @ M_bow @ vel); rec["Eka"].append(Eka)
            rec["Ed"].append(st["Ed"])
            rec["vt"].append(float(vN @ np.array([-ea[1], ea[0]])))
            for h, e in enumerate(p["halves"]):
                s_ = _U(); s_.u = e["u"]
                np.maximum(smax[h], stress_ratios((Fs.asm, asm_l)[h], node_stresses((Fs.asm, asm_l)[h], s_)),
                           out=smax[h])
            if nxt["dt"] is None or t >= nxt["t"] - 1e-15:
                snaps.append({"t": t, "u": p["halves"][0]["u"].copy(),
                              "u_lower": p["halves"][1]["u"].copy(),
                              "string": self._polyline(p, g), "attached": attached})
                if nxt["dt"] is not None:
                    nxt["t"] += nxt["dt"]

        dr_xy = g[[ix, iy]].copy()
        p = self.residual(g, vel, acc, attached)
        record(p)
        nxt["dt"] = (T1 / 4) / (spec.snapshots / 2); nxt["t"] = nxt["dt"]
        f_d_prev = p["f_d"]
        n_steps = n_rej = 0
        warnings = []
        while True:
            t = st["t"]
            if st["t_exit"] is not None and t >= spec.time_span_factor * st["t_exit"] - 1e-15:
                break
            if t >= spec.max_time_s:
                warnings.append(f"Shot simulation stopped at max_time_s = {spec.max_time_s} s "
                                "before the arrow left the string.")
                break
            if st["t_exit"] is not None:
                dt = min(dt, spec.time_span_factor * st["t_exit"] - t)
            dt = min(dt, dt_max)
            ok, out = self._step(g, vel, acc, dt, attached)
            if not ok:
                n_rej += 1; dt *= 0.5
                if dt < dt_min:
                    raise SolverError("shot simulation: time step underflow")
                continue
            g1, vel1, acc1, p1, err = out
            if err > 4 * tol and dt > 4 * dt_min:
                n_rej += 1
                dt *= max(0.2, 0.9 * (tol / err) ** (1 / 3))
                continue
            sep = False
            if attached:
                g0_ = -acc[[ix, iy]] @ ea + self.F_clamp / self.m_arrow
                g1_ = -acc1[[ix, iy]] @ ea + self.F_clamp / self.m_arrow
                if g1_ <= 0 < g0_:
                    frac = g0_ / (g0_ - g1_)
                    if frac < 0.98 and dt * frac > dt_min:
                        dt *= frac
                        continue
                    sep = True
            st["Ed"] += 0.5 * dt * (vel @ f_d_prev + vel1 @ p1["f_d"])
            g, vel, acc = g1, vel1, acc1
            st["t"] += dt
            n_steps += 1
            if sep:
                vN = vel[[ix, iy]]
                st["Eka_exit"] = 0.5 * vN @ self.M_arrow @ vN
                attached = False
                st["t_exit"] = st["t"]
                st["c"] = float(-vN @ ea)
                st["x_exit"] = float((dr_xy - g[[ix, iy]]) @ ea)
                st["vt_exit"] = float(vN @ np.array([-ea[1], ea[0]]))
                acc = self._consistent_acc(g, vel, attached)
                p1 = self.residual(g, vel, acc, attached)
                nxt["dt"] = spec.time_span_factor * st["t_exit"] / spec.snapshots
                nxt["t"] = st["t"] + nxt["dt"]
            f_d_prev = p1["f_d"]
            record(p1)
            if not sep:
                fac = 2.0 if err == 0 else min(2.0, max(0.5, 0.9 * (tol / err) ** (1 / 3)))
                dt = min(dt * fac, dt_max)

        arr = {k: np.asarray(v) for k, v in rec.items()}
        t_exit = st["t_exit"] if st["t_exit"] is not None else float("nan")
        c = st["c"] if st["c"] is not None else float("nan")
        res = ShotResult(
            t=arr["t"], xc=arr["xc"], vc=arr["vc"], ac=arr["ac"], arrow_pos=arr["apos"],
            arrow_vel=arr["avel"], string_force=arr["Fs"], grip_force=arr["P"],
            energy_potential=arr["Ep"], energy_kinetic_bow=arr["Ekb"],
            energy_kinetic_arrow=arr["Eka"], energy_dissipated=arr["Ed"],
            t_exit=t_exit, launch_velocity=c, omega0=min(self.omega0), omega1=omega1,
            stress_max=smax[0], stress_max_post_exit=None, snapshots=snaps,
            n_steps=n_steps, n_rejected=n_rej, warnings=warnings)
        res.stress_max_lower = smax[1]
        res.grip_force_y = arr["Py"]
        res.grip_torque = arr["Tq"]
        res.nock_transverse_velocity = arr["vt"]
        res.nock_transverse_velocity_exit = st.get("vt_exit", float("nan"))
        res.arrow_direction = ea
        res.full_bow = True
        return res

    def _polyline(self, p, g):
        info = {"x": g[self.ix], "y": g[self.iy], "halves": p["halves"]}
        return self.F.string_polyline(info)
