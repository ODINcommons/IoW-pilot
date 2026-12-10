# Bow types

People have made bows on every inhabited continent for tens of thousands of years, from whatever grew or grazed nearby. The designs look wildly different, but they are all answers to the same question: how do you store as much energy as possible in a limb without breaking it, using the materials you have?

![Four bow types simulated in bowsim: yew longbow, glass/maple recurve, carbon recurve and horn bow with siyahs](img/bow-types.svg)

In each drawing the grey line is the bow unstrung, blue is braced, and the dashed line is at full draw.

---

## Self bows and longbows

A **self bow** is made from a single piece of wood. The English **longbow** is the famous example: long (about the archer's height), narrow and deep in cross-section, and often made of yew.

Yew is special because the tree builds two kinds of wood side by side. The pale **sapwood** under the bark is good in tension, so it is left on the back. The dark **heartwood** is good in compression, so it forms the belly. One stave, two materials, each where it does best. bowsim's yew longbow example models exactly that: a thin sapwood back on a heartwood belly.

Why so long? A long limb bends less sharply for the same draw, so the wood is strained less. The price is heavy limbs, which move slowly, so a longbow is less efficient than a short recurve. It makes up for that with toughness and simplicity.

**Flatbows** are self bows with wide, flat limbs. Spreading the work across a wider limb lets a weaker wood (ash, hazel, elm) do what yew does. The American Indian flatbow is a classic.

---

## Recurves

A **recurve** has tips that curl away from the archer. When braced, the string lies along the curl. As you draw, the curl unrolls and the string effectively lengthens the limb as it goes. The result is a fuller force-draw curve (more energy for the same draw weight) and a quick, snappy cast.

Recurves ask more of their materials, because the tips work hard and twist easily, so most modern recurves are **laminated**. The examples in bowsim:

* **Glass/maple recurve.** A wood core (hard maple) with fibreglass on the back and belly. Fibreglass is strong in both tension and compression and does not take a set, so it does the hard work, while the light wood core spaces the glass apart. This is how most hunting and target recurves have been built since the 1950s.
* **Carbon recurve.** The same idea with carbon fibre, which is stiffer and lighter than glass. Lighter limbs mean less energy is wasted moving them, so the arrow goes faster. This example also lays out its riser and limbs on the golden ratio, a popular aesthetic choice.

---

## Composite horn bows

The **composite bow** of the steppes, Anatolia, Persia, India, Korea and China is the most sophisticated traditional bow. It is built from three materials glued with animal glue:

* **horn** on the belly, because horn takes compression superbly;
* **sinew** (shredded tendon) on the back, because sinew stretches a long way without breaking;
* a thin **wood or bamboo** core holding the two apart.

Many composite bows end in **siyahs**: stiff, angled ears that do not bend. When drawn, they act as levers. bowsim's horn bow example has siyahs, and you can watch them in the drawing above: the working limbs bend while the ears just swing. The string sits on a small **string bridge** at the base of each ear when braced and lifts off as you draw. bowsim models that contact exactly.

Composite bows are short, powerful and fast for their size, which made them ideal on horseback. They are also slow to make: a traditional horn bow can take a year, mostly waiting for glue and sinew to cure.

---

## Asymmetric bows

Most bows are almost symmetric, but not quite. The arrow passes above the middle of the grip, so the top limb is slightly longer from the arrow than the bottom one, and bowyers make the bottom limb a touch stiffer to balance it. This is **tiller**, covered in [full bow and tiller](full-bow-and-tiller.md).

Some bows take this much further. The Japanese **yumi** is over two metres long and gripped about a third of the way up. bowsim's full-bow model can represent strongly asymmetric bows like this, though there is no yumi example yet.

---

## What bowsim can and cannot represent

As of 2026-12-10, bowsim models a limb as a bending strip in a flat plane. It handles any side profile (straight, deflexed, reflexed, recurved, with or without rigid ears), any width and thickness taper, and any stack of layers. It does not model a limb twisting sideways, so it cannot predict a recurve tip that wants to flip over; instead it flags limbs that are narrower than they are thick. See [how the simulation works](how-the-simulation-works.md).

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
