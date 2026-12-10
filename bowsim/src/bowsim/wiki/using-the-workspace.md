# Using the workspace

The workspace is bowsim's browser app. It runs on your own computer: nothing is uploaded anywhere.

---

## Starting it

You need Python 3.10 or newer. In the `bowsim` folder:

```
pip install -e ".[web]"
bowsim serve
```

Your browser opens at `http://127.0.0.1:8765`. To stop it, press Ctrl+C in the terminal. (On Windows use PowerShell; if `pip` is not found, try `py -m pip`.)

---

## The layout

![The workspace showing the Results tab for the glass/maple recurve](img/workspace_results.png)

* **Top bar.** Pick a **design** from the examples, open or save a design as a JSON file, **pin** the current design to compare it later, and switch between light and dark.
* **Editor (left).** The design's main settings, grouped: Draw, Riser, Limb (width and each layer's material and thickness), String, Arrow, Shot, Full bow, Safety. Changed values are highlighted. The model re-runs a moment after you stop typing.
* **Tabs (right).** The results.

---

## The tabs

* **Results.** The tiles along the top are the headline numbers; hover over one for a one-line explanation, or press its **?** for the full story. Below are the bow's shape (unstrung, braced, drawn, coloured by stress), the force-draw curve, stiffness, stored energy, string tension and the stress in every layer along the limb.
* **Shot.** Press play to watch the shot in slow motion. Charts show arrow speed, string force, the force on your hand, and where the energy goes.
* **Compare.** Pin up to four designs and see them side by side, with their curves overlaid and their numbers in one table.

  ![Comparing pinned designs](img/workspace_compare.png)

* **Optimise.** Choose what may change, what to aim for and what to avoid, then press **Run**. The chart fills with designs as they are tried; the best are listed underneath. Click one to load it, or pin it.
* **Build plan.** Say how experienced you are, what tools you have, your budget and paper size, and get a printable plan for the current design, with full-size templates to download. See [building a bow](building-a-bow.md).
* **Model JSON.** The full design as text. Anything the editor does not show can be changed here. The format is described in the project README and by `bowsim schema`.
* **Learn.** This wiki.

---

## Tips

* The editor changes a design relative to the example you loaded. **Save JSON** keeps your version; **Open JSON…** loads it again.
* The shot takes a few seconds more than the static results. Untick **Shot** in the editor while you explore shapes, and tick it again to check speed.
* Colours follow the design: in Compare, each pinned design keeps its colour in every chart.
* If a design will not solve (the status bar turns red), the last change probably made the bow impossible to brace, for example a string too short for the shape. Undo it, or look at the message.

---

## The command line

Everything in the workspace is also available without it:

| Command | What it does |
|---|---|
| `bowsim run design.json -o out/` | Simulate one bow and write a report, plots and a shot animation |
| `bowsim sweep spec.json` | Try a grid of variations and rank them |
| `bowsim optimize spec.json` | Search for the best design |
| `bowsim materials` | List the material library |
| `bowsim wiki` | Regenerate this wiki's generated pages and figures |
| `bowsim plan design.json` | Produce a build plan (see [building a bow](building-a-bow.md)) |

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
