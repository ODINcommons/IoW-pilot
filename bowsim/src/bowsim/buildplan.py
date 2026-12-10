"""Build plans: from a simulated design to a printable plan, full-size templates and a cut list.

``make_plan(model, profile)`` simulates the design and returns a :class:`Plan`:

* ``plan.html``: a self-contained, printable plan (specification, warnings,
  cut list and bill of materials, equipment with alternatives for the builder's
  tool level, the process with alternatives and quality checks tied to the
  simulation's targets, tillering and station tables, indicative costs against
  the budget, sourcing guidance, safety, licence and attribution);
* ``templates.pdf``: full-size (1:1) templates tiled over A4 or Letter with
  alignment crosses and a scale-check bar on every sheet;
* ``cutlist.csv``, ``plan.json`` (all the numbers) and ``design.json``.

The workshop knowledge (equipment, processes, costs, sourcing) is plain data in
:mod:`bowsim.buildknowledge`, meant to be corrected and extended by bowyers.
Costs are indicative ranges, not quotes. Plans are CC BY-SA 4.0, like the rest
of the project: anyone may share, sell or adapt them, with attribution and
under the same licence.
"""

from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import html
import io
import json
import math
import textwrap
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from . import __version__
from . import buildknowledge as K
from .api import as_model, simulate
from .build import resolve_materials
from .materials import MATERIALS, STRING_MATERIALS, get_material
from .model import BowModel

LBF = 4.4482216
MM = 1e-3
PAPER = {"A4": (210.0, 297.0), "Letter": (215.9, 279.4)}
LICENCE = ("This plan is licensed under CC BY-SA 4.0. Share it, adapt it, sell it, build from it: "
           "credit the source and share your changes under the same licence.")
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
S1, S2 = "#257de0", "#f47230"


# ---------------------------------------------------------------- the builder
@dataclass
class BuilderProfile:
    """Who is building, with what, for how much."""
    skill: str = "beginner"          # beginner | some | experienced
    tools: str = "basic_power"       # hand | basic_power | workshop
    budget: Optional[float] = None   # in ``currency``; None = no budget given
    currency: str = "GBP"            # GBP | USD | EUR (indicative conversion)
    paper: str = "A4"                # A4 | Letter
    string: str = "buy"              # buy | make
    region: str = "UK"               # sourcing notes; "" for general

    def __post_init__(self):
        if self.skill not in K.SKILLS:
            raise ValueError(f"skill must be one of {list(K.SKILLS)}")
        if self.tools not in K.TOOL_LEVELS:
            raise ValueError(f"tools must be one of {list(K.TOOL_LEVELS)}")
        if self.currency not in K.FX:
            raise ValueError(f"currency must be one of {list(K.FX)}")
        if self.paper not in PAPER:
            raise ValueError(f"paper must be one of {list(PAPER)}")
        if self.string not in ("buy", "make"):
            raise ValueError("string must be 'buy' or 'make'")
        if self.budget is not None and not self.budget >= 0:
            raise ValueError("budget must be a positive number")


# ---------------------------------------------------------------- classification
def _category(model: BowModel, key: str) -> str:
    if key in model.materials:
        base = model.materials[key].base
        if base and base in MATERIALS:
            return MATERIALS[base].category
        return "modern" if model.materials[key].E_GPa and model.materials[key].E_GPa > 30 else "natural"
    return MATERIALS[key].category if key in MATERIALS else "natural"


def _base_key(model: BowModel, key: str) -> str:
    if key in model.materials and model.materials[key].base:
        return model.materials[key].base
    return key


def classify(model) -> str:
    """The construction family of a design: self, wood_laminate, glass_laminate or composite."""
    model = as_model(model)
    keys = [L.material for L in model.limb.layers]
    base = {_base_key(model, k) for k in keys} - {"hide_glue", "epoxy"}
    if base & {"horn", "sinew"}:
        return "composite"
    if any(_category(model, k) == "modern" for k in keys if _base_key(model, k) not in ("epoxy",)):
        return "glass_laminate"
    if len(base) <= 1 or base <= {"yew_sap", "yew_heart"}:
        return "self"
    return "wood_laminate"


# ---------------------------------------------------------------- geometry helpers
def _limbs(res):
    """[(name, assembly)] for each distinct limb."""
    if res.full_bow:
        return [("upper", res.assembly), ("lower", res.lower_assembly)]
    return [("both", res.assembly)]


def _stations(asm, step_mm=50.0) -> List[dict]:
    s = asm.s_nodes / MM
    pts = list(np.arange(0.0, s[-1], step_mm)) + [s[-1]]
    if len(pts) > 1 and pts[-1] - pts[-2] < 10:
        pts.pop(-2)
    rows = []
    for p in pts:
        lt = [float(np.interp(p, s, asm.layer_thickness[:, i])) / MM for i in range(asm.layer_thickness.shape[1])]
        rows.append({"s_mm": round(float(p), 1), "width_mm": round(float(np.interp(p, s, asm.width)) / MM, 2),
                     "thickness_mm": round(float(np.interp(p, s, asm.thickness)) / MM, 2),
                     "layers_mm": [round(t, 2) for t in lt],
                     "rigid": bool(np.interp(p, s, asm.node_rigid.astype(float)) > 0.5)})
    return rows


def _layer_masses(asm) -> List[float]:
    """Mass of each layer of one limb [g] (width × layer thickness × density along the limb)."""
    s = asm.s_nodes
    out = []
    for i, m in enumerate(asm.layer_materials):
        out.append(float(np.trapezoid(asm.width * asm.layer_thickness[:, i], s) * m.rho * 1e3))
    return out


def _glue_area(asm) -> float:
    """Area of one glue line along one limb [m²]."""
    return float(np.trapezoid(asm.width, asm.s_nodes))


# ---------------------------------------------------------------- the plan data
@dataclass
class Plan:
    data: dict
    html: str = ""
    pdf: bytes = b""
    csv: str = ""
    model: dict = field(default_factory=dict)

    def files(self) -> Dict[str, bytes]:
        return {"plan.html": self.html.encode("utf-8"), "templates.pdf": self.pdf,
                "cutlist.csv": self.csv.encode("utf-8"),
                "plan.json": json.dumps(self.data, indent=2, ensure_ascii=False).encode("utf-8"),
                "design.json": json.dumps(self.model, indent=2, ensure_ascii=False).encode("utf-8")}

    def write(self, out_dir) -> List[Path]:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = []
        for name, data in self.files().items():
            p = out / name
            p.write_bytes(data)
            paths.append(p)
        return paths

    def zip(self) -> bytes:
        buf = io.BytesIO()
        stem = _slug(self.data["design"]["name"])
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in self.files().items():
                z.writestr(f"{stem}-plan/{name}", data)
        return buf.getvalue()


def _slug(s: str) -> str:
    out = "".join(c.lower() if c.isalnum() else "-" for c in s)
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")[:60] or "bow"


def _money(gbp: float, cur: str) -> float:
    return gbp * K.FX[cur][0]


def _fmt_money(v: float, cur: str) -> str:
    return f"{K.FX[cur][1]}{v:,.0f}"


def _cost_line(key: str, qty: float, cur: str, note: str = "") -> dict:
    name, unit, lo, hi = K.COSTS[key]
    return {"key": key, "item": name, "unit": unit, "qty": round(qty, 2),
            "low": round(_money(lo * qty, cur)), "high": round(_money(hi * qty, cur)), "note": note}


