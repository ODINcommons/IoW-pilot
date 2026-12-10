"""Dynamic (Newmark-beta) shot simulation."""
import numpy as np
import pytest

from bowsim import simulate, variant, as_model
from bowsim.build import build
from bowsim.statics import StaticSolver
from bowsim.dynamics import DynamicSolver

EXAMPLE_NAMES = ["yew_longbow", "glass_recurve", "horn_bow_siyah", "carbon_golden_recurve"]


@pytest.fixture(scope="module", params=EXAMPLE_NAMES)
def shot(request, examples):
    return simulate(examples / f"{request.param}.json", draw_steps=40)


def test_shot_energy_balance(shot):
    m = shot.metrics
    assert m["dynamic_energy_error"] < 1e-3
    sh = shot.shot
    tot = sh.energy_potential + sh.energy_kinetic_bow + sh.energy_kinetic_arrow + sh.energy_dissipated
    assert tot[0] == pytest.approx(m["stored_energy_J"], rel=1e-3)


def test_shot_metrics_plausible(shot):
    m = shot.metrics
    assert 0.5 < m["efficiency"] < 1.0
    assert 30 < m["arrow_velocity_m_s"] < 90
    assert m["virtual_mass_g"] > 0
    # Klopsteg: A = 1/2 (m_a + K) c^2
    ma = m["arrow_mass_g"] * 1e-3
    c = m["arrow_velocity_m_s"]
    assert 0.5 * (ma + m["virtual_mass_g"] * 1e-3) * c * c == pytest.approx(m["stored_energy_J"])
    # string force peaks well above the static full-draw tension
    assert m["peak_string_force_N"] > m["string_tension_full_draw_N"]
    sh = shot.shot
    assert sh.t[-1] == pytest.approx(1.5 * sh.t_exit, rel=1e-6)
    assert np.all(np.diff(sh.arrow_vel[sh.t <= sh.t_exit]) > -1e-6 * c)   # arrow never slows on the string


def test_grip_force_starts_at_draw_weight(shot):
    # at release the hand still pushes with the full draw force
    assert shot.shot.grip_force[0] == pytest.approx(shot.metrics["draw_weight_N"], rel=1e-6)


def test_exit_condition(shot):
    sh = shot.shot
    i = np.searchsorted(sh.t, sh.t_exit)
    # string-centre acceleration in the shot direction has dropped to ~zero at exit
    assert -sh.ac[i] < 2e-3 * np.abs(sh.ac[:i]).max()


def _shot(model, **dyn):
    m = variant(as_model(model), **{f"dynamics.{k}": v for k, v in dyn.items()})
    asm = build(m)
    S = StaticSolver(asm)
    S.unbraced()
    b = S.brace()
    st = S.draw(b, 30)
    return asm, DynamicSolver(asm, S, b, st[-1]).run()


def test_time_step_convergence(examples):
    f = examples / "glass_recurve.json"
    _, coarse = _shot(f, steps_per_period=100, tolerance=1e-5)
    _, fine = _shot(f, steps_per_period=800, tolerance=1e-7)
    assert coarse.launch_velocity == pytest.approx(fine.launch_velocity, rel=1e-4)
    assert coarse.t_exit == pytest.approx(fine.t_exit, rel=1e-3)


def test_undamped_conserves_energy(examples):
    m = variant(as_model(examples / "yew_longbow.json"),
                **{"string.damping_ratio": 0.0, "dynamics.limb_damping_ratio": 0.0})
    asm, sh = _shot(m)
    tot = sh.energy_potential + sh.energy_kinetic_bow + sh.energy_kinetic_arrow
    assert np.ptp(tot) / tot[0] < 2e-4
    assert sh.energy_dissipated[-1] == pytest.approx(0.0, abs=1e-12)


def test_heavier_arrow_slower_but_more_efficient(examples):
    base = as_model(examples / "glass_recurve.json")
    lo = simulate(variant(base, **{"arrow.mass_g": 18}), draw_steps=30).metrics
    hi = simulate(variant(base, **{"arrow.mass_g": 36}), draw_steps=30).metrics
    assert hi["arrow_velocity_m_s"] < lo["arrow_velocity_m_s"]
    assert hi["efficiency"] > lo["efficiency"]


def test_nock_clamp_delays_exit(examples):
    base = as_model(examples / "glass_recurve.json")
    free = simulate(base, draw_steps=30).shot
    held = simulate(variant(base, **{"arrow.nock_clamp_N": 20.0}), draw_steps=30).shot
    assert held.t_exit > free.t_exit


def test_cantilever_frequency():
    """First natural frequency of a uniform straight limb vs Euler-Bernoulli:
    omega = 1.8751^2 sqrt(EI / (rho A L^4))."""
    L, w, h = 0.6, 0.03, 0.01
    model = {
        "name": "uniform", "riser": {"length_mm": 100, "fadeout_mm": 0},
        "limb": {"profile": [{"type": "line", "length_mm": L * 1e3}], "width": w * 1e3,
                 "layers": [{"material": "hard_maple", "thickness": h * 1e3}], "elements": 60},
        "draw": {"brace_height_mm": 150, "draw_length_mm": 600},
    }
    asm = build(as_model(model))
    S = StaticSolver(asm)
    d = DynamicSolver.__new__(DynamicSolver)          # frequency only: no brace/draw needed
    d.S, d.asm, d.nl, d.n = S, asm, S.nl, S.n
    d.has_slaves = False
    mat = asm.layer_materials[0]
    EI = mat.E * w * h ** 3 / 12
    rhoA = mat.rho * w * h
    exact = 1.8751 ** 2 * np.sqrt(EI / (rhoA * L ** 4))
    assert d._limb_frequency() == pytest.approx(exact, rel=0.01)


def test_static_only_switch(examples):
    r = simulate(examples / "glass_recurve.json", draw_steps=20, dynamics=False)
    assert r.shot is None and r.metrics["arrow_velocity_m_s"] is None
