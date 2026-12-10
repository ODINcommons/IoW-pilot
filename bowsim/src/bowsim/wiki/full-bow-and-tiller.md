# Full bow and tiller

So far we have pretended a bow is symmetric: the top limb a mirror image of the bottom one. Real bows are not quite, because the arrow does not sit in the middle.

---

## Why the limbs differ

Your hand holds the grip and the arrow rests on top of your hand. So the arrow, and the nocking point on the string, sit a little **above** the middle of the bow, typically 20–40 mm. That means:

* the top limb is a little further from the arrow, so it has a longer lever;
* when you draw, the top limb would bend more than the bottom one;
* the string would not pull straight back, and the bow would twist in your hand.

The fix, worked out by bowyers centuries ago, is to make the **bottom limb slightly stiffer**. That is what **tiller** is about.

---

## Tiller, measured

![Tiller: the distance from the string to each limb root, top and bottom, on a tillered longbow](img/tiller.svg)

With the bow braced, measure the distance from the string to where each limb leaves the handle, square to the string. The top distance minus the bottom distance is the **tiller**. A small positive tiller (the top limb a few millimetres further from the string) is the traditional target for a bow shot with the arrow above centre. On the tillered longbow example above it is 1.0 mm.

"Tillering" also means the long craft of shaping a bow by scraping wood off a little at a time, checking how the limbs bend at each stage, until they bend evenly and the bow reaches its target weight. [Building a bow](building-a-bow.md) has more.

---

## The nocking point

The **nocking point** is the mark on the string where the arrow goes. It is usually set a little above square to the arrow rest (5–12 mm) so the arrow leaves cleanly. bowsim lets you set it (`nock_height_mm`) and reports:

* the angle of the line from the grip to the nocking point at brace and at full draw;
* how far the bow **turns in your hand** while you draw;
* how fast the nock moves **sideways** (across the arrow's line) as the arrow leaves. Less is cleaner.

---

## The hand as a pivot

bowsim treats your hand as a pivot: it pushes but does not twist the bow. That is what good technique aims for (a relaxed bow hand), and it means the bow is free to rotate until the two limbs balance. A badly tillered bow rotates more, and the **hand torque** result shows how hard you would have to grip to stop it.

---

## Using it

Add an `asymmetry` block to a model, or tick **Simulate the full bow** in the workspace editor under **Full bow (asymmetric)**. You can set:

* **grip offset:** how far the arrow pass sits above the middle of the riser;
* **nock height:** where the nocking point sits;
* **lower limb:** anything about the bottom limb that differs from the top (usually a slightly wider or thicker limb, which is how you tiller in the model).

The full-bow model is slower than the symmetric one, because it solves both limbs, so use it once the basic design is settled.

The tillered longbow example tells an instructive story. Even with an 8% wider lower limb, the shorter upper limb still works harder than the lower one (116% of its limit against 103%). The tiller is not yet enough, and the design needs more work before it is built. That is the full-bow model doing its job.

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
