"""Optimiser and Pareto tools.  The algorithms are checked on analytic
problems (the bow simulation is replaced by a formula); one small run on a
real bow checks the plumbing end to end."""
import numpy as np
import pytest

import bowsim
import importlib
bopt = importlib.import_module("bowsim.optimize")   # (the package exports the function `optimize`)
from bowsim.optimize import Variable, optimize, violation
from bowsim.sweep import non_dominated_sort, pareto

BASE = {"name": "toy", "limb": {"profile": [{"type": "line", "length_mm": 800}], "width": 30,
                                 "layers": [{"material": "osage", "thickness": 12}]},
        "riser": {"setback_mm": 0.0, "limb_angle_deg": 0.0},
        "draw": {"brace_height_mm": 150, "draw_length_mm": 700}}


def _fake_run(args):
    """Analytic 'simulation' of the params: x = setback, y = limb angle."""
    _, p, _, outputs = args[:4]
    x, y = p.get("riser.setback_mm", 0.0), p.get("riser.limb_angle_deg", 0.0)
    mat = p.get("limb.layers.0.material", "osage")
    bonus = {"osage": 0.0, "yew_heart": 0.5, "hard_maple": -1.0}[mat]
    m = {"f": (x - 3.0) ** 2 + (y + 1.0) ** 2 - bonus,      # min at (3, -1), yew
         "g1": x * x, "g2": (x - 2.0) ** 2,                 # Pareto front for x in [0, 2]
         "c": x + y}
    return {"params": p, "status": "ok", "warnings": [], "metrics": m}


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(bopt, "_run_one", _fake_run)


def test_variable_coding():
    v = Variable.parse("a", {"min": 2, "max": 6})
    assert v.decode(v.encode(4.5)) == pytest.approx(4.5)
    vi = Variable.parse("n", {"min": 10, "max": 20, "integer": True})
    assert vi.decode(0.52) == 15 and isinstance(vi.decode(0.52), int)
    vc = Variable.parse("m", {"values": ["a", "b", "c"]})
    assert [vc.decode(z) for z in (0, 0.34, 0.99, 1.0)] == ["a", "b", "c", "c"]
    assert vc.decode(vc.encode("b")) == "b"


def test_non_dominated_sort():
    F = np.array([[1, 5], [2, 2], [5, 1], [3, 3], [4, 4], [2, 6]])
    fronts = [sorted(f.tolist()) for f in non_dominated_sort(F)]
    assert fronts == [[0, 1, 2], [3, 5], [4]]


def test_pareto_rows_and_violation():
    rows = [{"status": "ok", "metrics": {"v": v, "s": s}} for v, s in
            [(50, 1.2), (52, 1.5), (49, 0.9), (48, 1.3), (53, 2.5)]]
    rows.append({"status": "failed", "metrics": {"v": None, "s": None}})
    front = pareto(rows, ["-v", "s"], {"s": {"max": 2.0}})
    assert [(r["metrics"]["v"], r["metrics"]["s"]) for r in front] == [(52, 1.5), (50, 1.2), (49, 0.9)]
    assert rows[3]["pareto_rank"] == 2 and "pareto_rank" not in rows[4]
    assert violation(rows[4], {"s": {"max": 2.0}}) == pytest.approx(0.25)
    assert violation(rows[5], {}) == np.inf


def test_de_finds_minimum_with_choice(fake):
    r = optimize(BASE, {"riser.setback_mm": {"min": -10, "max": 10},
                        "riser.limb_angle_deg": {"min": -5, "max": 5},
                        "limb.layers.0.material": {"values": ["osage", "yew_heart", "hard_maple"]}},
                 objectives="f", budget=400, processes=1, seed=3)
    p = r.best["params"]
    assert p["limb.layers.0.material"] == "yew_heart"
    assert p["riser.setback_mm"] == pytest.approx(3.0, abs=0.05)
    assert p["riser.limb_angle_deg"] == pytest.approx(-1.0, abs=0.05)
    assert r.n_evals <= 400 + 30          # budget respected (one generation of slack)
    assert r.best_model.riser.setback_mm == pytest.approx(p["riser.setback_mm"])


def test_constraint_is_respected(fake):
    # minimise f subject to x + y <= 0: optimum on the line x + y = 0 at (2, -2)
    r = optimize(BASE, {"riser.setback_mm": {"min": -10, "max": 10},
                        "riser.limb_angle_deg": {"min": -5, "max": 5}},
                 objectives="f", constraints={"c": {"max": 0.0}}, budget=500, processes=1, seed=1)
    p = r.best["params"]
    assert p["riser.setback_mm"] + p["riser.limb_angle_deg"] <= 1e-12
    assert p["riser.setback_mm"] == pytest.approx(2.0, abs=0.1)
    assert all(x["violation"] == 0 or x is not r.best for x in r.history)


def test_infeasible_problem_has_no_best(fake):
    r = optimize(BASE, {"riser.setback_mm": {"min": 0, "max": 10}}, objectives="f",
                 constraints={"c": {"max": -100.0}}, budget=30, processes=1)
    assert r.best is None and r.best_model is None


def test_nelder_mead(fake):
    r = optimize(BASE, {"riser.setback_mm": {"min": -10, "max": 10},
                        "riser.limb_angle_deg": {"min": -5, "max": 5}},
                 objectives="f", method="nelder-mead", budget=200, processes=1)
    assert r.best["params"]["riser.setback_mm"] == pytest.approx(3.0, abs=0.02)


def test_pareto_search_recovers_front(fake):
    # min (x^2, (x-2)^2): the Pareto set is x in [0, 2]
    r = optimize(BASE, {"riser.setback_mm": {"min": -10, "max": 10}}, objectives=["g1", "g2"],
                 budget=300, population=20, processes=1, seed=2)
    xs = np.array([f["params"]["riser.setback_mm"] for f in r.front])
    assert len(xs) >= 10
    assert xs.min() >= -0.05 and xs.max() <= 2.05     # (edge samples can be non-dominated)
    assert xs.max() - xs.min() > 1.5            # spread along the front, not clustered


def test_real_bow_end_to_end(examples):
    """Tiny static optimisation on a real bow: the best design must be at
    least as good as the base and reproducible from best_model."""
    base = bowsim.variant(bowsim.as_model(examples / "yew_longbow.json"), **{"draw.steps": 12})
    r = optimize(base, {"draw.brace_height_mm": {"min": 130, "max": 190}},
                 objectives="-stored_energy_J", budget=10, population=5, processes=1)
    assert "arrow_velocity_m_s" not in r.history[0]["metrics"]       # static problem: no shot
    e0 = bowsim.simulate(base, dynamics=False).metrics["stored_energy_J"]
    assert r.best["metrics"]["stored_energy_J"] >= e0 - 1e-9
    again = bowsim.simulate(r.best_model, dynamics=False).metrics["stored_energy_J"]
    assert again == pytest.approx(r.best["metrics"]["stored_energy_J"], rel=1e-9)
