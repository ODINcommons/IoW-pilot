# How the simulation works

This page is for anyone who wants to know what is under the bonnet and, more importantly, how far to trust what comes out. The full technical detail, with equations, is in the project README; this is the guided version.

---

## The idea in one sentence

bowsim chops each limb into about a hundred short pieces, works out how each piece bends and stretches, and finds the shape where every piece is in balance with its neighbours and the string. It does that again at every millimetre of the draw, and then every few microseconds during the shot.

Engineers call this the **finite element method**. It is the same family of techniques used to design bridges and aircraft wings.

---

## The steps

1. **Geometry.** Your model's profile (the side-on shape of the unstrung limb), width and thickness tapers are turned into a smooth limb. Tapers are interpolated so the limb never gets a negative thickness between the points you gave.
2. **Sections.** For each piece of limb, bowsim adds up the layers (each with its own material, stiffness and thickness) to work out how hard it is to bend and stretch, and where its neutral axis sits.
3. **Bracing.** The string is attached a little too long and then shortened, step by step, until the string sits at the brace height. Following the shape gradually like this (called *path following*) means bowsim does not lose track when a limb snaps through or a recurve tip flips.
4. **Drawing.** The string is pulled back step by step to full draw. At each step bowsim records the force, the shape, the string tension and the stress in every layer.
5. **The shot.** From full draw, bowsim lets go and steps forward in time, following the limbs, the string and the arrow until the arrow leaves and a little after.
6. **Results.** From all of that come the numbers in [reading the results](results-reference.md).

---

## What it gets right

* **Large bends.** Limbs bend a long way, and bowsim follows that properly instead of using small-bend formulas.
* **Layers.** Each layer is checked separately, on both faces, all along the limb.
* **The string wrapping on the limb.** On a recurve, the string lies on the belly near the tips and peels off as you draw. bowsim finds where the string touches the limb at every step. The same applies to the string bridges on a horn bow.
* **Rigid ears.** Siyahs are treated as truly rigid, not just very stiff.
* **Energy bookkeeping.** At every run bowsim checks that the energy you put in by drawing equals the energy stored in the limbs, and in the shot that kinetic energy, stored energy and damping losses add up. The error is reported (usually below 0.01%). If it is ever large, something has gone wrong and the result should not be trusted.

These are checked by an automatic test suite against textbook answers: a bent beam against the exact formula, vibration frequencies against theory, energy against the area under the curve, and more.

---

## What it leaves out

As of 2026-12-10, these are known simplifications. Each one is a reason to treat the numbers as a good guide rather than gospel.

| Left out | Effect |
|---|---|
| **Sideways bending and twist** | bowsim works in a flat plane. It cannot predict a limb twisting or a recurve tip flipping sideways. It only checks that limbs are wider than they are thick. |
| **Set and creep** | Wood that is strained hard slowly takes a permanent bend. bowsim does not model this over time. |
| **Natural variation** | Material values are typical. Real wood varies by ±30%. |
| **Confined wood cores** | Cores between glass or carbon are checked against their unconfined limit, so they look worse than they are. |
| **Air drag and arrow flex** | Arrow speed and efficiency are upper bounds. Real bows are typically 5–15 percentage points less efficient. |
| **A firm, rigid grip** | The hand is a perfect pivot and the riser is perfectly rigid, so felt hand shock is not predicted exactly. |
| **The string as a single spring** | Waves travelling along the string are not modelled. |
| **Glue failure and shear between layers** | Layers are assumed perfectly bonded. |
| **Fatigue** | How many shots a bow survives is not predicted. |

---

## How to use the numbers well

* **Compare, then trust.** bowsim is most reliable when comparing designs: if design B is 3 m/s faster than design A in bowsim, it will very likely be faster in real life too, even if neither absolute number is exact.
* **Calibrate.** If you build a bow, measure it: draw weight on a scale at full draw, the force-draw curve on a draw board, arrow speed through a chronograph. Then adjust the material values in your model until bowsim agrees. Your next design will be far more accurate.
* **Leave margin.** Aim well under 100% stress utilisation for wood (the default safety factor already builds some in). A design at 99% is not "safe"; it is at the edge of what the typical numbers allow.
* **Watch the warnings.** bowsim flags snap-throughs, unstable brace, overstressed layers and narrow limbs. Read them.

---

## Can I see the code?

Yes, all of it. bowsim is open source under CC BY-SA 4.0. The physics lives in `src/bowsim/` (`fem.py`, `statics.py`, `dynamics.py`, `fullbow.py`) and the tests in `tests/`. The project README goes through every equation.

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
