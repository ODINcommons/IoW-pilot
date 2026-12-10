import numpy as np
from bowsim import simulate


def test_string_gradient_and_hessian_fd(examples):
    res = simulate(examples / "glass_recurve.json", draw_steps=20)
    asm = res.assembly
    s = asm.string
    for st in (res.braced, res.states[len(res.states) // 2]):
        u = st.u.copy()
        u[-1] += 1e-3
        E, g, H, info = s.evaluate(u, st.L0)
        idx = sorted({s.n_limb} | {3 * s.node[c] + k for c in info["path"] for k in range(3)})
        h = 1e-7
        for j in idx:
            e = np.zeros_like(u); e[j] = h
            ge = (s.evaluate(u + e, st.L0, False)[0] - s.evaluate(u - e, st.L0, False)[0]) / (2 * h)
            assert abs(ge - g[j]) < 1e-5 * max(1.0, abs(g[j]))
            col = (s.evaluate(u + e, st.L0, False)[1] - s.evaluate(u - e, st.L0, False)[1]) / (2 * h)
            assert np.allclose(col, H[:, j], atol=1e-5 * np.abs(H).max())


def test_tension_only(examples):
    res = simulate(examples / "yew_longbow.json", draw_steps=10)
    s = res.assembly.string
    E, g, H, info = s.evaluate(res.braced.u, 1.5 * res.braced.L0)   # slack string
    assert info["T"] <= 0 and abs(info["T"]) < 1e-6 * res.braced.tension