_MAT_COST = {"yew_heart": "yew_stave", "yew_sap": "yew_stave", "osage": "osage_stave",
             "hard_maple": "wood_lam", "bamboo": "bamboo", "e_glass": "bow_glass", "s_glass": "bow_glass",
             "r_glass": "bow_glass", "carbon_sm": "carbon", "carbon_im": "carbon", "carbon_hm": "carbon",
             "carbon_45": "carbon"}


def _cut_list(model, res, arche) -> tuple[list, list]:
    """(cut list rows, material cost lines in GBP-convertible form)."""
    limbs = _limbs(res)
    asm = res.assembly
    riser_mm = model.riser.length_mm
    limb_len = {n: a.s_nodes[-1] / MM for n, a in limbs}
    L_total = riser_mm + (sum(limb_len.values()) if res.full_bow else 2 * limb_len["both"])
    n_per = 1 if res.full_bow else 2
    wmax = max(a.width.max() for _, a in limbs) / MM
    rows, costs = [], []
    masses = {n: _layer_masses(a) for n, a in limbs}
    mass_of = lambda i: sum(masses[n][i] * (1 if res.full_bow else 2) for n, _ in limbs)
    keys = [L.material for L in model.limb.layers]

    def tmax(i):
        return max(a.layer_thickness[:, i].max() for _, a in limbs) / MM

    def tmin(i):
        return min(a.layer_thickness[~a.node_rigid, i].min() if (~a.node_rigid).any()
                   else a.layer_thickness[:, i].min() for _, a in limbs) / MM

    def row(part, key, qty, length, width, thick, mass, notes=""):
        mat = get_material(key, resolve_materials(model))
        rows.append({"part": part, "material": mat.name, "key": key, "qty": qty,
                     "length_mm": round(length), "width_mm": round(width, 1), "thickness_mm": thick,
                     "mass_g": round(mass), "notes": notes})

    if arche == "self":
        main = _base_key(model, keys[-1])
        tt = sum(tmax(i) for i in range(len(keys)))
        note = ""
        if set(map(lambda k: _base_key(model, k), keys)) == {"yew_sap", "yew_heart"}:
            note = (f"Sapwood on the back about {tmax(0):.1f} mm thick at the handle end; heartwood belly. "
                    "Reduce the sapwood to this by following one growth ring.")
        row("Stave or board (whole bow)", keys[-1], 1, L_total + 100, max(wmax, model.riser.grip_width_mm) + 10,
            f"at least {max(tt, model.riser.grip_width_mm * 1.2) + 10:.0f}", sum(mass_of(i) for i in range(len(keys))),
            note or "Oversize blank: the handle needs extra depth.")
        costs.append(_cost_line(_MAT_COST.get(main, "hardwood_board") if main in ("yew_heart", "yew_sap", "osage")
                                else "hardwood_board", 1, "GBP"))
    else:
        for i, k in enumerate(keys):
            bk = _base_key(model, k)
            if arche == "composite" and bk == "sinew":
                m = mass_of(i)
                row("Sinew backing (both limbs)", k, 1, 0, 0, f"{tmax(i):.1f}–{tmin(i):.1f}", m,
                    f"Buy about {1.5 * m:.0f} g of dried sinew to allow for waste; lay in coats.")
                costs.append(_cost_line("sinew", 1.5 * m / 100, "GBP"))
                costs.append(_cost_line("hide_glue", max(1, round(m / 400)), "GBP", "for sinew and joints"))
                continue
            if arche == "composite" and bk == "horn":
                row("Horn belly plate", k, 2 if not res.full_bow else 1, max(limb_len.values()) + 40, wmax + 4,
                    f"{tmax(i):.1f}–{tmin(i):.1f}", mass_of(i) / 2, "One plate per limb, fitted to the core.")
                costs.append(_cost_line("horn", 2, "GBP"))
                continue
            whole = arche == "wood_laminate"
            length = L_total + 50 if whole else max(limb_len.values()) + 100
            qty = 1 if whole else 2
            th = f"{tmax(i):.2f}" if abs(tmax(i) - tmin(i)) < 0.05 else f"{tmax(i):.2f} → {tmin(i):.2f} (taper)"
            part = f"Layer {i} ({_position(i, len(keys))})"
            row(part, k, qty, length, wmax + 6, th, mass_of(i),
                "Taper to the station table." if "taper" in th else "")
            ck = _MAT_COST.get(bk, "wood_lam")
            if ck == "wood_lam" and "taper" in th and arche == "glass_laminate":
                ck = "tapered_lam"
            costs.append(_cost_line(ck, qty * length / 1000, "GBP", part.lower()))
        if arche in ("glass_laminate", "composite", "wood_laminate") and riser_mm > 60:
            depth = model.riser.grip_width_mm * 1.618 + 25
            rows.append({"part": "Riser (handle) block", "material": "Hardwood (stable, close-grained)", "key": "",
                         "qty": 1, "length_mm": round(riser_mm + 20), "width_mm": round(max(wmax, 30) + 10, 1),
                         "thickness_mm": f"{depth:.0f}", "mass_g": 0,
                         "notes": "Shape to the riser template; the arrow shelf sits just above the grip."})
            costs.append(_cost_line("riser_block", 1, "GBP"))
        if arche == "glass_laminate":
            glue_lines = len(keys) - 1 + 1     # between layers, plus the riser joint allowance
            area = sum(_glue_area(a) for _, a in limbs) * (1 if res.full_bow else 2) * glue_lines
            grams = area * 0.3e-3 * 1150 * 1e3 * 2.0        # 0.3 mm film, ×2 for waste and mixing
            kits = max(1, math.ceil(grams / 500))
            rows.append({"part": "Laminating epoxy", "material": "Bow-rated laminating epoxy", "key": "epoxy",
                         "qty": kits, "length_mm": 0, "width_mm": 0, "thickness_mm": "",
                         "mass_g": round(grams), "notes": f"About {grams:.0f} g mixed, including waste."})
            costs.append(_cost_line("epoxy", kits, "GBP"))
        if arche == "wood_laminate":
            costs.append(_cost_line("epoxy", 1, "GBP", "or a waterproof wood glue"))
    if arche == "composite" and model.limb.siyah is not None:
        sy = model.limb.siyah
        rows.append({"part": "Siyah (ear) blanks", "material": "Dense hardwood", "key": "", "qty": 2,
                     "length_mm": round(sy.length_mm + 60), "width_mm": round(wmax + 6, 1), "thickness_mm": "25",
                     "mass_g": round(sy.mass_g), "notes": f"Finished mass about {sy.mass_g:.0f} g each; spliced to the core at {sy.angle_deg:.0f}°."})
    return rows, costs


