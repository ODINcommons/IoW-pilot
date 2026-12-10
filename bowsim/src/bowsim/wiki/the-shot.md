# The shot

Everything interesting about a shot happens in about 20 milliseconds, faster than a blink. bowsim slows it right down.

![Six frames of the glass recurve shot: the limbs straighten, the string comes forward and the arrow leaves at about 16.6 ms](img/shot-frames.svg)

---

## Frame by frame

1. **Release (0 ms).** Your fingers let go. The limbs are fully bent and the arrow is at rest.
2. **Acceleration (0–12 ms).** The limbs spring forward and drive the string, and the string drives the arrow. The arrow gains speed fastest in the first few milliseconds, while the limbs are pushing hardest.
3. **Straightening (12–16 ms).** The string nears its braced position and pulls taut. The limbs are moving at their fastest now, and the arrow has almost all the speed it will get.
4. **Separation (about 16.6 ms in this example).** The string slows down; the arrow does not. The arrow slides off the string and flies.
5. **Afterwards.** The limbs and string overshoot, rebound and vibrate. That leftover motion is what you feel as **hand shock** and hear as the bow's noise.

The glass recurve in the picture launches a 26 g arrow at about 52 m/s (171 ft/s). bowsim follows all of this in steps of a few microseconds, checking at each step that no energy appears from nowhere.

---

## Where the energy goes

Say the bow stores 38 J at full draw. When the arrow leaves:

* most of it is in the **arrow** as speed (its kinetic energy);
* some is in the **limbs** and the **string**, still moving;
* a little is lost to damping in the wood and string.

The share that reaches the arrow is the **efficiency**. It is often 70–90%: highest for light-limbed glass and carbon recurves with heavy arrows, lower for long wooden bows. The glass recurve example comes out at about 94%, the yew longbow at about 78% and the horn bow example at about 66%. (The simulation includes damping in the limbs and string but not air drag, friction on the arrow rest or the flex of the arrow itself, so its efficiencies are upper bounds: measured efficiencies of similar bows are typically 5–15 points lower. See [how the simulation works](how-the-simulation-works.md).)

---

## Virtual mass

There is a neat way to sum up how much a bow's own moving parts cost you. Pretend the arrow is a little heavier than it is, by just enough that a perfectly efficient bow would launch it at the real speed. That extra pretend mass is the bow's **virtual mass**.

* A low virtual mass (a few grams) means light, quick limbs and string: almost all the energy goes into the arrow, whatever arrow you shoot.
* A high virtual mass means heavy limbs: light arrows suffer more.

Virtual mass is handy because it barely changes with arrow weight, so it is a property of the bow itself. The glass recurve example has a virtual mass of about 1.5 g; the yew longbow about 10 g.

---

## What the archer feels

* **Hand recoil.** After the arrow leaves, the limbs and string are still moving and they jerk the handle. bowsim reports the peak force on the hand (**peak hand recoil**).
* **String force.** As the string snaps taut at the end of the shot its tension spikes, often to several times the draw weight. Strings and limb tips must be strong enough for this.
* **Limb frequency.** The limbs ring like a tuning fork after the shot. A higher frequency usually means lighter, stiffer limbs and a quicker bow.

---

## Dry fire: why it breaks bows

With no arrow, there is nowhere for the energy to go except the limbs and string. Every bit of the stored energy turns into violent motion of the limbs, the string force spikes far higher than in a normal shot, and limbs or string can fail. **Never dry-fire a bow**, not even to "test" it. See [safety](safety.md).

---

## How it is computed

The shot is a step-by-step dynamic simulation (Newmark integration, for the curious) of the same limb model used for drawing. It starts from the full-draw shape, lets go, follows the limbs, string and arrow, detects the moment the arrow separates, and carries on for a little while afterwards. The details, and the limits of the model, are in [how the simulation works](how-the-simulation-works.md).

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
