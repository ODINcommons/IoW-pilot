# Optimisation

Once you can simulate a bow in a second or two, you can simulate a thousand. Optimisation is just letting the computer try designs for you, keep the good ones and learn from them, until it finds the best it can.

---

## What you tell it

Three things:

1. **What it may change** (the *variables*). For example: the thickness of each layer, how strongly the core tapers, the recurve angle, the setback. You give each one a range: "glass between 0.6 and 1.2 mm".
2. **What "better" means** (the *objectives*). For example: "fastest arrow". Or two at once: "fastest arrow *and* lowest stress".
3. **What it must not do** (the *constraints*). For example: "no layer over its safe limit", "limbs no wider than 55 mm", "draw weight 35 lb".

Then it runs. It starts with a scattering of random designs, simulates each one, and breeds new designs from the best of them (the method is called *differential evolution*). Generation by generation the population drifts towards better designs.

---

## Fair comparisons: normalising draw weight

Almost any change to a bow changes its draw weight, and a heavier bow shoots faster. So "fastest bow" is meaningless unless the bows pull the same. bowsim handles this by **normalising**: before scoring each design it scales the limb width until the bow pulls the target draw weight (35 lb, say). Width changes the draw weight without changing the stress (see [design trade-offs](design-trade-offs.md)), so this is a fair way to put every design on an equal footing.

---

## When there is more than one goal: the Pareto front

Often you want two things that fight each other. Faster usually means more stress. A design that is both the fastest *and* the least stressed rarely exists.

So instead of one best design, bowsim finds the **Pareto front**: the set of designs where you cannot improve one goal without making the other worse.

![36 variations of a glass recurve at 35 lbf, with the Pareto front of stored energy against stress highlighted](img/pareto.svg)

In this picture every grey circle is a version of the glass recurve with different layer thicknesses, all pulling 35 lb. Up is more stored energy, left is safer. The blue line joins the designs on the **front**: for each of them, nothing else is both higher and further left. Every design off the line is beaten by something on it, so you can ignore it. Choosing *along* the line is a judgement call: how much safety margin will you trade for how much energy? That choice is yours, not the computer's.

(You may notice that in this small example every design is over 100% of the safe limit. That is the confined-core caveat from [materials](materials.md): the maple core is checked against its unconfined limit. The full optimiser example below adds the variables needed to bring every layer inside its limit.)

---

## A worked example

The repository's `examples/optimize/recurve_speed.json` asks: what is the fastest 35 lb version of the glass recurve whose layers all stay within their limits?

It varies seven things (setback, limb angle, recurve turn, back and belly glass thickness, and the core taper at both ends). After about 250 designs and six minutes on a four-core laptop, the best design:

* launches the arrow at **53.2 m/s at 35 lb**;
* keeps every layer at or below 95% of its limit when drawn, and 98% during the shot;
* does it with thicker glass, a thinner and more strongly tapered core, a slightly deflexed limb and a gentler recurve.

The unconstrained starting design was a little faster (54.0 m/s) but ran its core at 165%. Staying safe cost 0.8 m/s. That kind of answer, "safety costs you this much speed", is exactly what optimisation is good for.

---

## Doing it yourself

* **In the workspace:** the **Optimise** tab. Pick variables and ranges, objectives and constraints, press **Run**, and watch the designs appear. Click any row to load that design into the editor.
* **On the command line:** `bowsim optimize spec.json -j 4 --save best.json --plot opt.png`.
* **From Python:** `bowsim.optimize(...)`.

A few tips:

* Start with three or four variables. Each extra variable makes the search slower.
* Keep ranges realistic. The optimiser will happily exploit any loophole you leave, such as a 0.1 mm glass layer nobody could actually buy.
* Always add the stress constraint. Without it the fastest bow is the one about to break.
* Check the winner with your own eyes: open it in the editor, look at the shape and the stress plot, and ask whether you could build it.

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
