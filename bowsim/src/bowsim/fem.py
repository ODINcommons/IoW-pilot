"""Geometrically nonlinear 2-D corotational Euler-Bernoulli beam elements.

Each element's large rigid-body motion is removed by following its chord; the
remaining small local deformation (elongation u, end rotations theta1/theta2
relative to the chord) is linear-elastic with the coupled axial/bending
section law of a laminate:

    U = 1/2 [C_ee u^2/L + 2 C_ek (u/L)(th2 - th1) + C_kk 4(th1^2 + th1 th2 + th2^2)/L]

Internal force vector and the *consistent* tangent stiffness (material +
geometric part) follow Crisfield/Battini.  Everything is vectorised over
elements so that parameter sweeps stay fast.

Global DOF layout: node i -> (x_i, y_i, theta_i) at 3i, 3i+1, 3i+2.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


@dataclass
class BeamMesh:
    X0: np.ndarray        # (n, 2) initial node coordinates
    psi0: np.ndarray      # (n,) initial node headings (for offsets/plotting)
    Cee: np.ndarray       # (ne,) element section properties (already include multipliers)
    Cek: np.ndarray
    Ckk: np.ndarray

    def __post_init__(self):
        d = self.X0[1:] - self.X0[:-1]
        self.L0 = np.hypot(d[:, 0], d[:, 1])
        if np.any(self.L0 <= 0):
            raise ValueError("zero-length element")
        self.beta0 = np.arctan2(d[:, 1], d[:, 0])
        L = self.L0
        ne = len(L)
        Kl = np.zeros((ne, 3, 3))
        Kl[:, 0, 0] = self.Cee / L
        Kl[:, 0, 1] = Kl[:, 1, 0] = -self.Cek / L
        Kl[:, 0, 2] = Kl[:, 2, 0] = self.Cek / L
        Kl[:, 1, 1] = Kl[:, 2, 2] = 4 * self.Ckk / L
        Kl[:, 1, 2] = Kl[:, 2, 1] = 2 * self.Ckk / L
        self.Kl = Kl
        idx = np.arange(ne)
        self.edofs = np.stack([3 * idx, 3 * idx + 1, 3 * idx + 2,
                               3 * idx + 3, 3 * idx + 4, 3 * idx + 5], axis=1)

    @property
    def n_nodes(self):
        return len(self.X0)

    @property
    def n_dofs(self):
        return 3 * len(self.X0)

    # ------------------------------------------------------------------
    def local(self, u):
        """Local deformations for global displacement vector u (n_dofs,)."""
        U = u.reshape(-1, 3)
        X = self.X0 + U[:, :2]
        th = U[:, 2]
        d = X[1:] - X[:-1]
        l = np.hypot(d[:, 0], d[:, 1])
        beta = np.arctan2(d[:, 1], d[:, 0])
        rot = wrap(beta - self.beta0)
        ql = np.stack([l - self.L0, th[:-1] - rot, th[1:] - rot], axis=1)
        return ql, l, beta

    def energy(self, u):
        ql, _, _ = self.local(u)
        return 0.5 * np.einsum("ei,eij,ej->", ql, self.Kl, ql)

    def assemble(self, u, want_K=True):
        """Return (energy, internal force f, tangent K) for displacement u."""
        ql, l, beta = self.local(u)
        fl = np.einsum("eij,ej->ei", self.Kl, ql)     # (N, M1, M2)
        energy = 0.5 * np.einsum("ei,ei->", ql, fl)
        c, s = np.cos(beta), np.sin(beta)
        z0 = np.zeros_like(c)
        r = np.stack([-c, -s, z0, c, s, z0], axis=1)
        zv = np.stack([s, -c, z0, -s, c, z0], axis=1)
        ne = len(l)
        B = np.zeros((ne, 3, 6))
        B[:, 0, :] = r
        B[:, 1, :] = -zv / l[:, None]
        B[:, 2, :] = -zv / l[:, None]
        B[:, 1, 2] += 1.0
        B[:, 2, 5] += 1.0
        fe = np.einsum("eki,ek->ei", B, fl)
        f = np.zeros(self.n_dofs)
        np.add.at(f, self.edofs, fe)
        if not want_K:
            return energy, f, None
        Ke = np.einsum("eki,ekl,elj->eij", B, self.Kl, B)
        N, M = fl[:, 0], fl[:, 1] + fl[:, 2]
        Ke += (N / l)[:, None, None] * np.einsum("ei,ej->eij", zv, zv)
        Ke += (M / l ** 2)[:, None, None] * (np.einsum("ei,ej->eij", r, zv) +
                                             np.einsum("ei,ej->eij", zv, r))
        K = np.zeros((self.n_dofs, self.n_dofs))
        rows = np.repeat(self.edofs, 6, axis=1)
        cols = np.tile(self.edofs, (1, 6))
        np.add.at(K, (rows.ravel(), cols.ravel()), Ke.reshape(ne, 36).ravel())
        return energy, f, K

    def strains(self, u):
        """Axial strain and curvature change at both ends of every element:
        returns eps (ne,), kappa (ne, 2)."""
        ql, _, _ = self.local(u)
        L = self.L0
        eps = ql[:, 0] / L
        k1 = (-4 * ql[:, 1] - 2 * ql[:, 2]) / L
        k2 = (2 * ql[:, 1] + 4 * ql[:, 2]) / L
        return eps, np.stack([k1, k2], axis=1)

    def positions(self, u):
        U = u.reshape(-1, 3)
        return self.X0 + U[:, :2], self.psi0 + U[:, 2]
