# How a bow works

A bow is a spring you load slowly with your arm and empty quickly into an arrow. Everything else is detail, but the detail is where good bows and bad bows part company.

---

## The parts of a bow

![Parts of a bow: limbs, riser, string, nocking point, brace height and draw length](img/anatomy.svg)

* **Limbs.** The two bendy arms. They store the energy. Each limb has a **back** (the side facing the target) and a **belly** (the side facing you).
* **Riser, or handle.** The stiff middle part you hold. On a simple wooden bow it may just be a thicker, unbending section of the stave.
* **Grip and pivot point.** Where your hand pushes. bowsim measures everything from the pivot point, the deepest part of the grip.
* **String.** Joins the two limb tips. When it is fitted the bow is **braced** (strung); without it the bow is **unbraced**.
* **Nocking point.** The spot on the string where the arrow clips on.
* **Limb tips and nocks.** The notches that hold the string loops.

Two distances matter more than any others:

* **Brace height.** How far the string sits from the grip when the bow is strung and at rest. Usually 150–230 mm.
* **Draw length.** How far the string is from the grip when it is pulled all the way back. A common reference is 28 inches (711 mm); your own depends on your arm span.

---

## Bracing: loading the spring a little

An unbraced bow is relaxed. To brace it you bend the limbs and slip the string loops into the nocks. The limbs are now already bent and pushing on the string, so the string is under tension even before you draw.

That small preload is useful. It means the limbs push on the arrow from the very first millimetre of the shot, and it is why a bow does not flop about when strung. The cost: the limbs are always working while the bow is strung, which is why bowyers unstring bows between sessions.

---

## Drawing: the force-draw curve

As you pull the string back, the force needed grows. Plot that force against how far you have drawn and you get the **force-draw curve**, the single most useful picture of a bow.

![Force-draw curves of a glass/maple recurve and a yew longbow, with the stored energy shaded](img/force-draw.svg)

How to read it:

* The curve starts at the **brace height**. Before that point the string is resting, and you are not pulling yet.
* The height at the right-hand end is the **draw weight**: how hard you are pulling at full draw. When someone calls a bow "a 40-pounder", this is the number they mean.
* The **shaded area under the curve is the stored energy**: the work your arm put in, now held in the bent limbs. This is what the arrow will get (or most of it).
* The **shape** matters as much as the end point. A curve that rises steeply early and then flattens stores more energy for the same draw weight. A curve that shoots upward at the end is said to **stack**: the last few centimetres feel like hitting a wall.

The two bows in the picture have similar draw lengths but very different curves. The yew longbow is heavier at full draw and stores more energy. The recurve is lighter but has the flatter, fuller shape that recurves are known for: proportionally more energy for each pound of draw weight. You can see the different starting points too: the recurve is braced higher.

---

## Loosing: spending the energy

When you let go, the limbs spring back towards their braced shape, the string accelerates, and the arrow goes with it. The arrow leaves the string a little before the string reaches brace height, typically 15–20 milliseconds after release.

Not all the stored energy reaches the arrow. Some stays in the moving limbs and string, which then shake and vibrate (the "hand shock" you feel). The fraction that does reach the arrow is the bow's **efficiency**. Light limb tips and a light string mean less is wasted. [The shot](the-shot.md) goes through it frame by frame.

---

## Why bows break

Bending a limb stretches its back and squashes its belly. Every material can only be stretched or squashed so far before it cracks, splinters or takes a permanent bend (**set**). A bow design is a careful arrangement so that every part of the limb is working hard, but none of it beyond its limit.

bowsim checks this for every layer and every point along the limb and reports the worst as **max stress**, as a percentage of the safe limit. Under 100% is the aim. [Materials](materials.md) explains why some materials suit the back and others the belly.

---

## Where to go next

* [Bow types](bow-types.md): the same principles, built very differently around the world.
* [Reading the results](results-reference.md): every number from this page and more, explained.

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
