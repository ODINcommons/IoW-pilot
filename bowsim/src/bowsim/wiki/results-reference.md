# Reading the results

Every number bowsim reports, in plain English: what it is, why it matters and how to read it. The workspace links each result here (the "?" next to it).

> This page is generated from `src/bowsim/explain.py` by `bowsim wiki`. Edit that file, not this page.

---

## Performance

How much the bow can do.

### Draw weight (lbf)

<a id="draw_weight_lbf"></a>**How hard you pull at full draw.**

The force on the string when it is pulled back to the full draw length. It is the number archers quote first ("a 40 lb bow"). 1 lbf is about 4.45 N, the weight of a 0.45 kg bag of sugar.

*How to read it:* Beginners: 20–30 lbf. Target archers: 25–45. Traditional heavy bows: 50–100+. Pick it for the archer, not the bow.

### Stored energy (J)

<a id="stored_energy_J"></a>**Energy the limbs hold at full draw, ready to give to the arrow.**

The work you do drawing the bow, which the limbs store like a spring. It is the area under the force-draw curve. Only part of it reaches the arrow (see efficiency).

*How to read it:* More is better for the same draw weight. Compare bows at the same draw weight and draw length.

### Stored energy per draw weight (in)

<a id="se_per_pdf_in"></a>**Stored energy divided by draw weight: energy for each pound you pull.**

A way to compare designs of different draw weights. A bow with a higher value stores more energy for the same peak pull.

*How to read it:* Longbows about 10–11 in; good recurves 11–13 in; static-recurve (siyah) bows can reach 13+.

### Static quality q

<a id="static_quality_q"></a>**Stored energy compared with a rectangle of draw weight × draw length.**

Klopsteg's static quality: how full the force-draw curve is. A curve that rises early and stays high stores more energy than one that rises late.

*How to read it:* 0.35–0.40 typical straight bows; 0.40–0.45 good recurves; above 0.45 is unusual.

### Hump ratio

<a id="hump_ratio"></a>**Stored energy compared with a straight-line force-draw curve.**

Above 1 means the curve bulges above a straight line (more energy, often from recurves or siyahs). Below 1 means it sags (stacking).

*How to read it:* Above 1.0 is good; 1.1–1.25 is typical of static recurves.

---

## Feel

What it is like to draw and shoot.

### Stacking (lbf/in)

<a id="stacking_rate_lbf_per_in"></a>**How quickly the pull rises over the last 2 inches of draw.**

"Stacking" is when a bow gets suddenly harder to pull near full draw. It makes a consistent release harder and feels unpleasant.

*How to read it:* Lower is smoother. Under about 2.5 lbf/in feels smooth for a 40 lb bow; scale with draw weight.

### String tension at brace (N)

<a id="string_tension_brace_N"></a>**String tension when the bow is strung but not drawn.**

Recurves and reflexed bows carry high tension at brace. It loads the string and the limb tips all the time the bow is strung.

*How to read it:* Only a comparison figure. Very high values call for a stronger string.

### String tension at full draw (N)

<a id="string_tension_full_draw_N"></a>**String tension at full draw.**

Often lower than at brace, because the string angle opens out as you draw.

*How to read it:* Comparison figure.

### Highest string tension while drawing (N)

<a id="string_tension_max_static_N"></a>**The largest string tension anywhere between brace and full draw.**

Used to check the string's safety margin (the shot's peak is usually higher).

*How to read it:* Comparison figure.

---

## Strength and safety

Whether the bow will survive, and for how long.

### Max stress (% of limit)

<a id="max_stress_utilisation"></a>**The highest stress in any layer, as a percentage of that material's safe limit.**

Bows break or take a permanent bend ("set") when a layer is stressed beyond what its material can take. bowsim checks every layer, on both faces, along the whole limb, at every draw position, against the material's working limit (divided by your safety factor).

*How to read it:* Under 100 % is the goal. 100–110 % may survive but will take set or fail early. Natural materials vary by ±30 %, so leave a margin.

### Lateral stability

<a id="lateral_stability_ok"></a>**Whether the limb is wider than it is thick everywhere it bends.**

A limb thicker than it is wide can twist sideways under load (like a ruler standing on its edge).

*How to read it:* "yes" is good.

### Braced stable

<a id="braced_stable"></a>**Whether the strung bow sits in a stable position.**

Some strongly recurved designs can flip ("limb flip") or snap sideways when strung. bowsim checks the braced shape's stiffness for this.

*How to read it:* "yes" is good.

### Energy balance check

<a id="energy_balance_error"></a>**A self-check of the static simulation's accuracy.**

The stored energy is computed two independent ways; they should agree.

*How to read it:* Below 0.001 (0.1 %) means the numbers are trustworthy.

---

## The shot

What happens in the few hundredths of a second after release.

### Arrow speed (m/s)

<a id="arrow_velocity_m_s"></a>**How fast the arrow leaves the string.**

Predicted by simulating the whole shot: limbs, string and arrow, with damping. 1 m/s is about 3.28 ft/s.