def _tillering(res, model) -> dict:
    x = np.asarray(res.draw) / MM
    F = np.asarray(res.force)
    b, D = x[0], x[-1]
    pts = list(np.arange(math.ceil(b / 50) * 50, D, 50)) + [D]
    table = [{"draw_mm": round(float(p)), "draw_in": round(float(p) / 25.4, 1),
              "force_lbf": round(float(np.interp(p, x, F)) / LBF, 1),
              "force_kg": round(float(np.interp(p, x, F)) / 9.80665, 1)} for p in pts]
    stages = []
    for f in (0.25, 0.5, 0.75, 1.0):
        p = b + f * (D - b)
        stages.append({"fraction": f, "draw_mm": round(float(p)),
                       "force_lbf": round(float(np.interp(p, x, F)) / LBF, 1),
                       "force_kg": round(float(np.interp(p, x, F)) / 9.80665, 1)})
    return {"brace_mm": round(b), "draw_mm": round(D), "table": table, "stages": stages}


def _warnings(model, res, arche, profile, tiller) -> List[dict]:
    m, out = res.metrics, []
    layers = m.get("layers") or []
    keys = [L.material for L in model.limb.layers]
    over = [L for L in layers if L.get("utilisation", 0) > 1.0]
    if over:
        cores = all(0 < L["layer"] < len(keys) - 1 and _category(model, keys[L["layer"]]) == "natural"
                    for L in over) and arche == "glass_laminate"
        names = ", ".join(f"layer {L['layer']} ({L['material']}) {L['utilisation'] * 100:.0f} %" for L in over)
        if cores:
            out.append({"level": "caution", "text":
                        f"Wood core flagged over its limit ({names}). bowsim checks a core between glass or carbon "
                        "against its unconfined limit, which is conservative (see the wiki: materials). Many bows "
                        "built like this survive, but the safest course is to optimise the design with the core "
                        "within its limit before building."})
        else:
            out.append({"level": "stop", "text":
                        f"Do not build this design as it is: {names} of the working limit. Optimise it with the "
                        "stress constraint on (Optimise tab, or bowsim optimize), then make a new plan."})
    dyn = m.get("max_stress_utilisation_dynamic")
    if dyn is not None and dyn > 1.1 and not over:
        out.append({"level": "stop", "text": f"Stress in the shot reaches {dyn * 100:.0f} % of the limit."})
    if m.get("lateral_stability_ok") is False:
        out.append({"level": "stop", "text": "Some of the limb is narrower than it is thick and may twist sideways. "
                                             "Widen it there."})
    if m.get("braced_stable") is False:
        out.append({"level": "stop", "text": "The braced bow is not stable (the limbs may flip). Revise the design."})
    a = K.ARCHETYPES[arche]
    rank = list(K.SKILLS)
    if rank.index(profile.skill) < rank.index(a["min_skill"]):
        out.append({"level": "caution", "text":
                    f"A {a['name'].lower()} is a big step for a {K.SKILLS[profile.skill]}. Consider building a "
                    "simple self bow first, or find a course or mentor."})
    dw = m.get("draw_weight_lbf") or 0
    if dw > 50:
        out.append({"level": "caution", "text": f"{dw:.0f} lbf is a heavy bow: tiller, brace and test it with extra care."})
    gr_per_lbf = model.arrow.mass_g * 15.432 / max(dw, 1)
    if gr_per_lbf < 6:
        out.append({"level": "caution", "text":
                    f"The design's arrow is light for the draw weight ({gr_per_lbf:.1f} grains per lbf; aim for at "
                    "least 6–8, more for wooden bows)."})
    for w in res.warnings:
        if "overstressed" not in w:
            out.append({"level": "note", "text": w})
    return out


def _costs(cut_costs, arche, profile) -> dict:
    lines = [dict(c) for c in cut_costs]
    lines.append(_cost_line("string_make" if profile.string == "make" else "string_buy", 1, "GBP"))
    lines.append(_cost_line("finish", 1, "GBP"))
    lines.append(_cost_line("arrows", 1, "GBP", "optional: you may already have arrows"))
    equip = []
    seen = set()
    for e in K.EQUIPMENT[arche]:
        k = e.get("cost")
        if k and k not in seen:
            seen.add(k)
            if k == "hand_kit" and profile.tools == "workshop":
                continue
            equip.append(_cost_line(k, 1, "GBP", "make or buy; skip if you have one"))
    cur = profile.currency
    for L in lines + equip:     # convert after building (cost lines were made in GBP)
        L["low"], L["high"] = round(_money(L["low"], cur)), round(_money(L["high"], cur))
    lo = sum(L["low"] for L in lines + equip)
    hi = sum(L["high"] for L in lines + equip)
    status, advice = "none", []
    if profile.budget is not None:
        b = profile.budget
        status = "within" if b >= hi else "tight" if b >= lo else "over"
        if status != "within":
            advice = ["Borrow tools from a makerspace, men's shed or club instead of buying them.",
                      "Make the tillering tree, stringer and form from scrap.",
                      "Skip the arrows line if you already shoot."]
            if profile.string == "make":
                advice.append("Buy one ready-made string: making your own pays off only over several strings.")
            if arche != "self":
                advice.append("A board self bow from a hardwood board is the cheapest way to start.")
    return {"currency": cur, "symbol": K.FX[cur][1], "materials": lines, "equipment": equip,
            "low": lo, "high": hi, "budget": profile.budget, "status": status, "advice": advice,
            "as_of": K.COSTS_AS_OF}


def _position(i: int, n: int) -> str:
    return "back" if i == 0 else "belly" if i == n - 1 else f"core layer {i}"


def _fill(text: str, ctx: dict) -> str:
    class D(dict):
        def __missing__(self, k):
            return "{" + k + "}"
    return text.format_map(D(ctx))


