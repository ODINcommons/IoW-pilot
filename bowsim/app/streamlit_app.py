"""Interactive bowsim workspace (MVP):  streamlit run app/streamlit_app.py"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st

import bowsim
from bowsim.api import set_path, get_path
from bowsim.metrics import N_PER_LBF
from bowsim.plotting import plot_geometry, plot_force_draw, plot_energy, plot_stress
from bowsim.statics import SolverError

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"

st.set_page_config(page_title="bowsim", layout="wide")


@st.cache_data(show_spinner=False, max_entries=64)
def run_model(model_json: str):
    return bowsim.simulate(json.loads(model_json))


@st.cache_data(show_spinner=False, max_entries=16)
def run_sweep(model_json: str, path: str, values: tuple, normalize):
    rows = bowsim.sweep(json.loads(model_json), {path: list(values)},
                        normalize_draw_weight_lbf=normalize, processes=None)
    return rows


# ------------------------------------------------------------------ sidebar: model
st.sidebar.title("bowsim")
examples = sorted(p.stem for p in EXAMPLES.glob("*.json"))
choice = st.sidebar.selectbox("Start from example", examples,
                              index=examples.index("glass_recurve") if "glass_recurve" in examples else 0)
uploaded = st.sidebar.file_uploader("…or upload a bow JSON", type="json")
if uploaded is not None:
    base = json.loads(uploaded.read())
else:
    base = json.loads((EXAMPLES / f"{choice}.json").read_text())
base = bowsim.as_model(base).model_dump(mode="json")
d = copy.deepcopy(base)

st.sidebar.subheader("Quick edits")
c1, c2 = st.sidebar.columns(2)
d["draw"]["brace_height_mm"] = c1.number_input("Brace [mm]", 50.0, 400.0, float(d["draw"]["brace_height_mm"]), 5.0)
d["draw"]["draw_length_mm"] = c2.number_input("Draw [mm]", 300.0, 900.0, float(d["draw"]["draw_length_mm"]), 5.0)
d["riser"]["setback_mm"] = c1.number_input("Setback [mm]", -60.0, 60.0, float(d["riser"]["setback_mm"]), 1.0,
                                           help="+ = reflex (pockets toward the target)")
d["riser"]["limb_angle_deg"] = c2.number_input("Limb angle [°]", -40.0, 40.0, float(d["riser"]["limb_angle_deg"]), 1.0,
                                               help="+ = toward the back (reflex)")
wscale = st.sidebar.slider("Width scale", 0.5, 1.5, 1.0, 0.01)
if isinstance(d["limb"]["width"], dict):
    d["limb"]["width"]["mm"] = [v * wscale for v in d["limb"]["width"]["mm"]]
else:
    d["limb"]["width"] *= wscale
mats = sorted(bowsim.MATERIALS) + sorted(d.get("materials", {}))
st.sidebar.markdown("**Layers (back → belly)**")
for i, layer in enumerate(d["limb"]["layers"]):
    a, b = st.sidebar.columns([3, 2])
    layer["material"] = a.selectbox(f"Layer {i}", mats, index=mats.index(layer["material"]), key=f"mat{i}")
    k = b.number_input("× thick", 0.3, 3.0, 1.0, 0.05, key=f"th{i}")
    t = layer["thickness"]
    if isinstance(t, dict):
        t["mm"] = [v * k for v in t["mm"]]
    else:
        layer["thickness"] = t * k
if d["limb"].get("siyah"):
    d["limb"]["siyah"]["angle_deg"] = st.sidebar.slider("Siyah angle [°]", 0.0, 90.0,
                                                        float(d["limb"]["siyah"]["angle_deg"]), 1.0)
s1, s2 = st.sidebar.columns(2)
smats = sorted(bowsim.STRING_MATERIALS)
d["string"]["material"] = s1.selectbox("String", smats, index=smats.index(d["string"]["material"]))
d["string"]["strands"] = int(s2.number_input("Strands", 4, 40, int(d["string"]["strands"])))
d["arrow"]["mass_g"] = st.sidebar.number_input("Arrow mass [g]", 5.0, 100.0, float(d["arrow"]["mass_g"]), 1.0)
d["settings"]["safety_factor"] = st.sidebar.number_input("Safety factor", 1.0, 3.0,
                                                         float(d["settings"]["safety_factor"]), 0.1)

tab_res, tab_json, tab_sweep, tab_mat = st.tabs(["Results", "Model JSON", "Sweep & rank", "Materials"])

with tab_json:
    st.caption("Full model (editable). Units: mm, degrees, GPa/MPa. Edits here override the sidebar.")
    txt = st.text_area("model", json.dumps(d, indent=2), height=520, label_visibility="collapsed")
    try:
        d = bowsim.as_model(json.loads(txt)).model_dump(mode="json")
        st.download_button("Download JSON", json.dumps(d, indent=2), file_name=f"{choice}.json")
    except Exception as e:
        st.error(f"Invalid model: {e}")

model_json = json.dumps(d, sort_keys=True)

with tab_res:
    try:
        with st.spinner("Bracing and drawing…"):
            res = run_model(model_json)
    except (SolverError, ValueError) as e:
        st.error(f"Simulation failed: {e}")
        st.stop()
    m = res.metrics
    k = st.columns(6)
    k[0].metric("Draw weight", f"{m['draw_weight_lbf']:.1f} lbf", f"{m['draw_weight_N']:.0f} N", delta_color="off")
    k[1].metric("Stored energy", f"{m['stored_energy_J']:.1f} J", f"{m['stored_energy_ftlbf']:.1f} ft·lbf", delta_color="off")
    k[2].metric("SE/PDF", f"{m['se_per_pdf_in']:.2f} in")
    k[3].metric("Quality q", f"{m['static_quality_q']:.3f}", f"hump {m['hump_ratio']:.3f}", delta_color="off")
    k[4].metric("Stacking", f"{m['stacking_rate_lbf_per_in']:.2f} lbf/in")
    k[5].metric("Max stress", f"{m['max_stress_utilisation']*100:.0f} %",
                "OK" if m["max_stress_utilisation"] <= 1 else "over limit",
                delta_color="normal" if m["max_stress_utilisation"] <= 1 else "inverse")
    for w in res.warnings:
        st.warning(w)
    left, right = st.columns([1, 1.3])
    with left:
        fig, ax = plt.subplots(figsize=(5.5, 8))
        plot_geometry(res, ax)
        st.pyplot(fig, clear_figure=True)
    with right:
        df = pd.DataFrame({"draw [mm]": res.draw * 1e3, "force [lbf]": res.force / N_PER_LBF,
                           "stiffness [N/mm]": res.stiffness * 1e-3,
                           "stored energy [J]": res.energy, "string tension [N]": res.tension})
        st.markdown("**Force-draw** (interactive)")
        st.line_chart(df, x="draw [mm]", y="force [lbf]", height=240)
        cc = st.columns(2)
        cc[0].markdown("**Stored energy**")
        cc[0].line_chart(df, x="draw [mm]", y="stored energy [J]", height=200)
        cc[1].markdown("**String tension**")
        cc[1].line_chart(df, x="draw [mm]", y="string tension [N]", height=200)
        fig, ax = plt.subplots(figsize=(7, 3.6))
        plot_stress(res, ax)
        st.pyplot(fig, clear_figure=True)
    st.markdown("**Layer stresses**")
    st.dataframe(pd.DataFrame(m["layers"]), hide_index=True, width="stretch")
    with st.expander("All metrics"):
        st.json({k_: v for k_, v in m.items() if k_ != "layers"})
    st.download_button("Download results JSON",
                       json.dumps(res.to_dict(), default=lambda o: o.item() if hasattr(o, "item") else None),
                       file_name="results.json")

with tab_sweep:
    st.caption("Vary one model parameter (dotted path), optionally normalising every design "
               "to the same draw weight by scaling limb width, then rank.")
    a, b, c, e = st.columns([3, 1, 1, 1])
    path = a.text_input("Parameter path", "riser.setback_mm")
    try:
        cur = get_path(d, path)
    except Exception:
        cur = None
    if isinstance(cur, str):
        vals = st.multiselect("Values", mats if "material" in path else [cur], default=[cur])
    else:
        lo = b.number_input("from", value=float(cur if cur is not None else 0.0) - 10.0)
        hi = c.number_input("to", value=float(cur if cur is not None else 0.0) + 10.0)
        n = int(e.number_input("n", 2, 41, 6))
        vals = list(np.linspace(lo, hi, n).round(6))
    norm = st.number_input("Normalise draw weight to [lbf] (0 = off)", 0.0, 200.0, 0.0, 1.0)
    by = st.selectbox("Rank by", ["-static_quality_q", "-stored_energy_J", "-se_per_pdf_in",
                                  "max_stress_utilisation", "-hump_ratio", "stacking_rate_lbf_per_in"])
    if st.button("Run sweep", type="primary") and vals:
        with st.spinner(f"Running {len(vals)} designs…"):
            rows = run_sweep(model_json, path, tuple(vals), norm or None)
        ranked = bowsim.rank(copy.deepcopy(rows), by)
        table = pd.DataFrame([{path: r["params"][path], "rank": r.get("rank"), "status": r["status"],
                               **r["metrics"], "width_scale": r.get("width_scale")}
                              for r in (ranked + [x for x in rows if x["status"] != "ok"])])
        st.dataframe(table, hide_index=True, width="stretch")
        num = table[table.status == "ok"]
        if len(num) and not isinstance(vals[0], str):
            st.line_chart(num.sort_values(path), x=path,
                          y=[c_ for c_ in ["static_quality_q", "max_stress_utilisation", "hump_ratio"]
                             if c_ in num], height=260)

with tab_mat:
    lib = bowsim.materials.library_as_dict()
    st.markdown("**Limb materials** (indicative values — calibrate for your stock)")
    st.dataframe(pd.DataFrame(lib["materials"]).T, width="stretch")
    st.markdown("**String materials** (per strand)")
    st.dataframe(pd.DataFrame(lib["strings"]).T, width="stretch")
    g = bowsim.golden_riser_layout(d["riser"]["length_mm"] * 1e-3, d["riser"]["grip_width_mm"] * 1e-3)
    st.markdown(f"**Golden-ratio riser layout** for a {d['riser']['length_mm']:.0f} mm riser: "
                f"shelf split L1 = {g['shelf_split_L1']*1e3:.1f} mm, shelf {g['shelf_height_above_grip']*1e3:.1f} mm "
                f"above grip centre, grip {g['grip_width']*1e3:.0f} × {g['grip_depth']*1e3:.1f} mm, "
                f"fadeout {g['fadeout_length']*1e3:.1f} mm.")
