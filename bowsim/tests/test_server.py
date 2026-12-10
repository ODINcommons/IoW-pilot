"""Web service: API contract, result payloads, jobs (progress, cancel), static files."""

import importlib
import json
import time
from pathlib import Path

import numpy as np
import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

import bowsim  # noqa: E402
from bowsim.server import create_app  # noqa: E402
from bowsim.sweep import Cancelled  # noqa: E402
from bowsim.webdata import clean  # noqa: E402

EX = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(EX, processes=1))


def _model(name):
    return json.loads((EX / f"{name}.json").read_text())


def _wait(client, job_id, timeout=240):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = client.get(f"/api/jobs/{job_id}").json()
        if j["status"] in ("done", "cancelled", "error"):
            return j
        time.sleep(0.2)
    raise TimeoutError(job_id)


def test_info_examples_schema(client):
    info = client.get("/api/info").json()
    assert info["version"] == bowsim.__version__
    assert "glass_recurve" in info["examples"]
    assert "e_glass" in info["materials"] and "dacron" in info["string_materials"]
    m = client.get("/api/examples/glass_recurve").json()
    assert m["name"] and m["dynamics"]["enabled"] is True          # defaults filled in
    assert client.get("/api/examples/nope").status_code == 404
    assert "properties" in client.get("/api/schema").json()


def test_validate_reports_errors(client):
    m = _model("yew_longbow")
    ok = client.post("/api/validate", json={"model": m})
    assert ok.status_code == 200
    m["draw"]["brace_height_mm"] = "high"
    bad = client.post("/api/validate", json={"model": m})
    assert bad.status_code == 422
    assert any(e["loc"] == "draw.brace_height_mm" for e in bad.json()["detail"])


def test_simulate_payload_matches_api(client):
    m = _model("glass_recurve")
    r = client.post("/api/simulate", json={"model": m})
    assert r.status_code == 200
    p = r.json()
    ref = bowsim.simulate(m)
    assert p["metrics"]["draw_weight_lbf"] == pytest.approx(ref.metrics["draw_weight_lbf"], rel=1e-9)
    # more playback frames do not change the physics
    assert p["metrics"]["arrow_velocity_m_s"] == pytest.approx(ref.metrics["arrow_velocity_m_s"], rel=1e-9)
    assert p["curves"]["force_lbf"][-1] == pytest.approx(p["metrics"]["draw_weight_lbf"])
    g = p["geometry"]
    assert len(g["full"]["limbs"]) == 2 and len(g["intermediate"]) == 5
    limb = g["full"]["limbs"][0]
    assert len(limb["back"]["x"]) == len(limb["ratio"]) == len(g["limbs"][0]["s_mm"])
    # utilisation at full draw: the largest along the draw for this bow, never above it
    r_full = max(max(l["ratio"]) for l in g["full"]["limbs"])
    assert r_full <= p["metrics"]["max_stress_utilisation"] + 1e-4      # payload rounds to 1e-4
    assert r_full == pytest.approx(p["metrics"]["max_stress_utilisation"], rel=0.05)
    sh = p["shot"]
    assert len(sh["frames"]) >= 100
    assert sh["frames"][0]["attached"] and not sh["frames"][-1]["attached"]
    assert sh["t_exit_ms"] == pytest.approx(p["metrics"]["exit_time_ms"])
    # the nock starts at full draw on the pivot line and moves toward the target
    a0, a1 = sh["frames"][0]["arrow"], sh["frames"][-1]["arrow"]
    assert a0[0][0] == pytest.approx(p["metrics"]["draw_length_mm"] * 1e-3, rel=1e-3)
    assert a1[0][0] < a0[0][0]
    assert p["layer_stress"]["limbs"][0]["fibres"]
    # JSON-clean (no NaN) and cached
    json.dumps(p, allow_nan=False)
    t0 = time.time()
    again = client.post("/api/simulate", json={"model": m}).json()
    assert time.time() - t0 < 1.0 and again["metrics"] == p["metrics"]


def test_simulate_static_and_full_bow(client):
    m = _model("tillered_longbow")
    p = client.post("/api/simulate", json={"model": m, "dynamics": False}).json()
    assert p["full_bow"] is True and p["shot"] is None
    assert [l["name"] for l in p["geometry"]["limbs"]] == ["upper", "lower"]
    assert "arrow_line" in p["geometry"]
    assert {l["name"] for l in p["layer_stress"]["limbs"]} == {"upper", "lower"}
    assert p["metrics"]["tiller_mm"] == pytest.approx(1.0, abs=0.3)


def test_simulation_failure_is_422(client):
    m = _model("glass_recurve")
    m["draw"]["brace_height_mm"] = 900          # beyond the draw length
    r = client.post("/api/simulate", json={"model": m, "dynamics": False})
    assert r.status_code == 422