def make_plan(model, profile: BuilderProfile | dict | None = None, res=None) -> Plan:
    """Simulate a design (unless ``res`` is given) and build its plan for a builder."""
    model = as_model(model)
    if isinstance(profile, dict):
        profile = BuilderProfile(**profile)
    profile = profile or BuilderProfile()
    if res is None:
        res = simulate(model, dynamics=True)
    m = res.metrics
    arche = classify(model)
    till = _tillering(res, model)
    cut, cut_costs = _cut_list(model, res, arche)
    costs = _costs(cut_costs, arche, profile)
    limbs = _limbs(res)
    stations = {n: _stations(a) for n, a in limbs}
    model_json = model.model_dump(mode="json")
    digest = hashlib.sha1(json.dumps(model_json, sort_keys=True).encode()).hexdigest()[:10]
    layer_names = [get_material(L.material, resolve_materials(model)).name for L in model.limb.layers]
    if res.full_bow and m.get("tiller_mm") is not None:
        tiller_target = f"{m['tiller_mm']:+.1f} mm (from the full-bow model)"
    else:
        tiller_target = "a small positive tiller, typically 0 to +6 mm (run the full-bow model for a precise target)"
    nock_text = (f"{model.asymmetry.nock_height_mm:.0f} mm above square" if model.asymmetry is not None
                 else "start 6–12 mm above square to the rest, then tune by shooting")
    s_mat = STRING_MATERIALS[model.string.material].name if model.string.material in STRING_MATERIALS \
        else model.string.material
    string_line = (f"Make a {model.string.strands}-strand {s_mat} string (Flemish twist or endless loop) "
                   f"to {m.get('string_length_mm', 0):.0f} mm nock to nock." if profile.string == "make" else
                   f"Order a {model.string.strands}-strand {s_mat} string, {m.get('string_length_mm', 0):.0f} mm "
                   "nock to nock (give the supplier this length and the bow's draw weight).")
    if model.string.material in ("fastflight", "kevlar") and arche in ("self", "wood_laminate", "composite"):
        string_line += " Low-stretch strings are hard on traditional bows: Dacron is the safer choice."
    st = till["stages"]
    ctx = {"stave_mm": round(model.riser.length_mm + 2 * max(a.s_nodes[-1] for _, a in limbs) / MM + 100),
           "stage1_mm": st[0]["draw_mm"], "stage1_lbf": st[0]["force_lbf"], "stage1_kg": st[0]["force_kg"],
           "brace_mm": till["brace_mm"], "draw_mm": till["draw_mm"],
           "dw_lbf": f"{m['draw_weight_lbf']:.1f}", "tiller_target": tiller_target,
           "string_mm": f"{m.get('string_length_mm', 0):.0f}", "string_line": string_line,
           "arrow_g": f"{model.arrow.mass_g:g}",
           "v_ms": f"{m['arrow_velocity_m_s']:.1f}" if m.get("arrow_velocity_m_s") else "n/a",
           "v_fps": f"{m['arrow_velocity_fps']:.0f}" if m.get("arrow_velocity_fps") else "n/a",
           "riser_mm": f"{model.riser.length_mm:.0f}", "grip_mm": f"{model.riser.grip_width_mm:.0f}",
           "layers_text": ", ".join(f"layer {i}: {n}" for i, n in enumerate(layer_names)),
           "glass_text": ", ".join(f"{_position(i, len(layer_names))} {stations[limbs[0][0]][0]['layers_mm'][i]:.2f} mm"
                                   for i, L in enumerate(model.limb.layers) if _category(model, L.material) == "modern"),
           "nock_text": nock_text,
           "siyah_mm": f"{model.limb.siyah.length_mm:.0f}" if model.limb.siyah else "-",
           "siyah_deg": f"{model.limb.siyah.angle_deg:.0f}" if model.limb.siyah else "-",
           "sinew_mm": next((f"{r['thickness_mm']}" for r in cut if r["key"] == "sinew"), "-")}
    processes = [{k: _fill(v, ctx) if isinstance(v, str) else v for k, v in step.items()}
                 for step in K.PROCESSES[arche]]
    equipment = []
    for e in K.EQUIPMENT[arche]:
        opts = e["options"]
        order = list(K.TOOL_LEVELS)
        pick = None
        for lvl in order[:order.index(profile.tools) + 1][::-1]:
            if lvl in opts:
                pick = opts[lvl]
                break
        pick = pick or next(iter(opts.values()))
        others = [f"With {K.TOOL_LEVELS[l]}: {v}" for l, v in opts.items() if v != pick]
        alt = "; ".join(others + ([e["alternatives"]] if e.get("alternatives") else []))
        equipment.append({"item": e["item"], "purpose": e["purpose"], "yours": pick, "alternatives": alt})
    data = {
        "generated": _dt.date.today().isoformat(), "bowsim_version": __version__, "design_id": digest,
        "design": {"name": model.name, "archetype": arche, "archetype_name": K.ARCHETYPES[arche]["name"],
                   "summary": K.ARCHETYPES[arche]["summary"], "difficulty": K.ARCHETYPES[arche]["difficulty"],
                   "time": K.ARCHETYPES[arche]["time"], "layers": layer_names},
        "profile": asdict(profile),
        "spec": {k: m.get(k) for k in (
            "draw_weight_lbf", "draw_length_mm", "brace_height_mm", "stored_energy_J", "arrow_velocity_m_s",
            "arrow_velocity_fps", "efficiency", "max_stress_utilisation", "max_stress_utilisation_dynamic",
            "limb_mass_g", "max_width_mm", "max_thickness_mm", "string_length_mm", "tiller_mm")}
                | {"arrow_mass_g": model.arrow.mass_g, "riser_length_mm": model.riser.length_mm,
                   "string": f"{model.string.strands} strands, {s_mat}",
                   "bow_length_mm": round(model.riser.length_mm + (sum(a.s_nodes[-1] for _, a in limbs) if res.full_bow
                                          else 2 * limbs[0][1].s_nodes[-1]) / MM)},
        "warnings": _warnings(model, res, arche, profile, till),
        "cut_list": cut, "costs": costs, "equipment": equipment, "process": processes,
        "tillering": till, "stations": stations,
        "sourcing": [{"category": c, "where": w} for c, w in K.SOURCING],
        "region_notes": K.REGION_NOTES.get(profile.region, []) + K.REGION_NOTES[""],
        "licence": LICENCE,
    }
    plan = Plan(data=_clean(data), model=model_json)
    plan.csv = _csv(cut)
    plan.pdf = templates_pdf(res, model, data, profile.paper)
    plan.html = plan_html(data, _figures(res, data))
    return plan


def _clean(o):
    from .webdata import clean
    return clean(o)


def _csv(rows) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["part", "material", "key", "qty", "length_mm", "width_mm",
                                        "thickness_mm", "mass_g", "notes"])
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


# ---------------------------------------------------------------- figures for the plan
def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"svg.fonttype": "none", "font.family": "sans-serif", "font.size": 9,
                         "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2,
                         "ytick.color": INK2, "axes.grid": True, "grid.color": GRID,
                         "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False})
    return plt


def _svg(fig) -> str:
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", metadata={"Date": None})
    s = buf.getvalue()
    return s[s.find("<svg"):]


def _figures(res, data) -> Dict[str, str]:
    from .plotting import _limbs as limb_getters, _limb_lines, _string_full
    plt = _plt()
    figs = {}
    # side view
    fig, ax = plt.subplots(figsize=(3.4, 5.0))
    ax.grid(False); ax.set_axis_off()
    for st, col, lw, ls in ((res.unbraced, AXIS, 1.0, "-"), (res.braced, S1, 2.0, "-"),
                            (res.states[-1], INK2, 1.0, (0, (4, 3)))):
        for a_, getu, sg in limb_getters(res):
            back, _ = _limb_lines(a_, getu(st), sg)
            ax.plot(back[:, 0], back[:, 1], color=col, lw=lw, ls=ls)
        s = _string_full(st)
        if s is not None and st is not res.unbraced:
            ax.plot(s[:, 0], s[:, 1], color=col, lw=0.7, ls=ls)
    rx, ry = res.assembly.riser.outline()
    ax.fill(np.concatenate([rx, rx[::-1]]), np.concatenate([ry, -ry[::-1]]), color="#d8ccb4", lw=0)
    ax.set_aspect("equal")
    ax.set_title("Unstrung (grey), braced (blue), full draw (dashed)", fontsize=9, color=INK, loc="left")
    figs["side"] = _svg(fig); plt.close(fig)
    # force-draw with tillering checkpoints
    t = data["tillering"]
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    x = np.asarray(res.draw) / MM
    ax.plot(x, np.asarray(res.force) / LBF, color=S1, lw=2)
    for sgt in t["stages"]:
        ax.plot(sgt["draw_mm"], sgt["force_lbf"], "o", color=S2, ms=6)
        ax.annotate(f"{sgt['force_lbf']:.0f} lbf", (sgt["draw_mm"], sgt["force_lbf"]), xytext=(-6, 7),
                    textcoords="offset points", ha="right", fontsize=8.5, color=INK)
    ax.set_xlabel("draw: grip to string [mm]"); ax.set_ylabel("force [lbf]")
    ax.set_ylim(bottom=0)
    ax.set_title("Tillering targets: the force at each stage (orange)", fontsize=9, color=INK, loc="left")
    figs["force"] = _svg(fig); plt.close(fig)
    # tapers: width and thickness, two panels (no dual axis)
    fig, axs = plt.subplots(2, 1, figsize=(5.2, 3.6), sharex=True, layout="constrained")
    for i, (name, a) in enumerate(_limbs(res)):
        s = a.s_nodes / MM
        c = [S1, S2][i]
        lab = {"both": None, "upper": "upper limb", "lower": "lower limb"}[name]
        axs[0].plot(s, a.width / MM, color=c, lw=2, label=lab)
        axs[1].plot(s, a.thickness / MM, color=c, lw=2, label=lab)
    axs[0].set_ylabel("width [mm]"); axs[1].set_ylabel("thickness [mm]")
    axs[1].set_xlabel("distance along the limb from the riser [mm]")
    axs[0].set_ylim(bottom=0); axs[1].set_ylim(bottom=0)
    if res.full_bow:
        axs[0].legend(fontsize=8)
    axs[0].set_title("Limb tapers (the station table gives the numbers)", fontsize=9, color=INK, loc="left")
    figs["taper"] = _svg(fig); plt.close(fig)
    return figs


