import numpy as np
from bowsim.fem import BeamMesh


def cantilever(n=21, L=1.0, EI=10.0, EA=1e6, Cek=0.0):
    X0 = np.stack([np.linspace(0, L, n), np.zeros(n)], 1)
    return BeamMesh(X0, np.zeros(n), np.full(n - 1, EA), np.full(n - 1, Cek), np.full(n - 1, EI))


def solve(m, fext, steps=10):
    u = np.zeros(m.n_dofs)
    fr = np.arange(3, m.n_dofs)
    for k in range(1, steps + 1):
        for _ in range(50):
            _, f, K = m.assemble(u)
            r = (f - fext * k / steps)[fr]
            if np.linalg.norm(r) < 1e-10:
                break
            u[fr] -= np.linalg.solve(K[np.ix_(fr, fr)], r)
    return u


def test_tangent_matches_finite_differences():
    m = cantilever(Cek=50.0)
    u = np.random.default_rng(1).normal(size=m.n_dofs) * 0.05
    E, f, K = m.assemble(u)
    h = 1e-6
    for j in range(0, m.n_dofs, 5):
        e = np.zeros(m.n_dofs); e[j] = h
        col = (m.assemble(u + e, False)[1] - m.assemble(u - e, False)[1]) / (2 * h)
        assert np.allclose(col, K[:, j], atol=1e-5 * np.abs(K).max())
        ge = (m.energy(u + e) - m.energy(u - e)) / (2 * h)
        assert abs(ge - f[j]) < 1e-6 * max(1, np.abs(f).max())


def test_small_tip_load_matches_beam_theory():
    m = cantilever()
    fext = np.zeros(m.n_dofs); fext[-2] = 0.01
    u = solve(m, fext, 1)
    assert abs(u[-2] - 0.01 / (3 * 10.0)) < 1e-6 * 0.01 / 30


def test_tip_moment_rolls_into_quarter_circle():
    m = cantilever(n=41)
    fext = np.zeros(m.n_dofs); fext[-1] = 10.0 * np.pi / 2
    u = solve(m, fext)
    X, th = m.positions(u)
    R = 2 / np.pi
    assert np.allclose(X[-1], [R, R], atol=2e-3 * R)
    assert abs(u[-1] - np.pi / 2) < 1e-8
