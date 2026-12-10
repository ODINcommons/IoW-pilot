"""Build plans: classification, cut list, targets, costs, templates at true scale, outputs, API."""

import csv
import io
import json
import re
import zipfile
from pathlib import Path

import numpy as np
import pytest

from bowsim import buildknowledge as K
from bowsim.api import as_model, simulate
from bowsim.buildplan import PAPER, BuilderProfile, classify, make_plan

EX = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture(scope="module")
def glass():
    res = simulate(EX / "glass_recurve.json", dynamics=True)
    return res, make_plan(EX / "glass_recurve.json", BuilderProfile(budget=200, skill="beginner"), res=res)


def test_classify_examples():
    assert classify(EX / "yew_longbow.json") == "self"
    assert classify(EX / "tillered_longbow.json") == "self"
    assert classify(EX / "glass_recurve.json") == "glass_laminate"
    assert classify(EX / "carbon_golden_recurve.json") == "glass_laminate"
    assert classify(EX / "horn_bow_siyah.json") == "composite"
    m = json.loads((EX / "yew_longbow.json").read_text())
    m["limb"]["layers"] = [{"material": "hard_maple", "thickness": 3}, {"material": "osage", "thickness": 12}]
    assert classify(m) == "wood_laminate"


def test_profile_validation():
    with pytest.raises(ValueError):
        BuilderProfile(skill="wizard")
    with pytest.raises(ValueError):
        BuilderProfile(currency="XYZ")
    with pytest.raises(ValueError):
        BuilderProfile(budget=-5)


def test_knowledge_is_consistent():
    for arche in K.ARCHETYPES:
        assert K.PROCESSES[arche] and K.EQUIPMENT[arche]
        for e in K.EQUIPMENT[arche]:
            assert set(e["options"]) <= set(K.TOOL_LEVELS)
            assert e.get("cost") is None or e["cost"] in K.COSTS
    for key, (name, unit, lo, hi) in K.COSTS.items():
        assert 0 <= lo <= hi, key


def test_plan_targets_follow_the_simulation(glass):
    res, plan = glass
    d = plan.data
    t = d["tillering"]
    assert t["stages"][-1]["force_lbf"] == pytest.approx(res.metrics["draw_weight_lbf"], abs=0.06)
    assert t["brace_mm"] == round(res.draw[0] * 1e3) and t["draw_mm"] == round(res.draw[-1] * 1e3)
    forces = [r["force_lbf"] for r in t["table"]]
    assert forces == sorted(forces)
    st = d["stations"]["both"]
    assert st[0]["s_mm"] == 0 and st[-1]["s_mm"] == pytest.approx(res.assembly.s_nodes[-1] * 1e3, abs=0.1)
    assert st[0]["width_mm"] == pytest.approx(44.0, abs=0.01)            # from the model's width taper
    assert st[0]["thickness_mm"] == pytest.approx(sum(st[0]["layers_mm"]), abs=0.02)


def test_cut_list_masses_match_the_model(glass):
    res, plan = glass
    layers = [r for r in plan.data["cut_list"] if r["part"].startswith("Layer")]
    assert len(layers) == 3
    assert sum(r["mass_g"] for r in layers) == pytest.approx(res.metrics["limb_mass_g"], rel=0.03)
    rows = list(csv.DictReader(io.StringIO(plan.csv)))
    assert len(rows) == len(plan.data["cut_list"])


def test_warnings_and_budget(glass):
    _, plan = glass
    levels = {w["level"] for w in plan.data["warnings"]}
    texts = " ".join(w["text"] for w in plan.data["warnings"])
    assert "caution" in levels and "stop" not in levels and "unconfined limit" in texts   # core caveat
    assert "big step" in texts                                                             # skill fit
    c = plan.data["costs"]
    assert c["low"] <= c["high"] and c["status"] == "over" and c["advice"]
    # a truly overstressed design is a stop
    horn = make_plan(EX / "horn_bow_siyah.json", BuilderProfile(skill="experienced"))
    assert any(w["level"] == "stop" for w in horn.data["warnings"])


def test_currency_conversion():
    a = make_plan(EX / "yew_longbow.json", BuilderProfile(currency="GBP"))
    b = make_plan(EX / "yew_longbow.json", BuilderProfile(currency="USD"))
    assert b.data["costs"]["high"] == pytest.approx(a.data["costs"]["high"] * K.FX["USD"][0], rel=0.02)
    assert "$" in b.html


def test_templates_are_full_size(glass):
    _, plan = glass
    pdf = plan.pdf
    assert pdf.startswith(b"%PDF")
    boxes = re.findall(rb"/MediaBox \[ *0 0 ([\d.]+) ([\d.]+) *\]", pdf)
    W, H = PAPER["A4"]
    pts = sorted({(round(float(a), 1), round(float(b), 1)) for a, b in boxes})
    assert all(sorted(p) == [round(W / 25.4 * 72, 1), round(H / 25.4 * 72, 1)] for p in pts)
    assert len(boxes) >= 6


def test_tile_layout_covers_the_template():
    from bowsim.buildplan import _tiles
    tiles = _tiles((-30, 700, -40, 60), 190, 250)
    xs = [t[0] for t in tiles]
    assert min(xs) <= -30 and max(xs) + 190 >= 700
    assert len(tiles) == tiles[0][4] * tiles[0][5]


def test_html_is_self_contained_and_attributed(glass):
    _, plan = glass
    h = plan.html
    assert h.startswith("<!DOCTYPE html>") and "<script" not in h
    assert "CC BY-SA 4.0" in h and "ODINcommons/IoW-pilot" in h and plan.data["design_id"] in h
    assert "not quotes" in h
    assert h.count("<svg") == 3


def test_pack(tmp_path, glass):
    _, plan = glass
    paths = plan.write(tmp_path / "out")
    assert {p.name for p in paths} == {"plan.html", "templates.pdf", "cutlist.csv", "plan.json", "design.json"}
    assert as_model(json.loads((tmp_path / "out" / "design.json").read_text())).name == plan.data["design"]["name"]
    z = zipfile.ZipFile(io.BytesIO(plan.zip()))
    assert len(z.namelist()) == 5


def test_full_bow_plan_has_both_limbs():
    p = make_plan(EX / "tillered_longbow.json", BuilderProfile(paper="Letter"))
    assert set(p.data["stations"]) == {"upper", "lower"}
    assert "full-bow model" in " ".join(s.get("check", "") for s in p.data["process"])


def test_plan_endpoint():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from bowsim.server import create_app
    c = TestClient(create_app(EX, processes=1))
    m = json.loads((EX / "yew_longbow.json").read_text())
    r = c.post("/api/plan", json={"model": m, "profile": {"budget": 400, "tools": "hand"}})
    assert r.status_code == 200 and r.json()["data"]["design"]["archetype"] == "self"
    assert "<h1>Build plan" in r.json()["html"]
    r = c.post("/api/plan", json={"model": m, "format": "zip"})
    assert r.headers["content-type"] == "application/zip" and r.content[:2] == b"PK"
    assert c.post("/api/plan", json={"model": m, "profile": {"skill": "x"}}).status_code == 422
    assert c.post("/api/plan", json={"model": {"name": 3}}).status_code == 422
