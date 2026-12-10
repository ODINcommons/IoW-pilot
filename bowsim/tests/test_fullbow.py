"""Full (asymmetric) bow model."""
import copy

import numpy as np
import pytest

import bowsim
from bowsim import simulate, variant, as_model
from bowsim.fullbow import build_halves, FullBowSolver


def _asym(examples, name, **asym):
    return variant(as_model(examples / f"{name}.json"), asymmetry=asym)


def test_full_tangent_matches_finite_differences(examples):
    """Exact tangent incl. polar nock coordinates, string split and siyah slaving."""
    m = _asym(examples, "horn_bow_siyah", nock_height_mm=8, grip_offset_mm=15,
              lower_limb={"width": 30})
    F = FullBowSolver(*build_halves(m), 0.008)
    st = F.unbraced()
    rng = np.random.default_rng(1)
    w = st.v.copy()
    w[F.limb_free] += 1e-3 * rng.standard_normal(len(F.limb_free))
    w[F.ir] += 0.05; w[F.iphi] += 0.02
    L0 = 0.97 * st.L0
    _, _, f, K, info = F.system(w, L0)
    h = 1e-7
    Kfd = np.column_stack([(F.system(w + h * e, L0, False)[2] - F.system(w - h * e, L0, False)[2]) / (2 * h)
                           for e in np.eye(F.n)])
    assert np.abs(K - Kfd).max() < 1e-6 * np.abs(K).max()
    dL0 = (F.system(w, L0 + h, False)[2] - F.system(w, L0 - h, False)[2]) / (2 * h)
    assert np.abs(info["dfdL0"] - dL0).max() < 1e-6 * np.abs(dL0).max()
    E = lambda ww: sum(F.system(ww, L0, False)[:2])
    for i in (F.ir, F.iphi, F.isig, 7):
        e = np.eye(F.n)[i]
        assert (E(w + h * e) - E(w - h * e)) / (2 * h) == pytest.approx(f[i], rel=1e-6, abs=1e-8)


def test_symmetric_full_bow_equals_half_model(examples):
    base = as_model(examples / "glass_recurve.json")
    half = simulate(base, draw_steps=30)
    full = simulate(variant(base, asymmetry={}), draw_steps=30)
    assert full.braced.L0 == pytest.approx(2 * half.braced.L0, rel=1e-9)
    for k in ("draw_weight_N", "stored_energy_check_J"):       # exact quantities
        assert full.metrics[k] == pytest.approx(half.metrics[k], rel=1e-7)
    # trapezoid integral / sampled maxima: the paths are sampled at other points
    for k in ("stored_energy_J", "max_stress_utilisation"):
        assert full.metrics[k] == pytest.approx(half.metrics[k], rel=2e-3)
    assert full.metrics["arrow_velocity_m_s"] == pytest.approx(half.metrics["arrow_velocity_m_s"], rel=1e-4)
    assert abs(full.metrics["tiller_mm"]) < 1e-9
    assert abs(full.metrics["nock_transverse_velocity_m_s"]) < 1e-6


@pytest.fixture(scope="module")
def tillered(examples):
    return simulate(examples / "tillered_longbow.json", draw_steps=40)


def test_tillered_bow_physics(tillered):
    r, m = tillered, tillered.metrics
    b = r.braced
    # braced: string slides through the nock -> equal tension, straight through N
    assert b.tension_upper == pytest.approx(b.tension_lower, rel=1e-6)
    assert abs(r.states[0].force) < 1e-6 * r.states[-1].force
    assert m["tiller_mm"] > 0                                 # stiffer lower limb
    assert m["nock_angle_brace_deg"] == pytest.approx(np.degrees(np.arctan2(10, 165)), rel=1e-6)
    assert m["energy_balance_error"] < 2e-4
    sh = r.shot
    assert m["dynamic_energy_error"] < 1e-3
    # the hand pushes along the (tilted) arrow line with the full draw force
    assert np.hypot(sh.grip_force[0], sh.grip_force_y[0]) == pytest.approx(m["draw_weight_N"], rel=1e-6)
    assert abs(sh.grip_torque[0]) < 1e-6 * m["draw_weight_N"]     # pivot grip: no static torque
    assert m["peak_hand_torque_Nm"] > 0.1


def test_mirrored_bow_mirrors_results(examples, tillered):
    """Turning the bow upside down (swap limbs, negate grip offset and nock
    height) must give the same bow with mirrored angles."""
    d = as_model(examples / "tillered_longbow.json").model_dump(mode="json")
    up_width = d["limb"]["width"]
    d["limb"]["width"] = d["asymmetry"]["lower_limb"]["width"]
    d["asymmetry"]["lower_limb"]["width"] = up_width
    d["asymmetry"]["grip_offset_mm"] *= -1
    d["asymmetry"]["nock_height_mm"] *= -1
    mir = simulate(d, draw_steps=40, dynamics=False).metrics
    m = tillered.metrics
    assert mir["draw_weight_N"] == pytest.approx(m["draw_weight_N"], rel=1e-6)
    assert mir["stored_energy_check_J"] == pytest.approx(m["stored_energy_check_J"], rel=1e-6)
    assert mir["tiller_mm"] == pytest.approx(-m["tiller_mm"], rel=1e-5)
    assert mir["nock_angle_full_draw_deg"] == pytest.approx(-m["nock_angle_full_draw_deg"], rel=1e-5)


def test_full_bow_in_sweep(examples):
    rows = bowsim.sweep(examples / "tillered_longbow.json", {"asymmetry.nock_height_mm": [0, 15],
                                                              "draw.steps": [15]},
                        outputs=["draw_weight_lbf", "tiller_mm", "bow_rotation_during_draw_deg"],
                        processes=1)
    assert all(r["status"] == "ok" for r in rows)
    assert rows[1]["metrics"]["bow_rotation_during_draw_deg"] > rows[0]["metrics"]["bow_rotation_during_draw_deg"]
