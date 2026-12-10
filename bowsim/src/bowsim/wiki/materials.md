# Materials

A bow limb is a beam that is bent hard thousands of times. The material has to bend a long way without breaking, spring back without taking a permanent bend, and be as light as possible while it does it. Very few materials manage all three, which is why bowyers have always been so fussy about wood.

---

## Back and belly: two different jobs

![A bent laminated limb: the back is stretched, the belly is squashed, the middle does neither](img/back-belly.svg)

Bend any strip and the outside of the curve stretches while the inside squashes. On a drawn bow:

* the **back** (facing the target) is stretched: it is in **tension**;
* the **belly** (facing you) is squashed: it is in **compression**;
* somewhere in the middle is a line that is neither stretched nor squashed, the **neutral axis**.

The further a fibre is from the neutral axis, the harder it works. That is why the outer layers matter most, and why a thicker limb is stiffer and more highly stressed for the same bend.

Many materials are much better at one job than the other:

* **Sinew** can be stretched a long way but has almost no strength when squashed. It is a superb back and useless as a belly.
* **Horn** takes compression beautifully. It is the classic belly.
* **Yew sapwood** is better in tension and **yew heartwood** better in compression, which is why a yew stave is worked with the sapwood left on the back.
* **Fibreglass and carbon** are strong both ways, so a modern laminated limb puts the same material on both faces.

When one face is much weaker than the other, a good design moves the neutral axis towards the weak side so it is strained less. bowsim does this automatically: it works out exactly where the neutral axis sits for any stack of layers and checks the stress in each layer against that layer's own limits.

---

## What makes a good bow material

Three numbers do most of the work:

| Property | What it means | Why it matters |
|---|---|---|
| **Stiffness** (Young's modulus, E) | How hard it is to bend or stretch | Sets the draw weight for a given limb size. Stiffer is not better on its own: a stiffer material just needs to be thinner. |
| **Strength** (tension and compression limits) | How much stress it takes before cracking, crushing or taking a set | Sets how far the limb can bend. |
| **Density** | Mass per volume | Light limbs move fast and waste less energy. |

Combine them and you get the most useful single figure: **energy per kilogram**, how much spring energy a kilogram of the material can hold before its weaker side reaches its limit. The [material library](material-library.md) lists it for every material. Fibreglass and carbon store several times more per kilogram than the best wood, which is why modern limbs can be so light and quick. Among woods, yew does well because it is strong for its stiffness.

A caveat on that figure: it uses the *weaker* of the two limits, which is fair for a material on both faces but unfair to specialists. Sinew's figure looks poor only because of its compressive limit, and sinew is never used in compression.

---

## Set, creep and fatigue

Wood and horn do not only break; they also slowly give way. A wooden bow that is overstrained will **take set**: it stays a little bent after unstringing, loses some power, and keeps doing so with use. Leaving a wooden bow strung for long periods causes **creep**, which has the same effect more slowly.

bowsim's limits for natural materials are set below the breaking point to allow for this, but it does not model set or creep over time. Treat utilisation close to 100% on a wooden bow as "it will probably take set", not "it is fine".

---

## Glue lines and laminates

Laminated limbs are glued, and the glue matters. Epoxy for glass and carbon, hide or fish glue for traditional composites. The glue line is thin and carries shear between layers rather than much of the bending. bowsim can model a glue layer explicitly (`epoxy`, `hide_glue`), but most examples leave it out because it barely changes the result.

One modelling note worth knowing. A wood core sandwiched between glass or carbon cannot squash as freely as a lone stick of wood: the stiff facings hold it. bowsim compares the core to its *unconfined* limit, so it flags cores like the maple in the glass recurve example at well over 100%. That is conservative: commercial bows built like this survive. See [how the simulation works](how-the-simulation-works.md).

---

## Natural materials vary

A table of numbers hides a lot. Two yew staves from the same tree can differ by a third in stiffness. Wood density, moisture content, grain run-out, knots and pins all matter. The values in bowsim are **typical**, and the right move for a real bow is to measure your own material (a simple deflection test on a sample strip gives you stiffness) and put your numbers into the model's `materials` block.

---

## The library

The [material library](material-library.md) lists every material bowsim knows, with its numbers, generated straight from the code so it is never out of date.

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
