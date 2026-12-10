import json
import numpy as np
import pytest
from bowsim import simulate, variant, as_model, sweep, rank

EXAMPLE_NAMES = ["yew_longbow", "glass_recurve", "horn_bow_siyah", "carbon_golden_recurve"]


@pytest.fixture(scope="module", params=EXAMPLE_NAMES)
def result(request, examples):
    return simulate(examples / f"{request.param}.json", dynamics=False)


def test_braced_string_centre_is_unloaded(result):
    assert abs(result.force[0]) < 1e-6 * result.force[-1]
    assert result.braced.tension > 0
    assert result.braced.xc == pytest.approx(result.assembly.brace_height)


def test_energy_balance(result):
    # integral of F dx equals the change of elastic potential energy
    assert result.metrics["energy_balance_error"] < 2e-4


def test_curve_stiffness_from_tangent(result):
    x, F, k = result.draw, result.force, result.stiffness
    mid = 0.5 * (x[1:] + x[:-1])
    fd = np.diff(F) / np.diff(x)
    k_mid = 0.5 * (k[1:] + k[:-1])
    # trapezoidal consistency of the exact tangent with the force curve
    rel = np.abs(fd - k_mid) / np.abs(k).max()
    assert np.median(rel) < 5e-3


def test_draw_reaches_target(result):
    assert result.draw[-1] == pytest.approx(result.assembly.draw_length, abs=1e-9)
    assert result.metrics["draw_weight_N"] > 0


def test_mesh_convergence(examples):
    base = as_model(str(examples / "yew_longbow.json"))
    w = [simulate(variant(base, **{"limb.elements": n}), draw_steps=20, dynamics=False).metrics["draw_weight_N"]
         for n in (30, 60, 120)]
    assert abs(w[1] - w[2]) / w[2] < 2e-3


def test_working_recurve_string_lies_on_belly_at_brace(examples):
    r = simulate(str(examples / "glass_recurve.json"), draw_steps=10, dynamics=False)
    assert r.metrics["string_contact_at_brace"]
    assert not r.states[-1].contact_nodes          # string has left the recurve at full draw


def test_siyah_bow_braces_on_bridge(examples):
    r = simulate(str(examples / "horn_bow_siyah.json"), draw_steps=10, dynamics=False)
    assert "bridge" in r.braced.contact_kinds
    # the rigid ear does not deform
    asm = r.assembly
    eps, kap = asm.mesh.strains(r.states[-1].u[:asm.mesh.n_dofs])
    assert np.abs(kap[asm.elem_rigid]).max() < 1e-9


def test_width_scaling_scales_force_not_stress(examples):
    base = as_model(str(examples / "yew_longbow.json"))
    d = base.model_dump(mode="json")
    r1 = simulate(base, draw_steps=20, dynamics=False)
    d["limb"]["width"]["mm"] = [v * 1.2 for v in d["limb"]["width"]["mm"]]
    r2 = simulate(d, draw_steps=20, dynamics=False)
    assert r2.metrics["draw_weight_N"] / r1.metrics["draw_weight_N"] == pytest.approx(1.2, rel=0.02)
    assert r2.metrics["max_stress_utilisation"] == pytest.approx(r1.metrics["max_stress_utilisation"], rel=0.02)


def test_sweep_and_rank(examples):
    rows = sweep(str(examples / "yew_longbow.json"),
                 {"draw.brace_height_mm": [150, 170], "limb.layers.0.material": ["yew_sap", "sinew"],
                  "draw.steps": [15]}, processes=1)
    assert len(rows) == 4 and all(r["status"] == "ok" for r in rows)
    ranked = rank(rows, "-stored_energy_J")
    e = [r["metrics"]["stored_energy_J"] for r in ranked]
    assert e == sorted(e, reverse=True)
    assert all(r["metrics"]["arrow_velocity_m_s"] > 0 for r in rows)   # shot outputs in sweeps


def test_unbraceable_design_reports_clean_error(examples):
    from bowsim.statics import SolverError
    m = variant(as_model(str(examples / "yew_longbow.json")), **{"draw.brace_height_mm": 5})
    with pytest.raises(SolverError):
        simulate(m)
