"""Tension-only bowstring with convex-hull contact against the limb belly.

Half-bow model: the string runs from the string centre C = (x_C, 0) on the
symmetry axis to the nock at the upper limb tip.  Its path is the taut convex
chain ("gift wrapping" / Graham-style hull walk) through a set of candidate
contact points that are rigidly attached to limb nodes:

    p = X_node + a t(psi) + b n_belly(psi),    psi = psi0 + theta

with t = (cos psi, sin psi) and n_belly = (sin psi, -cos psi).  Candidate
points are the belly surface at every node, an optional string bridge on a
static siyah, and the nock at the tip (always the last point of the path).

Energy of the half string (rest length L0 = half the full string length):

    E = 1/2 (EA / L0) (L - L0)^2        if L >= L0   (tension)
    E = 1/2 eps_c (EA / L0) (L - L0)^2  otherwise   (near-zero compression stiffness)

which is exactly half the energy of the full symmetric string.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

COMPRESSION_FACTOR = 1e-9


@dataclass
class Candidate:
    node: int
    a: float      # offset along the tangent [m]
    b: float      # offset toward the belly [m]
    kind: str = "belly"


class StringModel:
    def __init__(self, candidates, EA: float, n_dofs_limb: int, psi0: np.ndarray):
        self.cands = list(candidates)
        self.EA = EA
        self.n_limb = n_dofs_limb
        self.xc_dof = n_dofs_limb          # extra DOF: x of the string centre
        self.psi0 = psi0
        self.node = np.array([c.node for c in self.cands])
        self.a = np.array([c.a for c in self.cands])
        self.b = np.array([c.b for c in self.cands])

    @property
    def n_dofs(self):
        return self.n_limb + 1

    # ------------------------------------------------------------------
    def points(self, u):
        U = u[:self.n_limb].reshape(-1, 3)
        X0 = self._X0
        n = self.node
        psi = self.psi0[n] + U[n, 2]
        c, s = np.cos(psi), np.sin(psi)
        t = np.stack([c, s], 1)
        nb = np.stack([s, -c], 1)
        base = X0[n] + U[n, :2]
        p = base + self.a[:, None] * t + self.b[:, None] * nb
        dp = -self.a[:, None] * nb + self.b[:, None] * t        # dp/dtheta
        return p, dp, p - base                                   # d2p/dtheta2 = -(p - base)

    def attach(self, X0):
        self._X0 = X0
        return self

    # ------------------------------------------------------------------
    @staticmethod
    def hull_path(C, P):
        """Indices of the taut convex chain from C to the last point of P.

        Walks forward along the candidate order; from the current vertex the
        next one is the candidate (further along the limb) that leaves all
        remaining candidates on the left of (or on) the string, i.e. on the
        limb side.  The last candidate (the nock) always terminates the path.
        """
        path = []
        cur = C
        start = 0
        n = len(P)
        while True:
            best = n - 1
            v = P[best] - cur
            for j in range(start, n - 1):
                w = P[j] - cur
                cr = v[0] * w[1] - v[1] * w[0]
                if cr < -1e-15 or (abs(cr) <= 1e-15 and w @ w > v @ v and w @ v > 0):
                    best, v = j, w
            path.append(best)
            if best == n - 1:
                return path
            cur = P[best]
            start = best + 1

    def geometry(self, u):
        xc = u[self.xc_dof]
        C = np.array([xc, 0.0])
        P, dP, ddP = self.points(u)
        path = self.hull_path(C, P)
        pts = np.vstack([C, P[path]])
        seg = np.diff(pts, axis=0)
        lens = np.hypot(seg[:, 0], seg[:, 1])
        return path, pts, seg, lens, P, dP, ddP

    def length(self, u):
        return self.geometry(u)[3].sum()

    def evaluate(self, u, L0, want_K=True):
        """Energy, gradient (n_dofs,), Hessian, plus bookkeeping dict."""
        path, pts, seg, lens, P, dP, ddP = self.geometry(u)
        L = lens.sum()
        e = seg / lens[:, None]
        nd = self.n_dofs
        # dL/dpoint for each path vertex (vertex 0 is C)
        dLdp = np.zeros_like(pts)
        dLdp[:-1] -= e
        dLdp[1:] += e
        # Jacobians: vertex k -> list of (dof index, 2-vector d p / d dof)
        G = np.zeros(nd)
        G[self.xc_dof] += dLdp[0, 0]
        jac = [[(self.xc_dof, np.array([1.0, 0.0]))]]
        for k, ci in enumerate(path, start=1):
            nnode = self.node[ci]
            j = [(3 * nnode, np.array([1.0, 0.0])), (3 * nnode + 1, np.array([0.0, 1.0])),
                 (3 * nnode + 2, dP[ci])]
            jac.append(j)
            for dof, v in j:
                G[dof] += dLdp[k] @ v
        k_ax = self.EA / L0
        stretch = L - L0
        fac = 1.0 if stretch >= 0 else COMPRESSION_FACTOR
        T = fac * k_ax * stretch
        E = 0.5 * fac * k_ax * stretch ** 2
        grad = T * G
        info = {"L": L, "T": T, "path": path, "points": pts, "G": G, "fac": fac}
        if not want_K:
            return E, grad, None, info
        # Hessian of L
        HL = np.zeros((nd, nd))
        for s_i in range(len(lens)):
            ee = e[s_i]
            Pm = (np.eye(2) - np.outer(ee, ee)) / lens[s_i]
            ja, jb = jac[s_i], jac[s_i + 1]
            for (da, va) in ja:
                for (db, vb) in ja:
                    HL[da, db] += va @ Pm @ vb
                for (db, vb) in jb:
                    h = -(va @ Pm @ vb)
                    HL[da, db] += h
                    HL[db, da] += h
            for (da, va) in jb:
                for (db, vb) in jb:
                    HL[da, db] += va @ Pm @ vb
        for k, ci in enumerate(path, start=1):
            th = 3 * self.node[ci] + 2
            HL[th, th] += dLdp[k] @ (-ddP[ci])
        H = fac * k_ax * np.outer(G, G) + T * HL
        return E, grad, H, info

    def dgrad_dL0(self, u, L0, info=None):
        """d(gradient)/d(L0) at fixed u (needed for the bracing solve)."""
        if info is None:
            _, _, _, info = self.evaluate(u, L0, want_K=False)
        return -info["fac"] * self.EA * info["L"] / L0 ** 2 * info["G"]