# ---------------------------------------------------------------- full-size templates (PDF)
def _template_shapes(res, model, arche: str = "self") -> List[dict]:
    """Templates in millimetres: each {title, note, draw(ax), bounds}."""
    out = []
    for name, a in _limbs(res):
        lname = {"both": "limb (make two)", "upper": "upper limb", "lower": "lower limb"}[name]
        back = a.X0 / MM
        psi = a.psi0
        nb = np.stack([np.sin(psi), -np.cos(psi)], 1)
        belly = back + (a.thickness / MM)[:, None] * nb
        # template frame: u along the bow (y), v toward the target (-x): back on top
        U = lambda P: np.stack([P[:, 1], -P[:, 0]], 1)
        bk, bl = U(back), U(belly)
        rx, ry = a.riser.outline()
        rr = U(np.stack([rx, ry], 1) / MM)
        s = a.s_nodes / MM
        rigid = a.node_rigid

        def draw_side(ax, bk=bk, bl=bl, rr=rr, s=s, rigid=rigid):
            ax.fill(rr[:, 0], rr[:, 1], color="#eee6d6", lw=0.6, ec=INK2)
            ax.plot(bk[:, 0], bk[:, 1], color=INK, lw=0.8)
            ax.plot(bl[:, 0], bl[:, 1], color=INK, lw=0.8)
            ax.plot([bk[0, 0], bl[0, 0]], [bk[0, 1], bl[0, 1]], color=INK, lw=0.8)
            ax.plot([bk[-1, 0], bl[-1, 0]], [bk[-1, 1], bl[-1, 1]], color=INK, lw=0.8)
            if rigid.any():
                idx = np.where(rigid)[0]
                ax.plot(bk[idx, 0], bk[idx, 1], color=S2, lw=2.2)
                k = idx[len(idx) // 2]
                ax.annotate("rigid ear (siyah)", bk[k], xytext=(0, 14), textcoords="offset points",
                            fontsize=7, color=INK, ha="center")
            ax.axhline(0, color=AXIS, lw=0.5, ls=(0, (6, 4)))
            ax.text(5, 2, "line through the grip pivot (square to the string)", fontsize=6, color=INK2)
            for p in list(np.arange(0, s[-1], 50)) + [s[-1]]:
                i = int(np.argmin(np.abs(s - p)))
                d = bk[i] - bl[i]
                d = d / (np.hypot(*d) + 1e-12) * 5
                ax.plot([bk[i, 0], bk[i, 0] + d[0]], [bk[i, 1], bk[i, 1] + d[1]], color=INK, lw=0.6)
                ax.text(bk[i, 0] + 2.2 * d[0], bk[i, 1] + 2.2 * d[1], f"{p:.0f}", fontsize=6, color=INK2,
                        ha="center", va="center")
            ax.annotate("riser pocket: limb starts (station 0)", bk[0], xytext=(-10, 28),
                        textcoords="offset points", fontsize=7, color=INK, ha="right",
                        arrowprops=dict(arrowstyle="-", color=INK2, lw=0.5))
            ax.text(bk[-1, 0], bk[-1, 1] + 12, "tip", fontsize=7, color=INK, ha="center")

        # a self bow's handle is part of the stave; other bows only need the pocket end of the riser
        pts = np.vstack([bk, bl, rr, [[0, 0]]]) if arche in ("self", "wood_laminate") else \
            np.vstack([bk, bl, [[bk[0, 0] - 40, 0]]])
        out.append({"title": f"Side profile, {lname}",
                    "note": "Unstrung shape at 1:1. Back on top. Numbers: distance along the limb from the riser "
                            "pocket [mm], matching the station table. For a laminated bow this is the form line.",
                    "draw": draw_side, "bounds": (pts[:, 0].min() - 15, pts[:, 0].max() + 15,
                                                  pts[:, 1].min() - 25, pts[:, 1].max() + 30)})
        w = a.width / MM
        handle = model.riser.length_mm / 2 if arche in ("self", "wood_laminate") else 0.0

        def draw_plan(ax, s=s, w=w, rigid=rigid, handle=handle):
            ax.plot(s, w / 2, color=INK, lw=0.8)
            ax.plot(s, -w / 2, color=INK, lw=0.8)
            ax.plot([s[-1], s[-1]], [-w[-1] / 2, w[-1] / 2], color=INK, lw=0.8)
            ax.axhline(0, color=INK2, lw=0.5, ls=(0, (8, 3, 2, 3)))
            gw = model.riser.grip_width_mm
            if handle > 0:
                ax.plot([-handle, 0, 0, -handle], [gw / 2, gw / 2, -gw / 2, -gw / 2], color=INK2, lw=0.6,
                        ls=(0, (3, 2)))
                ax.text(-handle / 2, gw / 2 + 3, "handle / riser (half)", fontsize=6.5, color=INK2, ha="center")
            else:
                ax.text(-3, 0, "riser end", fontsize=6.5, color=INK2, ha="right", va="center")
            for p in list(np.arange(0, s[-1], 50)) + [s[-1]]:
                wi = float(np.interp(p, s, w))
                ax.plot([p, p], [-wi / 2 - 3, wi / 2 + 3], color=INK, lw=0.4)
                ax.text(p, wi / 2 + 4, f"{p:.0f}", fontsize=6, color=INK2, ha="center")
                ax.text(p, -wi / 2 - 6, f"{wi:.1f}", fontsize=6, color=INK, ha="center")
            ax.text(0, -max(w) / 2 - 14, "station [mm] above, width [mm] below", fontsize=6.5, color=INK2)

        out.append({"title": f"Plan view (width), {lname}",
                    "note": "The limb laid flat, back view, at 1:1, from the riser pocket to the tip. "
                            "Cut to the outline; the centreline goes down the middle of the back.",
                    "draw": draw_plan, "bounds": (-handle - 25, s[-1] + 15, -max(w) / 2 - 20, max(w) / 2 + 15)})
    if model.riser.length_mm > 60:
        a = res.assembly
        rx, ry = a.riser.outline()
        R = np.stack([np.concatenate([ry, -ry[::-1]]), -np.concatenate([rx, rx[::-1]])], 1) / MM

        def draw_riser(ax, R=R):
            ax.fill(R[:, 0], R[:, 1], color="#eee6d6", ec=INK, lw=0.8)
            ax.plot([0], [0], "+", color=INK, ms=10)
            ax.text(0, -8, "grip pivot", fontsize=7, ha="center", color=INK)
            ax.axvline(0, color=AXIS, lw=0.5, ls=(0, (6, 4)))
        out.append({"title": "Riser (handle), side view",
                    "note": "Indicative outline: overall length, pocket positions and grip depth at 1:1. "
                            "Shape the handle to fit your hand; keep the length and pocket positions.",
                    "draw": draw_riser, "bounds": (R[:, 0].min() - 20, R[:, 0].max() + 20,
                                                   R[:, 1].min() - 20, R[:, 1].max() + 20)})
    return out


def _tiles(bounds, cw, ch, ov=15.0):
    x0, x1, y0, y1 = bounds
    nx = max(1, math.ceil((x1 - x0 - ov) / (cw - ov)))
    ny = max(1, math.ceil((y1 - y0 - ov) / (ch - ov)))
    # centre the tiled area on the template
    tx = nx * (cw - ov) + ov
    ty = ny * (ch - ov) + ov
    ox, oy = x0 - (tx - (x1 - x0)) / 2, y0 - (ty - (y1 - y0)) / 2
    return [(ox + i * (cw - ov), oy + j * (ch - ov), i, j, nx, ny) for j in range(ny - 1, -1, -1) for i in range(nx)]


def templates_pdf(res, model, data, paper: str = "A4") -> bytes:
    """Full-size templates, tiled over sheets of ``paper`` with overlap and alignment crosses."""
    plt = _plt()
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.patches import Rectangle
    plt.rcParams.update({"axes.grid": False})
    margin, foot = 10.0, 16.0
    shapes = _template_shapes(res, model, data["design"]["archetype"])
    buf = io.BytesIO()
    name = data["design"]["name"]
    footer = f"bowsim {data['bowsim_version']} · {name} · design {data['design_id']} · CC BY-SA 4.0"

    def page(W, H):
        fig = plt.figure(figsize=(W / 25.4, H / 25.4))
        over = fig.add_axes([0, 0, 1, 1]); over.set_xlim(0, W); over.set_ylim(0, H); over.axis("off")
        return fig, over

    def scale_bar(over, x, y):
        over.plot([x, x + 100], [y, y], color=INK, lw=1.2)
        for k in range(11):
            over.plot([x + 10 * k, x + 10 * k], [y, y + (3 if k % 5 else 5)], color=INK, lw=0.6)
        over.text(x + 104, y, "100 mm: check with a ruler before cutting", fontsize=6.5, va="center", color=INK)

    with PdfPages(buf, metadata={"Title": f"Templates: {name}", "Creator": f"bowsim {__version__}",
                                 "Subject": "Full-size bow templates. CC BY-SA 4.0"}) as pdf:
        # plan the tiling: pick the orientation with fewer sheets for each template
        layouts = []
        for sh in shapes:
            best = None
            for W, H in (PAPER[paper], PAPER[paper][::-1]):
                cw, ch = W - 2 * margin, H - 2 * margin - foot
                tl = _tiles(sh["bounds"], cw, ch)
                if best is None or len(tl) < len(best[2]):
                    best = (W, H, tl)
            layouts.append(best)
        # cover sheet
        W, H = PAPER[paper]
        fig, over = page(W, H)
        y = H - 20
        over.text(margin, y, f"Full-size templates: {name}", fontsize=13, color=INK, weight="bold"); y -= 9
        over.text(margin, y, f"{data['design']['archetype_name']} · generated {data['generated']} by bowsim "
                              f"{data['bowsim_version']}", fontsize=8, color=INK2); y -= 12
        for line in ["How to print and assemble:",
                     f"1. Print at 100 % / actual size on {paper} paper. Turn OFF 'fit to page' or 'scale to fit'.",
                     "2. Measure the 100 mm bar on every sheet with a ruler. If it is not exactly 100 mm, fix the",
                     "    printer settings and print again. Never cut wood from a scaled template.",
                     "3. Trim one edge of each overlapping pair and lay the sheets so the + crosses coincide.",
                     "    Crosses sit every 50 mm on a common grid; their small labels give the position in mm.",
                     "4. Tape the sheets together, then glue or trace the template onto card, MDF or the wood."]:
            over.text(margin, y, line, fontsize=8.5, color=INK, weight="bold" if line.endswith(":") else None)
            y -= 6
        y -= 6
        over.text(margin, y, "Templates in this file:", fontsize=8.5, color=INK, weight="bold"); y -= 6
        for sh, (pw, ph, tl) in zip(shapes, layouts):
            nx, ny = tl[0][4], tl[0][5]
            orient = "landscape" if pw > ph else "portrait"
            over.text(margin + 4, y, f"• {sh['title']}: {len(tl)} sheet{'s' if len(tl) > 1 else ''} "
                                     f"({nx} across × {ny} down, {orient})", fontsize=8.5, color=INK)
            y -= 6
        over.text(margin + 4, y, "• Station table and tillering targets (last pages)", fontsize=8.5, color=INK)
        y -= 12
        for wline in data["warnings"]:
            if wline["level"] == "stop":
                over.text(margin, y, "WARNING: " + wline["text"][:110], fontsize=8, color="#dc3c3d"); y -= 6
        scale_bar(over, margin, margin + 8)
        over.text(margin, margin, footer + ". " + LICENCE[:95] + "…", fontsize=5.5, color=INK2)
        pdf.savefig(fig); plt.close(fig)
        # template sheets
        for sh, (W, H, tl) in zip(shapes, layouts):
            cw, ch = W - 2 * margin, H - 2 * margin - foot
            for k, (x0, y0, i, j, nx, ny) in enumerate(tl, 1):
                fig, over = page(W, H)
                ax = fig.add_axes([margin / W, (margin + foot) / H, cw / W, ch / H])
                ax.set_xlim(x0, x0 + cw); ax.set_ylim(y0, y0 + ch); ax.axis("off")
                sh["draw"](ax)
                for art in ax.texts:            # labels outside this sheet belong to the next one
                    art.set_clip_on(True)
                gx = np.arange(math.floor(x0 / 50) * 50, x0 + cw + 1, 50)
                gy = np.arange(math.floor(y0 / 50) * 50, y0 + ch + 1, 50)
                for X in gx:
                    for Y in gy:
                        ax.plot([X - 2.5, X + 2.5], [Y, Y], color=AXIS, lw=0.4)
                        ax.plot([X, X], [Y - 2.5, Y + 2.5], color=AXIS, lw=0.4)
                        if X % 100 == 0 and Y % 100 == 0:
                            ax.text(X + 1, Y + 1, f"{X:.0f},{Y:.0f}", fontsize=4, color=AXIS)
                over.add_patch(Rectangle((margin, margin + foot), cw, ch, fill=False, ec=AXIS, lw=0.4))
                over.text(margin, H - margin + 2, f"{sh['title']}  ·  sheet {k} of {len(tl)} "
                                                  f"(column {i + 1} of {nx}, row {ny - j} of {ny})",
                          fontsize=8, color=INK, weight="bold")
                for n_, line in enumerate(textwrap.wrap(sh["note"], 150)[:2]):
                    over.text(margin, margin + foot - 4 - 3 * n_, line, fontsize=6, color=INK2)
                scale_bar(over, margin, margin + 6)
                over.text(W - margin, margin, footer, fontsize=5, color=INK2, ha="right")
                pdf.savefig(fig); plt.close(fig)
        # tables
        for title, head, rows in _pdf_tables(data):
            per = 40
            for c in range(0, max(1, len(rows)), per):
                fig, over = page(W, H)
                over.text(margin, H - 20, title, fontsize=12, color=INK, weight="bold")
                ytab = H - 32
                col_w = (W - 2 * margin) / len(head)
                for n, hd in enumerate(head):
                    over.text(margin + n * col_w, ytab, hd, fontsize=7, color=INK2, weight="bold")
                for r_i, r in enumerate(rows[c:c + per]):
                    yy = ytab - 6 * (r_i + 1)
                    for n, v in enumerate(r):
                        over.text(margin + n * col_w, yy, str(v), fontsize=7.5, color=INK)
                over.text(margin, margin, footer, fontsize=5.5, color=INK2)
                pdf.savefig(fig); plt.close(fig)
    return buf.getvalue()


def _pdf_tables(data):
    out = []
    n_layers = len(data["design"]["layers"])
    for limb, rows in data["stations"].items():
        nm = {"both": "both limbs", "upper": "upper limb", "lower": "lower limb"}[limb]
        head = ["station [mm]", "width [mm]", "thickness [mm]"] + [f"layer {i} [mm]" for i in range(n_layers)]
        out.append((f"Station table, {nm}", head,
                    [[r["s_mm"], r["width_mm"], r["thickness_mm"]] + r["layers_mm"] for r in rows]))
    t = data["tillering"]
    out.append(("Tillering targets (force at each draw, from the simulation)",
                ["draw [mm]", "draw [in]", "force [lbf]", "force [kg]"],
                [[r["draw_mm"], r["draw_in"], r["force_lbf"], r["force_kg"]] for r in t["table"]]))
    return out


# ---------------------------------------------------------------- the HTML plan
_CSS = """
body{font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;color:#191919;margin:0;background:#f9f9f9}
main{max-width:920px;margin:0 auto;padding:28px 28px 60px;background:#fff}
h1{font-size:28px;margin:0 0 4px}h2{font-size:20px;margin:30px 0 10px;padding-top:8px;border-top:1px solid #e7e7e7}
h3{font-size:16px;margin:18px 0 6px}.muted{color:#666}.small{font-size:13px}
table{border-collapse:collapse;width:100%;font-size:13.5px;margin:8px 0 14px}
th,td{padding:6px 8px;border-bottom:1px solid #e7e7e7;text-align:left;vertical-align:top}
th{color:#666;font-weight:500}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.warn{border-left:4px solid;padding:8px 12px;margin:8px 0;border-radius:4px}
.warn.stop{border-color:#dc3c3d;background:#fdeeee}.warn.caution{border-color:#f2a600;background:#fff7e3}
.warn.note{border-color:#c2c2c2;background:#f6f6f6}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px;margin:12px 0}
.tile{border:1px solid #e7e7e7;border-radius:8px;padding:8px 10px}.tile .k{color:#666;font-size:12px}
.tile .v{font-size:20px;font-weight:600}
figure{margin:10px 0}figure svg{max-width:100%;height:auto}
.figs{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start}
ol.steps>li{margin-bottom:12px}.alt,.check{font-size:13.5px;margin-top:3px}
.check{color:#006c10}.alt{color:#444}
footer{margin-top:36px;padding-top:12px;border-top:1px solid #e7e7e7;font-size:13px;color:#444}
@media print{body{background:#fff}main{padding:0}h2{break-after:avoid}figure,table,tr{break-inside:avoid}}
"""


def _e(x) -> str:
    return html.escape("" if x is None else str(x))


def _f(v, d=1, unit=""):
    if v is None:
        return "–"
    return f"{v:.{d}f}{unit}"


def plan_html(data: dict, figs: Dict[str, str]) -> str:
    d, sp, c, t = data["design"], data["spec"], data["costs"], data["tillering"]
    p = data["profile"]
    cur = c["symbol"]
    o = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
         f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>Build plan: {_e(d['name'])}</title><style>{_CSS}</style></head><body><main>"]
    o.append(f"<h1>Build plan: {_e(d['name'])}</h1>")
    o.append(f"<p class='muted'>{_e(d['archetype_name'])} · generated {data['generated']} by bowsim "
             f"{_e(data['bowsim_version'])} · design {data['design_id']}<br>"
             f"For: {_e(K.SKILLS[p['skill']])}, {_e(K.TOOL_LEVELS[p['tools']])}"
             + (f", budget {_fmt_money(p['budget'], p['currency'])}" if p.get("budget") is not None else "")
             + "</p>")
    if data["warnings"]:
        o.append("<h2>Read this first</h2>")
        for w in data["warnings"]:
            label = {"stop": "Stop", "caution": "Caution", "note": "Note"}[w["level"]]
            o.append(f"<div class='warn {w['level']}'><strong>{label}.</strong> {_e(w['text'])}</div>")
    o.append("<h2>The bow</h2>")
    o.append(f"<p>{_e(d['summary'])} Difficulty {'●' * d['difficulty']}{'○' * (5 - d['difficulty'])}. "
             f"Time: {_e(d['time'])}.</p>")
    tiles = [("Draw weight", f"{_f(sp['draw_weight_lbf'])} lbf", f"at {_f(sp['draw_length_mm'], 0)} mm"),
             ("Brace height", f"{_f(sp['brace_height_mm'], 0)} mm", ""),
             ("Bow length", f"{sp['bow_length_mm']} mm", "tip to tip along the back"),
             ("String", f"{_f(sp['string_length_mm'], 0)} mm", _e(sp["string"])),
             ("Arrow speed", f"{_f(sp['arrow_velocity_m_s'])} m/s", f"{_f(sp['arrow_velocity_fps'], 0)} ft/s, "
                                                                    f"{sp['arrow_mass_g']:g} g arrow (predicted)"),
             ("Max stress", f"{_f((sp['max_stress_utilisation'] or 0) * 100, 0)} %", "of the working limit"),
             ("Limb mass", f"{_f(sp['limb_mass_g'], 0)} g", "both limbs"),
             ("Layers", str(len(d["layers"])), _e(", ".join(d["layers"])))]
    o.append("<div class='grid'>" + "".join(
        f"<div class='tile'><div class='k'>{k}</div><div class='v'>{v}</div><div class='muted small'>{s}</div></div>"
        for k, v, s in tiles) + "</div>")
    o.append(f"<div class='figs'><figure>{figs.get('side', '')}</figure><figure>{figs.get('taper', '')}</figure></div>")

    o.append("<h2>Materials and cut list</h2>")
    o.append("<p class='small muted'>Sizes include working allowances. The same list is in <code>cutlist.csv</code>.</p>")
    o.append("<table><tr><th>Part</th><th>Material</th><th class='n'>Qty</th><th class='n'>Length</th>"
             "<th class='n'>Width</th><th class='n'>Thickness</th><th class='n'>Finished mass</th><th>Notes</th></tr>")
    for r in data["cut_list"]:
        o.append(f"<tr><td>{_e(r['part'])}</td><td>{_e(r['material'])}</td><td class='n'>{r['qty']}</td>"
                 f"<td class='n'>{r['length_mm'] or ''}</td><td class='n'>{r['width_mm'] or ''}</td>"
                 f"<td class='n'>{_e(r['thickness_mm'])}</td><td class='n'>{(str(r['mass_g']) + ' g') if r['mass_g'] else ''}</td>"
                 f"<td class='small'>{_e(r['notes'])}</td></tr>")
    o.append("</table>")
    o.append(f"<p>String: {_e(next((s['detail'] for s in data['process'] if s['step'].startswith(('String', 'Finish and string'))), ''))}</p>")

    o.append("<h2>Equipment</h2><table><tr><th>What</th><th>For</th><th>With your tools</th><th>Alternatives</th></tr>")
    for e in data["equipment"]:
        o.append(f"<tr><td>{_e(e['item'])}</td><td class='small'>{_e(e['purpose'])}</td><td>{_e(e['yours'])}</td>"
                 f"<td class='small'>{_e(e['alternatives'])}</td></tr>")
    o.append("</table>")

    o.append("<h2>How to build it</h2><ol class='steps'>")
    for s in data["process"]:
        o.append(f"<li><strong>{_e(s['step'])}.</strong> {_e(s['detail'])}")
        if s.get("alternatives"):
            o.append(f"<div class='alt'><em>Alternatives:</em> {_e(s['alternatives'])}</div>")
        if s.get("check"):
            o.append(f"<div class='check'>✓ <em>Check:</em> {_e(s['check'])}</div>")
        o.append("</li>")
    o.append("</ol>")

    o.append("<h2>Tillering targets</h2>")
    o.append("<p>The force the finished bow should need at each draw, from the simulation. Weigh the bow at "
             "each stage: if it is heavier, remove more wood (or width) evenly; if it is lighter, stop and rethink.</p>")
    o.append(f"<figure>{figs.get('force', '')}</figure>")
    o.append("<table><tr><th class='n'>Draw [mm]</th><th class='n'>Draw [in]</th><th class='n'>Force [lbf]</th>"
             "<th class='n'>Force [kg]</th></tr>" + "".join(
                 f"<tr><td class='n'>{r['draw_mm']}</td><td class='n'>{r['draw_in']}</td><td class='n'>{r['force_lbf']}</td>"
                 f"<td class='n'>{r['force_kg']}</td></tr>" for r in t["table"]) + "</table>")

    o.append("<h2>Station table</h2><p>Width and thickness along the limb, measured from the riser pocket "
             "(station 0) to the tip. Layer 0 is the back.</p>")
    for limb, rows in data["stations"].items():
        nm = {"both": "Both limbs", "upper": "Upper limb", "lower": "Lower limb"}[limb]
        o.append(f"<h3>{nm}</h3><table><tr><th class='n'>Station [mm]</th><th class='n'>Width</th>"
                 f"<th class='n'>Thickness</th>" + "".join(f"<th class='n'>Layer {i}</th>" for i in range(len(d["layers"])))
                 + "</tr>")
        for r in rows:
            o.append(f"<tr><td class='n'>{r['s_mm']:.0f}{' (rigid)' if r['rigid'] else ''}</td>"
                     f"<td class='n'>{r['width_mm']:.1f}</td><td class='n'>{r['thickness_mm']:.2f}</td>"
                     + "".join(f"<td class='n'>{v:.2f}</td>" for v in r["layers_mm"]) + "</tr>")
        o.append("</table>")

    o.append("<h2>Templates</h2><p><code>templates.pdf</code> holds the full-size templates (side profile, "
             f"plan view and riser) tiled over {_e(p['paper'])} sheets. Print at 100&nbsp;% (actual size), check the "
             "100&nbsp;mm bar on each sheet with a ruler, and line the sheets up on the + crosses.</p>")

    o.append(f"<h2>Indicative cost</h2><p class='small muted'>Rough budgeting ranges as of {c['as_of']}, not quotes, "
             "and not checked against suppliers: prices vary a lot by place and time. Tools you already own cost nothing.</p>")
    o.append("<table><tr><th>Item</th><th>Quantity</th><th class='n'>Low</th><th class='n'>High</th><th>Note</th></tr>")
    for L in c["materials"] + c["equipment"]:
        o.append(f"<tr><td>{_e(L['item'])}</td><td class='small'>{L['qty']:g} × {_e(L['unit'])}</td>"
                 f"<td class='n'>{cur}{L['low']:,}</td><td class='n'>{cur}{L['high']:,}</td><td class='small'>{_e(L['note'])}</td></tr>")
    o.append(f"<tr><th>Total</th><th></th><th class='n'>{cur}{c['low']:,}</th><th class='n'>{cur}{c['high']:,}</th><th></th></tr></table>")
    if c["budget"] is not None:
        msg = {"within": "fits within your budget", "tight": "may exceed your budget",
               "over": "is likely to exceed your budget"}[c["status"]]
        o.append(f"<p>The estimate {msg} of {cur}{c['budget']:,.0f}.</p>")
        if c["advice"]:
            o.append("<ul>" + "".join(f"<li>{_e(a)}</li>" for a in c["advice"]) + "</ul>")

    o.append("<h2>Where to get things</h2><p class='small muted'>Kinds of supplier, not recommendations. "
             "A local archery club or bowyer is the best source of current, trustworthy suppliers.</p><table>")
    for s in data["sourcing"]:
        o.append(f"<tr><td><strong>{_e(s['category'])}</strong></td><td>{_e(s['where'])}</td></tr>")
    o.append("</table><ul>" + "".join(f"<li>{_e(n)}</li>" for n in data["region_notes"]) + "</ul>")

    o.append("<h2>Safety</h2><ul>"
             "<li>Never dry-fire the bow, never draw it past "
             f"{_f(sp['draw_length_mm'], 0)} mm, and shoot only arrows matched to it.</li>"
             "<li>Wear eye protection when tillering and test-shooting a new bow.</li>"
             "<li>Use extraction and a respirator for sanding; FFP3 for glass, carbon and yew dust. Yew is toxic.</li>"
             "<li>Wear nitrile gloves with epoxy (it sensitises skin). Never leave a heat box unattended.</li>"
             "<li>Use a stringer to brace and unbrace.</li></ul>"
             "<p class='small'>More in the bowsim wiki: <em>Safety</em> and <em>Building a bow</em>.</p>")

    o.append("<footer><p><strong>About this plan.</strong> Generated by bowsim from a computer simulation. "
             "The numbers are only as good as the material values: real wood varies by a third either way, so "
             "approach the targets gradually and measure as you go. This plan is not a guarantee of safety or "
             "performance; you build and shoot at your own risk.</p>"
             f"<p><strong>Licence.</strong> {_e(LICENCE)} Attribution: <em>bowsim</em>, "
             "ODINcommons/IoW-pilot (github.com/ODINcommons/IoW-pilot), design "
             f"<em>{_e(d['name'])}</em> ({data['design_id']}). Keep this notice with every copy.</p>"
             "<p><em>This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. "
             "Carry the attribution.</em></p></footer>")
    o.append("</main></body></html>")
    return "\n".join(o)
