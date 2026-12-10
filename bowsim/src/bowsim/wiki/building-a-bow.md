# Building a bow

A design on screen is the start of the work, not the end. This page explains how a bowsim design turns into a real bow, what bowsim's build plans contain, and where the simulation hands over to the craft.

Read [safety](safety.md) first. Bow building involves edge tools, power tools, fine dust, adhesives and heat, and the finished bow is a loaded spring.

---

## The four ways bows are built

bowsim looks at the materials in your design and works out which family of construction it belongs to. Each family has its own tools, skills and timescale.

| Family | Typical materials | How it is made | Time | Difficulty |
|---|---|---|---|---|
| **Self bow** | One wood, or yew sapwood and heartwood from the same stave | Shape a stave with drawknife, rasp and scraper; tiller by removing wood | Days to weeks (plus seasoning the wood) | Moderate: forgiving tools, demanding judgement |
| **Backed or laminated wood bow** | Several woods glued together | Glue strips on a form, then shape and tiller | One to two weeks | Moderate |
| **Glass or carbon laminate** | Fibreglass or carbon with a wood core, epoxy | Laminate on a rigid form under pressure, cure in a heat box, then cut and finish | Two to four weeks including building the form | Harder: precision, chemicals and heat |
| **Horn composite** | Horn, wood or bamboo, sinew, hide glue | Glue horn to the core, bend, lay sinew in many coats, cure for months, then tiller | Months to a year | Very hard: a master's craft |

---

## Where the simulation stops and the craft begins

bowsim gives you **target numbers**: the shape, the thicknesses along the limb, the draw weight at each point of the draw, the brace height, the tiller. Real material differs from the typical values in the model, so no bow comes out of the workshop exactly as designed. The craft is to approach the targets gradually and check as you go:

* **Floor tillering.** Bend the stave gently on the floor and watch it bend before a string ever goes on.
* **Long string, then short string.** Use a slack string first to see the limbs bend, then brace it low, then at full brace height.
* **Tillering tree.** Hold the bow at increasing draws and compare its shape to the target curve. Remove material only where the limb is too stiff.
* **Scale checks.** Weigh the pull at each tillering stage and compare it to bowsim's force-draw targets. If the bow is heavier than the model says at a given draw, the wood is stiffer than the typical value: carry on removing material carefully. If it is lighter, stop and rethink, because the material is weaker or thinner than planned.

The build plan's tillering table gives the target force at each stage of the draw, straight from the simulation.

---

## Build plans

`bowsim plan design.json` (or the **Build plan** tab in the workspace) turns a finished design into a build pack, tailored to you. You tell it:

* your **skill level** (first bow, some experience, experienced);
* your **tools** (hand tools only, basic power tools, a full workshop);
* your **budget** and **currency**;
* your **paper size** for printed templates (A4 or Letter);
* whether you will **buy or make the string**;
* your **region**, for sourcing notes.

It produces:

* **The plan** (a web page you can print): the design's specification, the materials and cut list, the equipment you need with alternatives for your tool level, each process step by step with alternatives, quality checks at each stage tied to the simulation's targets, an indicative cost against your budget, sourcing guidance and safety notes.
* **Full-size templates** (a PDF): the limb profile and form, the width taper, the riser outline and, for horn bows, the siyahs, printed at 1:1 across as many sheets as needed with alignment marks and a scale-check bar. Check the scale bar with a ruler before cutting anything.
* **A cut list** (a CSV file for a spreadsheet).
* **The design** itself, so anyone can reproduce or modify it.

### What the plans do not do

* **Prices are indicative.** Costs come from a small table of typical prices (as dated in the plan) and will be wrong for your area and time. Check them before you buy.
* **Suppliers are categories, not shops.** The plan tells you what kind of supplier stocks each item (a timber merchant, an archery supplier, a composites supplier). It does not name or endorse businesses. A community-maintained supplier list is a welcome contribution.
* **It is not a guarantee.** A plan is only as good as the design and the material. If bowsim flags the design as overstressed, the plan says so in large letters at the top. Do not build a design the model says will break.

### Start from a design that passes

As of 2026-12-10, every example design that ships with bowsim is flagged in some way: the yew longbow, horn bow and carbon recurve have a layer over its working limit, and the glass recurve's maple core is over its unconfined limit (the conservative check explained in [materials](materials.md)). They are there to show the simulator, not to be built as they are. Before you build, run the optimiser with the stress constraint on, check the result, and make the plan from that.

### Who owns a plan?

Every plan is released under **CC BY-SA 4.0**, like the rest of this project. You may print it, share it, sell copies of it, modify it and build from it, as long as you credit the source and share your changes under the same licence. Nobody, including this project, can make a plan exclusive.

---

## Learning the craft

No page can replace practice at the bench. Good next steps:

* Build a simple self bow or flatbow from a board or stave before a laminated or composite bow. Most of the skill is in tillering, and a self bow teaches it fastest.
* Find a local bowyer, archery club or traditional archery society. Many run bow-building courses and will check your tillering.
* Read widely: there are classic multi-volume books on traditional bow making, and active online forums where bowyers share their failures as well as their successes.
* Measure everything you build and feed the numbers back into bowsim. Over time your models will predict your bows.

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