*How to read it:* Longbows 45–55 m/s; recurves 50–60; compound bows 85+. Depends strongly on arrow mass.

### Arrow speed (ft/s)

<a id="arrow_velocity_fps"></a>**Arrow speed in feet per second (chronograph units).**

### Arrow energy (J)

<a id="arrow_energy_J"></a>**Kinetic energy the arrow carries away.**

½ × mass × speed².

### Efficiency (%)

<a id="efficiency"></a>**Share of the stored energy that ends up in the arrow.**

The rest goes into moving the limbs and string, vibration and noise. Light limb tips and a light string raise efficiency; a heavier arrow also does.

*How to read it:* 70–90 % typical. Siyah bows are lower (heavy tips) but store more energy.

### Virtual mass (g)

<a id="virtual_mass_g"></a>**The 'extra arrow mass' the bow behaves as if it had to throw.**

Klopsteg's measure of how much of the bow moves with the arrow. A lower value means a quicker bow, especially with light arrows.

*How to read it:* Lower is better. A few grams for modern laminated limbs; 10–20 g for heavy-tipped bows.

### Arrow leaves at (ms)

<a id="exit_time_ms"></a>**Time from release until the arrow leaves the string.**

### Peak string force (N)

<a id="peak_string_force_N"></a>**Highest string tension during the shot.**

Usually just after the arrow leaves, when the limbs are stopped by the string. This, not the static tension, decides how strong the string must be.

*How to read it:* Use it to size the string (keep a safety margin of 3–4× on the string's break strength).

### Peak string force after the arrow leaves (N)

<a id="peak_string_force_post_exit_N"></a>**The string's highest tension once the arrow has gone.**

With the arrow gone, nothing is left to take the limbs' energy, so the string jerks taut. This peak is usually the largest of the shot, and it is the one that wears strings and limb tips.

*How to read it:* Lower is kinder to the string and tips. A light arrow raises it; a dry fire is the extreme case.

### Peak string force / draw weight (×)

<a id="string_force_ratio"></a>**The shot's peak string force as a multiple of draw weight.**

### Peak hand recoil (N)

<a id="peak_recoil_N"></a>**Largest force of the bow kicking back into the hand after release.**

Part of what archers call hand shock.

*How to read it:* Lower feels smoother.

### Peak grip force (N)

<a id="peak_grip_force_N"></a>**Largest force between hand and bow during the shot.**

### Limb frequency (Hz)

<a id="limb_frequency_hz"></a>**How fast an unstrung limb vibrates.**

A stiff, light limb vibrates fast and recovers quickly.

*How to read it:* Higher is usually quicker.

### Max stress in the shot (% of limit)

<a id="max_stress_utilisation_dynamic"></a>**Highest stress during the shot, as a percentage of the safe limit.**

The shot can stress the limbs more than holding at full draw, especially near the tips just after the arrow leaves. A dry fire (no arrow) is far worse.

*How to read it:* Under about 110 % of the static limit for a durable bow.

### Shot energy check

<a id="dynamic_energy_error"></a>**A self-check of the shot simulation's accuracy.**

*How to read it:* Below 0.005 means the shot was resolved accurately.

---

## Full bow (tiller and nocking point)

Only when the upper and lower limbs are simulated separately.

### Tiller (mm)

<a id="tiller_mm"></a>**Upper limb's distance from the string minus the lower limb's, at the limb roots.**

Bowyers make the lower limb slightly stiffer so the two limbs work in step when the archer holds the bow below the middle and draws above it.

*How to read it:* Traditionally 0–10 mm positive (upper further from the string).

### Nock line at brace (°)

<a id="nock_angle_brace_deg"></a>**Angle of the line from the grip pivot to the nocking point, at brace.**

### Nock line at full draw (°)

<a id="nock_angle_full_draw_deg"></a>**The same angle at full draw.**

*How to read it:* Close to 0° is balanced.

### Bow turns in the hand (°)

<a id="bow_rotation_during_draw_deg"></a>**How far the bow rotates in the hand while it is drawn.**

If the limbs are out of balance, the bow tips during the draw and the archer has to fight it.

*How to read it:* Small is better.

### Nock sideways speed (m/s)

<a id="nock_transverse_velocity_m_s"></a>**How fast the nock moves up or down across the arrow as it leaves.**

A measure of how cleanly the arrow is launched. Good tiller and nocking point keep it small.

*How to read it:* Smaller is cleaner.

### Peak hand torque (N·m)

<a id="peak_hand_torque_Nm"></a>**The largest twisting effort the bow puts on the hand during the shot.**

*How to read it:* Smaller feels steadier.

---

## Build

Sizes and masses.

### Limb mass (g)

<a id="limb_mass_g"></a>**Mass of both limbs (excluding the riser).**

Light limbs make a quicker bow.

### Max limb width (mm)

<a id="max_width_mm"></a>**Widest point of the working limb.**

### Max limb thickness (mm)

<a id="max_thickness_mm"></a>**Thickest point of the working limb.**

### String length (mm)

<a id="string_length_mm"></a>**Length of the string between the nocks, unloaded.**

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