def test_sweep_job_and_row_model(client):
    base = _model("yew_longbow")
    spec = {"base": base, "parameters": {"draw.brace_height_mm": [150, 170]},
            "rank_by": "-stored_energy_J", "outputs": ["draw_weight_lbf", "stored_energy_J"]}
    job = client.post("/api/jobs", json={"kind": "sweep", "spec": spec}).json()
    j = _wait(client, job["id"])
    assert j["status"] == "done", j
    assert [r["eval"] for r in j["rows"]] == [1, 2]
    assert j["result"]["ranked"][0] in (1, 2)
    m2 = client.get(f"/api/jobs/{job['id']}/model/2").json()
    assert m2["draw"]["brace_height_mm"] == 170
    assert client.get(f"/api/jobs/{job['id']}/model/9").status_code == 404
    # incremental polling
    assert client.get(f"/api/jobs/{job['id']}?since=1").json()["rows"][0]["eval"] == 2


def test_optimize_job_progress_and_best_model(client):
    base = _model("yew_longbow")
    spec = {"base": base, "variables": {"draw.brace_height_mm": {"min": 140, "max": 200}},
            "objectives": "-stored_energy_J", "constraints": {"max_stress_utilisation": {"max": 5}},
            "method": "sample", "budget": 4, "outputs": ["stored_energy_J", "max_stress_utilisation"]}
    job = client.post("/api/jobs", json={"kind": "optimize", "spec": spec}).json()
    j = _wait(client, job["id"])
    assert j["status"] == "done", j
    assert j["progress"]["done"] == 4 and len(j["rows"]) == 4
    res = j["result"]
    best = max(j["rows"], key=lambda r: r["metrics"]["stored_energy_J"])
    assert res["best"]["eval"] == best["eval"]
    assert res["best_model"]["draw"]["brace_height_mm"] == pytest.approx(
        best["params"]["draw.brace_height_mm"])


def test_job_cancel_keeps_finished_designs(client):
    base = _model("yew_longbow")
    spec = {"base": base, "variables": {"draw.brace_height_mm": {"min": 140, "max": 200}},
            "objectives": "-stored_energy_J", "method": "sample", "budget": 200,
            "outputs": ["stored_energy_J"]}
    job = client.post("/api/jobs", json={"kind": "optimize", "spec": spec}).json()
    while client.get(f"/api/jobs/{job['id']}").json()["n_rows"] < 1:
        time.sleep(0.1)
    client.post(f"/api/jobs/{job['id']}/cancel")
    j = _wait(client, job["id"])
    assert j["status"] == "cancelled"
    assert 1 <= len(j["rows"]) < 200
    assert j["result"]["message"] == "cancelled"


def test_bad_job_requests(client):
    assert client.post("/api/jobs", json={"kind": "bake", "spec": {"base": {}}}).status_code == 422
    assert client.post("/api/jobs", json={"kind": "sweep", "spec": {"base": "x.json"}}).status_code == 422
    assert client.get("/api/jobs/nope").status_code == 404


def test_workspace_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "bowsim" in r.text
    for f in ("app.js", "bowview.js", "charts.js", "style.css", "vendor/plotly-basic.min.js"):
        assert client.get(f"/static/{f}").status_code == 200, f


def test_progress_callbacks_and_cancel():
    """Library hooks the server relies on: callable progress, early stop."""
    calls = []
    rows = bowsim.sweep(_model("yew_longbow"), {"draw.brace_height_mm": [150, 160, 170]},
                        outputs=["draw_weight_lbf"], processes=1,
                        progress=lambda info: calls.append(info["done"]))
    assert calls == [1, 2, 3] and len(rows) == 3

    def stop_after_two(info):
        if info["done"] >= 2:
            raise Cancelled
    rows = bowsim.sweep(_model("yew_longbow"), {"draw.brace_height_mm": [150, 160, 170]},
                        outputs=["draw_weight_lbf"], processes=1, progress=stop_after_two)
    assert len(rows) == 2

    seen = []

    def stop_opt(info):
        seen.append(info["evals"])
        if info["evals"] >= 3:
            raise Cancelled
    res = bowsim.optimize(_model("yew_longbow"), {"draw.brace_height_mm": {"min": 140, "max": 200}},
                          objectives="-stored_energy_J", method="sample", budget=10, processes=1,
                          outputs=["stored_energy_J"], progress=stop_opt)
    assert res.message == "cancelled" and len(res.history) == 3 and seen == [1, 2, 3]
    assert res.best is not None


def test_clean_handles_numpy_and_nan():
    out = clean({"a": np.float64(1.5), "b": float("nan"), "c": np.array([1, 2]), "d": np.bool_(True),
                 "e": [np.inf, np.int64(3)]})
    assert out == {"a": 1.5, "b": None, "c": [1, 2], "d": True, "e": [None, 3]}
    json.dumps(out, allow_nan=False)


def test_row_model_rescales_width():
    opt = importlib.import_module("bowsim.optimize")
    base = bowsim.as_model(_model("glass_recurve")).model_dump(mode="json")
    row = {"params": {"riser.setback_mm": 5.0}, "width_scale": 1.2}
    m = opt.row_model(base, row)
    w0, w1 = base["limb"]["width"], m.model_dump(mode="json")["limb"]["width"]
    if isinstance(w0, dict):
        assert w1["mm"][0] == pytest.approx(1.2 * w0["mm"][0])
    else:
        assert w1 == pytest.approx(1.2 * w0)
    assert m.riser.setback_mm == 5.0
