# The bowsim wiki

This is the plain-English companion to bowsim, a simulator that works out how a bow will behave before anyone picks up a saw. You do not need to be an engineer, a materials scientist or a bowyer to read it. If you can draw a bow (or imagine drawing one), you can follow it.

Start with [how a bow works](how-a-bow-works.md). Each page builds on the one before, but every page also stands on its own, and the [glossary](glossary.md) catches any word that slips past.

---

## What bowsim does, in one paragraph

You describe a bow: its shape, how long and wide and thick the limbs are, what they are made of, the string and the arrow. bowsim builds a computer model of it, strings it, draws it back millimetre by millimetre, and then lets go, following the limbs, the string and the arrow every few microseconds until the arrow is gone. Out come the numbers a bowyer cares about: how heavy the bow is to pull, how much energy it stores, how fast it shoots, where it is most likely to break, and how it will feel in the hand. Change one thing and run it again: thinner limbs, a different wood, a longer bow. Or let the optimiser try thousands of variations for you.

Bowyers have always done this by building bows and breaking some of them. bowsim lets you break them on a screen first.

---

## Why that is a big deal

A good bow is a balance between things that pull against each other. It needs to be:

* **fast**, but not so stiff it is painful to draw;
* **light** in the limbs, but strong enough not to break;
* **sweet to shoot**, with no kick in the hand.

Change one and the others move. Experienced bowyers carry a feel for these trade-offs from years at the bench. bowsim makes them visible and measurable, so a beginner can see *why* a design works, and an expert can test an idea in seconds instead of weeks.

What sets it apart from a simple spreadsheet:

* It handles **large bends**. Bow limbs bend a long way, and simple beam formulas get that wrong.
* It treats **each layer** of a laminated limb separately and checks every one against its own breaking point.
* It **shoots the arrow**. A step-by-step simulation of the release gives arrow speed, efficiency and hand shock, not just a static guess.
* It handles **real bow shapes**: recurves whose string lies on the limb, horn bows with stiff ears (siyahs), and longbows whose top and bottom limbs differ.
* It **checks its own arithmetic**. Every run reports how well energy is conserved, so you can tell a trustworthy answer from a numerical hiccup.

---

## A map of this wiki

| Page | What you will learn |
|---|---|
| [How a bow works](how-a-bow-works.md) | The parts of a bow, bracing, drawing, the force-draw curve and stored energy |
| [Bow types](bow-types.md) | Self bows, longbows, flatbows, recurves, laminated and composite bows, and why each looks the way it does |
| [Materials](materials.md) | Why the back and belly need different things, what makes a good bow material, and the [material library](material-library.md) |
| [Design trade-offs](design-trade-offs.md) | Length, width, thickness, taper, recurve, reflex and string choice: what each one does |
| [The shot](the-shot.md) | What happens in the 20 milliseconds after release; efficiency and virtual mass |
| [Optimisation](optimisation.md) | Letting the computer search; Pareto fronts in plain words |
| [Full bow and tiller](full-bow-and-tiller.md) | Why the top and bottom limbs differ, the nocking point and tiller |
| [Reading the results](results-reference.md) | Every number bowsim shows, explained one by one |
| [How the simulation works](how-the-simulation-works.md) | What the model assumes, what it leaves out, and how far to trust it |
| [Using the workspace](using-the-workspace.md) | A tour of the browser app |
| [Building a bow](building-a-bow.md) | From a design on screen to a bow in your hand, and the build plans bowsim can produce |
| [Safety](safety.md) | Read this before you draw, shoot or build anything |
| [Glossary](glossary.md) | Every term in one place |

---

## A quick tour

1. Install and start the workspace: `pip install -e ".[web]"`, then `bowsim serve`. Your browser opens.
2. Pick **Glass/maple working recurve** from the examples. Look at the force-draw chart: that curve is the bow's personality. ([How a bow works](how-a-bow-works.md) explains it.)
3. Open the **Shot** tab and press play. Watch the limbs snap forward and the arrow leave.
4. Press **Pin to compare**. Then, in the editor on the left, open **Limb** and set the middle layer's thickness factor (layer 1, the maple core) to 0.9. The draw weight drops, the stresses change, the arrow slows. Pin this one too and open **Compare**.
5. Open **Optimise** and ask for the fastest design at 35 lb that stays inside its safe limits. Watch the cloud of candidates form and the best ones line up along a front.
6. When something puzzles you, press the **?** beside it, or open the **Learn** tab.

---

## A word of honesty

bowsim is a model, and every model is a simplification. Its material numbers are typical values: real wood varies by a third either way from one stave to the next. Treat its answers as a very good first guess and a fair way to compare designs, not as a guarantee. [How the simulation works](how-the-simulation-works.md) says exactly what it leaves out. And a bow is a loaded spring that can hurt you when it fails: please read [safety](safety.md).

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
