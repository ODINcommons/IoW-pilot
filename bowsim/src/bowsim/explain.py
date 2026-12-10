"""Plain-English explanations of every result bowsim reports.

One source for the workspace's tooltips and "?" links and for the wiki page
``wiki/results-reference.md`` (regenerate it with ``bowsim wiki``; a test
checks that the committed page is up to date).

Each entry: ``label``, ``unit``, ``short`` (one line, shown on hover),
``long`` (what it is and why it matters) and ``good`` (how to read the number).
"""

from __future__ import annotations

from typing import Dict

GROUPS = [
    ("Performance", "How much the bow can do."),
    ("Feel", "What it is like to draw and shoot."),
    ("Strength and safety", "Whether the bow will survive, and for how long."),
    ("The shot", "What happens in the few hundredths of a second after release."),
    ("Full bow (tiller and nocking point)", "Only when the upper and lower limbs are simulated separately."),
    ("Build", "Sizes and masses."),
]

M: Dict[str, dict] = {
    # -- performance
    "draw_weight_lbf": dict(
        group="Performance", label="Draw weight", unit="lbf",
        short="How hard you pull at full draw.",
        long="The force on the string when it is pulled back to the full draw length. "
             "It is the number archers quote first (\"a 40 lb bow\"). 1 lbf is about 4.45 N, "
             "the weight of a 0.45 kg bag of sugar.",
        good="Beginners: 20–30 lbf. Target archers: 25–45. Traditional heavy bows: 50–100+. "
             "Pick it for the archer, not the bow."),
    "stored_energy_J": dict(
        group="Performance", label="Stored energy", unit="J",
        short="Energy the limbs hold at full draw, ready to give to the arrow.",
        long="The work you do drawing the bow, which the limbs store like a spring. It is the "
             "area under the force-draw curve. Only part of it reaches the arrow (see efficiency).",
        good="More is better for the same draw weight. Compare bows at the same draw weight "
             "and draw length."),
    "se_per_pdf_in": dict(
        group="Performance", label="Stored energy per draw weight", unit="in",
        short="Stored energy divided by draw weight: energy for each pound you pull.",
        long="A way to compare designs of different draw weights. A bow with a higher value "
             "stores more energy for the same peak pull.",
        good="Longbows about 10–11 in; good recurves 11–13 in; static-recurve (siyah) bows "
             "can reach 13+."),
    "static_quality_q": dict(
        group="Performance", label="Static quality q", unit="",
        short="Stored energy compared with a rectangle of draw weight × draw length.",
        long="Klopsteg's static quality: how full the force-draw curve is. A curve that rises "
             "early and stays high stores more energy than one that rises late.",
        good="0.35–0.40 typical straight bows; 0.40–0.45 good recurves; above 0.45 is unusual."),
    "hump_ratio": dict(
        group="Performance", label="Hump ratio", unit="",
        short="Stored energy compared with a straight-line force-draw curve.",
        long="Above 1 means the curve bulges above a straight line (more energy, often from "
             "recurves or siyahs). Below 1 means it sags (stacking).",
        good="Above 1.0 is good; 1.1–1.25 is typical of static recurves."),
    # -- feel
    "stacking_rate_lbf_per_in": dict(
        group="Feel", label="Stacking", unit="lbf/in",
        short="How quickly the pull rises over the last 2 inches of draw.",
        long="\"Stacking\" is when a bow gets suddenly harder to pull near full draw. It makes "
             "a consistent release harder and feels unpleasant.",
        good="Lower is smoother. Under about 2.5 lbf/in feels smooth for a 40 lb bow; "
             "scale with draw weight."),
    "string_tension_brace_N": dict(
        group="Feel", label="String tension at brace", unit="N",
        short="String tension when the bow is strung but not drawn.",
        long="Recurves and reflexed bows carry high tension at brace. It loads the string "
             "and the limb tips all the time the bow is strung.",
        good="Only a comparison figure. Very high values call for a stronger string."),
    "string_tension_full_draw_N": dict(
        group="Feel", label="String tension at full draw", unit="N",
        short="String tension at full draw.",
        long="Often lower than at brace, because the string angle opens out as you draw.",
        good="Comparison figure."),
    "string_tension_max_static_N": dict(
        group="Feel", label="Highest string tension while drawing", unit="N",
        short="The largest string tension anywhere between brace and full draw.",
        long="Used to check the string's safety margin (the shot's peak is usually higher).",
        good="Comparison figure."),
    # -- strength
    "max_stress_utilisation": dict(
        group="Strength and safety", label="Max stress", unit="% of limit",
        short="The highest stress in any layer, as a percentage of that material's safe limit.",
        long="Bows break or take a permanent bend (\"set\") when a layer is stressed beyond "
             "what its material can take. bowsim checks every layer, on both faces, along the "
             "whole limb, at every draw position, against the material's working limit "
             "(divided by your safety factor).",
        good="Under 100 % is the goal. 100–110 % may survive but will take set or fail early. "
             "Natural materials vary by ±30 %, so leave a margin."),
    "lateral_stability_ok": dict(
        group="Strength and safety", label="Lateral stability", unit="",
        short="Whether the limb is wider than it is thick everywhere it bends.",
        long="A limb thicker than it is wide can twist sideways under load (like a ruler "
             "standing on its edge).",
        good="\"yes\" is good."),
    "braced_stable": dict(
        group="Strength and safety", label="Braced stable", unit="",
        short="Whether the strung bow sits in a stable position.",
        long="Some strongly recurved designs can flip (\"limb flip\") or snap sideways when "
             "strung. bowsim checks the braced shape's stiffness for this.",
        good="\"yes\" is good."),
    "energy_balance_error": dict(
        group="Strength and safety", label="Energy balance check", unit="",
        short="A self-check of the static simulation's accuracy.",
        long="The stored energy is computed two independent ways; they should agree.",
        good="Below 0.001 (0.1 %) means the numbers are trustworthy."),
    # -- shot
    "arrow_velocity_m_s": dict(
        group="The shot", label="Arrow speed", unit="m/s",
        short="How fast the arrow leaves the string.",
        long="Predicted by simulating the whole shot: limbs, string and arrow, with damping. "
             "1 m/s is about 3.28 ft/s.",
        good="Longbows 45–55 m/s; recurves 50–60; compound bows 85+. Depends strongly on "
             "arrow mass."),
    "arrow_velocity_fps": dict(
        group="The shot", label="Arrow speed", unit="ft/s",
        short="Arrow speed in feet per second (chronograph units).", long="", good=""),
    "arrow_energy_J": dict(
        group="The shot", label="Arrow energy", unit="J",
        short="Kinetic energy the arrow carries away.", long="½ × mass × speed².", good=""),
    "efficiency": dict(
        group="The shot", label="Efficiency", unit="%",
        short="Share of the stored energy that ends up in the arrow.",
        long="The rest goes into moving the limbs and string, vibration and noise. Light "
             "limb tips and a light string raise efficiency; a heavier arrow also does.",
        good="70–90 % typical. Siyah bows are lower (heavy tips) but store more energy."),
    "virtual_mass_g": dict(
        group="The shot", label="Virtual mass", unit="g",
        short="The 'extra arrow mass' the bow behaves as if it had to throw.",
        long="Klopsteg's measure of how much of the bow moves with the arrow. A lower value "
             "means a quicker bow, especially with light arrows.",
        good="Lower is better. A few grams for modern laminated limbs; 10–20 g for heavy-tipped bows."),
    "exit_time_ms": dict(
        group="The shot", label="Arrow leaves at", unit="ms",
        short="Time from release until the arrow leaves the string.", long="", good=""),
    "peak_string_force_N": dict(
        group="The shot", label="Peak string force", unit="N",
        short="Highest string tension during the shot.",
        long="Usually just after the arrow leaves, when the limbs are stopped by the string. "
             "This, not the static tension, decides how strong the string must be.",
        good="Use it to size the string (keep a safety margin of 3–4× on the string's break strength)."),
    "peak_string_force_post_exit_N": dict(
        group="The shot", label="Peak string force after the arrow leaves", unit="N",
        short="The string's highest tension once the arrow has gone.",
        long="With the arrow gone, nothing is left to take the limbs' energy, so the string jerks "
             "taut. This peak is usually the largest of the shot, and it is the one that wears "
             "strings and limb tips.",
        good="Lower is kinder to the string and tips. A light arrow raises it; a dry fire is the extreme case."),
    "string_force_ratio": dict(
        group="The shot", label="Peak string force / draw weight", unit="×",
        short="The shot's peak string force as a multiple of draw weight.", long="", good=""),
    "peak_recoil_N": dict(
        group="The shot", label="Peak hand recoil", unit="N",
        short="Largest force of the bow kicking back into the hand after release.",
        long="Part of what archers call hand shock.", good="Lower feels smoother."),
    "peak_grip_force_N": dict(
        group="The shot", label="Peak grip force", unit="N",
        short="Largest force between hand and bow during the shot.", long="", good=""),
    "limb_frequency_hz": dict(
        group="The shot", label="Limb frequency", unit="Hz",
        short="How fast an unstrung limb vibrates.",
        long="A stiff, light limb vibrates fast and recovers quickly.", good="Higher is usually quicker."),
    "max_stress_utilisation_dynamic": dict(
        group="The shot", label="Max stress in the shot", unit="% of limit",
        short="Highest stress during the shot, as a percentage of the safe limit.",
        long="The shot can stress the limbs more than holding at full draw, especially "
             "near the tips just after the arrow leaves. A dry fire (no arrow) is far worse.",
        good="Under about 110 % of the static limit for a durable bow."),
    "dynamic_energy_error": dict(
        group="The shot", label="Shot energy check", unit="",
        short="A self-check of the shot simulation's accuracy.", long="",
        good="Below 0.005 means the shot was resolved accurately."),
    # -- full bow
    "tiller_mm": dict(
        group="Full bow (tiller and nocking point)", label="Tiller", unit="mm",
        short="Upper limb's distance from the string minus the lower limb's, at the limb roots.",
        long="Bowyers make the lower limb slightly stiffer so the two limbs work in step "
             "when the archer holds the bow below the middle and draws above it.",
        good="Traditionally 0–10 mm positive (upper further from the string)."),
    "nock_angle_brace_deg": dict(
        group="Full bow (tiller and nocking point)", label="Nock line at brace", unit="°",
        short="Angle of the line from the grip pivot to the nocking point, at brace.", long="", good=""),
    "nock_angle_full_draw_deg": dict(
        group="Full bow (tiller and nocking point)", label="Nock line at full draw", unit="°",
        short="The same angle at full draw.", long="", good="Close to 0° is balanced."),
    "bow_rotation_during_draw_deg": dict(
        group="Full bow (tiller and nocking point)", label="Bow turns in the hand", unit="°",
        short="How far the bow rotates in the hand while it is drawn.",
        long="If the limbs are out of balance, the bow tips during the draw and the archer "
             "has to fight it.", good="Small is better."),
    "nock_transverse_velocity_m_s": dict(
        group="Full bow (tiller and nocking point)", label="Nock sideways speed", unit="m/s",
        short="How fast the nock moves up or down across the arrow as it leaves.",
        long="A measure of how cleanly the arrow is launched. Good tiller and nocking point "
             "keep it small.", good="Smaller is cleaner."),
    "peak_hand_torque_Nm": dict(
        group="Full bow (tiller and nocking point)", label="Peak hand torque", unit="N·m",
        short="The largest twisting effort the bow puts on the hand during the shot.",
        long="", good="Smaller feels steadier."),
    # -- build
    "limb_mass_g": dict(
        group="Build", label="Limb mass", unit="g",
        short="Mass of both limbs (excluding the riser).", long="Light limbs make a quicker bow.",
        good=""),
    "max_width_mm": dict(group="Build", label="Max limb width", unit="mm",
                         short="Widest point of the working limb.", long="", good=""),
    "max_thickness_mm": dict(group="Build", label="Max limb thickness", unit="mm",
                             short="Thickest point of the working limb.", long="", good=""),
    "string_length_mm": dict(group="Build", label="String length", unit="mm",
                             short="Length of the string between the nocks, unloaded.", long="",
                             good=""),
}


def short(key: str) -> str:
    return M.get(key, {}).get("short", "")


def results_reference_md() -> str:
    """The wiki page ``results-reference.md`` (generated)."""
    out = ["# Reading the results", "",
           "Every number bowsim reports, in plain English: what it is, why it matters and "
           "how to read it. The workspace links each result here (the \"?\" next to it).",
           "",
           "> This page is generated from `src/bowsim/explain.py` by `bowsim wiki`. "
           "Edit that file, not this page.", ""]
    for g, desc in GROUPS:
        keys = [k for k, v in M.items() if v["group"] == g]
        out += ["---", "", f"## {g}", "", desc, ""]
        for k in keys:
            v = M[k]
            unit = f" ({v['unit']})" if v["unit"] else ""
            out += [f"### {v['label']}{unit}", "", f"<a id=\"{k}\"></a>**{v['short']}**", ""]
            if v["long"]:
                out += [v["long"], ""]
            if v["good"]:
                out += [f"*How to read it:* {v['good']}", ""]
    out += ["---", "",
            "*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. "
            "Carry the attribution.*", ""]
    return "\n".join(out)
