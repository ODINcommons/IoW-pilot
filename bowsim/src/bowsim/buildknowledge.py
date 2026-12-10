"""Workshop knowledge behind the build plans: an editable, community-improvable table.

Everything here is plain data so that bowyers can correct and extend it without
touching the plan generator (:mod:`bowsim.buildplan`):

* ``ARCHETYPES``: the four construction families, with difficulty and time.
* ``EQUIPMENT``: what each family needs, with the option for each tool level.
* ``PROCESSES``: the steps for each family, with alternatives and quality checks.
  ``{placeholders}`` in a step are filled from the design (see ``buildplan``).
* ``COSTS``: indicative price ranges in GBP. **They are rough budgeting
  figures, not quotes, and have not been checked against suppliers.** Every
  plan prints them as estimates with the date below.
* ``SOURCING``: what kind of supplier stocks each category. No business is
  named or endorsed; a community-curated supplier list would be a welcome
  contribution.

As of 2026-12-10 this table is a first draft written from general bow-making
knowledge. Corrections from practising bowyers are the most valuable
contribution it can get.
"""

from __future__ import annotations

COSTS_AS_OF = "2026-12"

# indicative conversion from GBP, for budgeting only (not live rates)
FX = {"GBP": (1.0, "£"), "USD": (1.27, "$"), "EUR": (1.17, "€")}

SKILLS = {"beginner": "first bow", "some": "some woodworking or bow-making experience",
          "experienced": "experienced bowyer"}
TOOL_LEVELS = {"hand": "hand tools only", "basic_power": "hand tools and basic power tools",
               "workshop": "a full workshop"}

ARCHETYPES = {
    "self": dict(
        name="Self bow (one piece of wood)",
        summary="Shaped from a single stave or board and tillered by removing wood. "
                "The classic first bow.",
        difficulty=2, time="3–10 days of work, plus 1–2 years seasoning if you cut your own stave",
        min_skill="beginner"),
    "wood_laminate": dict(
        name="Laminated or backed wood bow",
        summary="Two or more woods glued together (for example a hard belly with a tough backing), "
                "then shaped and tillered like a self bow.",
        difficulty=3, time="1–2 weeks including glue cure", min_skill="beginner"),
    "glass_laminate": dict(
        name="Fibreglass or carbon laminated bow",
        summary="Glass or carbon laminated over a wood core on a rigid form, cured with heat, "
                "then cut out and finished. Precise, repeatable and fast.",
        difficulty=4, time="2–4 weeks including building the form", min_skill="some"),
    "composite": dict(
        name="Horn-wood-sinew composite bow",
        summary="Horn on the belly, sinew on the back, a wood or bamboo core, all bonded with "
                "animal glue. The most demanding traditional bow.",
        difficulty=5, time="3–12 months, mostly curing time", min_skill="experienced"),
}

# Each item: what it is for, and the option at each tool level (None = not needed at that level).
# "cost" names a COSTS key for items most builders will need to buy or make specially.
_COMMON = [
    dict(item="Bow scale", purpose="Weigh the draw force at each tillering stage",
         options={"hand": "Luggage or hanging scale reading to 30 kg / 60 lb or more"},
         alternatives="A spring balance, or bathroom scales under a lever (less precise)",
         cost="bow_scale"),
    dict(item="Tillering tree", purpose="Hold the bow at measured draws to check its bend",
         options={"hand": "A board on the wall with a notch for the grip and a pulley or notches every 50 mm"},
         alternatives="A helper and a ruler; a mirror to see both limbs", cost="tillering_tree"),
    dict(item="Bow stringer", purpose="Brace and unbrace the bow without twisting the limbs",
         options={"hand": "A cord with a pocket and a saddle (or two pockets)"},
         alternatives="Make one from paracord and leather", cost="stringer"),
    dict(item="Measuring tools", purpose="Check width and thickness against the station table",
         options={"hand": "Steel rule, tape, and callipers (digital callipers make life easier)"},
         alternatives="A thickness gauge made from card notched to the station table"),
    dict(item="Safety kit", purpose="Eyes, lungs and skin",
         options={"hand": "Safety glasses, FFP2/N95 (FFP3 for glass, carbon and yew) dust mask, gloves"},
         alternatives="None: do not skip it", cost="ppe"),
]

EQUIPMENT = {
    "self": _COMMON + [
        dict(item="Saw", purpose="Cut the stave or board to length and rough out the plan view",
             options={"hand": "Bow saw or coping saw", "basic_power": "Jigsaw",
                      "workshop": "Band saw"}, alternatives="A hatchet for splitting staves"),
        dict(item="Wood removal", purpose="Rough out the side profile",
             options={"hand": "Drawknife and spokeshave", "basic_power": "Drawknife; a power plane for boards",
                      "workshop": "Band saw and belt or drum sander"},
             alternatives="A coarse rasp (slow but controllable)", cost="hand_kit"),
        dict(item="Tillering tools", purpose="Remove wood a shaving at a time",
             options={"hand": "Cabinet scraper, rasps and files"},
             alternatives="Broken glass was traditional; a card scraper is safer"),
        dict(item="Clamps or vice", purpose="Hold the bow while you work",
             options={"hand": "A vice with padded jaws, or a shaving horse"}),
        dict(item="Round file", purpose="Cut the string nocks", options={"hand": "Chainsaw file, 4–5 mm"}),
    ],
    "wood_laminate": _COMMON + [
        dict(item="Saw", purpose="Cut laminations and rough out the bow",
             options={"hand": "Panel saw and coping saw", "basic_power": "Jigsaw or circular saw with a guide",
                      "workshop": "Table saw and band saw"}),
        dict(item="Flattening", purpose="True the glue faces so the joint is thin and void-free",
             options={"hand": "Hand plane and a flat sanding board", "basic_power": "Belt sander and sanding board",
                      "workshop": "Planer-thicknesser or drum sander"}),
        dict(item="Glue-up clamps", purpose="Pressure along the whole lamination",
             options={"hand": "15–25 clamps, or rubber strips (inner tube) wound tightly"},
             alternatives="A simple caul and wedges", cost="clamps"),
        dict(item="Wood removal and tillering", purpose="Shape and tiller as for a self bow",
             options={"hand": "Drawknife, rasps, cabinet scraper", "basic_power": "Belt sander plus scraper",
                      "workshop": "Belt and drum sanders plus scraper"}, cost="hand_kit"),
    ],
    "glass_laminate": _COMMON + [
        dict(item="Laminating form", purpose="Gives the limbs their side profile under pressure",
             options={"hand": "Make from MDF or plywood layers, cut to the side-profile template",
                      "workshop": "Make from MDF/plywood on the band saw and spindle sander"},
             alternatives="Buy a ready-made form for a similar profile", cost="form"),
        dict(item="Pressure system", purpose="Even pressure on the lay-up while the epoxy cures",
             options={"hand": "Many clamps with a pressure strip", "workshop": "Air-hose press (fire hose and compressor)"},
             alternatives="Rubber strips (inner tube) wrapped tightly", cost="pressure"),
        dict(item="Heat box", purpose="Cure the epoxy at its datasheet temperature",
             options={"hand": "Insulated box with a heat source, thermostat and thermal cut-out"},
             alternatives="A room-temperature epoxy with a longer cure (check it is rated for bows)",
             cost="heat_box"),
        dict(item="Lamination tapering", purpose="Taper the core laminations to the station table",
             options={"hand": "Hand plane on a tapering jig (slow; buy pre-tapered lams instead)",
                      "basic_power": "Belt sander on a tapering jig",
                      "workshop": "Drum sander with a tapering jig"},
             alternatives="Buy pre-tapered laminations to the table's thicknesses"),
        dict(item="Cutting the limbs out", purpose="Cut glass and wood to the width template",
             options={"hand": "Hacksaw and files (glass is hard on tools)", "basic_power": "Jigsaw with a fine blade",
                      "workshop": "Band saw, then spindle or belt sander"}),
        dict(item="Dust extraction", purpose="Glass and carbon dust",
             options={"hand": "Work outdoors, damp-wipe, vacuum (never sweep)",
                      "basic_power": "Shop vacuum on the tool", "workshop": "Dust extractor"}),
        dict(item="Riser shaping", purpose="Shape the handle block",
             options={"hand": "Saw, rasps, files", "basic_power": "Jigsaw and belt sander",
                      "workshop": "Band saw, spindle and belt sanders"}),
    ],
    "composite": _COMMON + [
        dict(item="Core shaping", purpose="Shape and splice the wood or bamboo core and siyahs",
             options={"hand": "Saws, rasps, planes", "workshop": "Band saw and sanders as well"}, cost="hand_kit"),
        dict(item="Toothing plane or scraper", purpose="Groove the glue faces for horn and sinew",
             options={"hand": "Toothing plane, or a hacksaw blade used as a scraper"}),
        dict(item="Glue pot", purpose="Hold hide glue at temperature",
             options={"hand": "Double boiler with a thermometer"}, alternatives="A slow cooker"),
        dict(item="Forms and binding", purpose="Bend in reflex and hold the horn while the glue sets",
             options={"hand": "Wooden forms, rope or cord binding, wedges"}, cost="composite_forms"),
        dict(item="Heat source", purpose="Bend horn and wood, and shape the siyahs",
             options={"hand": "Heat gun or steam"}),
        dict(item="Curing space", purpose="Months of drying at steady, low humidity",
             options={"hand": "A dry room or cupboard with a hygrometer"}),
    ],
}

PROCESSES = {
    "self": [
        dict(step="Choose the wood",
             detail="Pick a stave or board at least {stave_mm} mm long, with straight grain and no knots in the "
                    "limbs. On a stave, follow a single growth ring along the back; on a board, the grain must run "
                    "the full length of the back without running out.",
             alternatives="Board bow (easier to find, needs straighter grain) or split stave (better wood, more work).",
             check="Moisture content 8–12 % (a cheap meter, or weigh it weekly until the weight stops falling)."),
        dict(step="Lay out the plan view",
             detail="Snap a centreline and transfer the width template (templates PDF) onto the back.",
             check="Widths at each station match the station table to ±0.5 mm."),
        dict(step="Rough out the plan view", detail="Saw to just outside the lines, then work to the lines.",
             alternatives="Hatchet and drawknife on a stave."),
        dict(step="Rough out the side profile",
             detail="Remove wood from the belly only. Leave every station 2–3 mm thicker than the station table.",
             check="Thickness at each station is the table value plus 2–3 mm, even on both limbs."),
        dict(step="Floor tiller",
             detail="Rest one tip on the floor, push the handle gently and watch both limbs bend.",
             check="Both limbs bend smoothly along their length, with no hinge or stiff spot."),
        dict(step="Cut the nocks", detail="File the string nocks at the tips."),
        dict(step="Long-string tiller",
             detail="Fit a long, slack string and draw the bow a little on the tillering tree. Remove wood only "
                    "where a limb is too stiff.",
             check="At {stage1_mm} mm from the grip the force is no more than {stage1_lbf} lbf ({stage1_kg} kg)."),
        dict(step="Brace low, then to brace height",
             detail="Brace at about 100 mm, keep tillering, then shorten the string to the brace height.",
             check="Brace height {brace_mm} mm. Tiller (upper minus lower string distance) {tiller_target}."),
        dict(step="Tiller to full draw in stages",
             detail="Draw a little further at each stage, exercise the bow 20–30 times, look and weigh. Never "
                    "pass the next stage until the bend is right.",
             check="Weigh each stage against the tillering table; stop at {draw_mm} mm and {dw_lbf} lbf."),
        dict(step="Finish", detail="Sand smooth, round the edges, seal against moisture, fit a grip and tip overlays.",
             alternatives="Oil finish (easy to renew) or varnish (better moisture barrier)."),
        dict(step="String", detail="{string_line}",
             check="String length {string_mm} mm nock to nock gives brace height {brace_mm} mm."),
        dict(step="Test",
             detail="Shoot it in, then measure: draw weight, brace height and (if you can) arrow speed.",
             check="Arrow speed for a {arrow_g} g arrow: bowsim predicts {v_ms} m/s ({v_fps} ft/s). Expect "
                   "5–15 % less on a real bow; much less suggests the wood is softer than the model assumes."),
    ],
    "wood_laminate": [
        dict(step="Choose and prepare the woods",
             detail="Select straight-grained wood for each layer: {layers_text}.",
             check="Glue faces flat and true; moisture content 8–12 %."),
        dict(step="Make the laminations",
             detail="Cut and thickness each lamination; taper them to the station table where it varies.",
             check="Each lamination within ±0.2 mm of the station table."),
        dict(step="Glue up",
             detail="Glue the layers back to belly on a flat board or a form cut to the side-profile template; "
                    "clamp along the whole length and leave the full cure time.",
             alternatives="Wood glue for dry climates, epoxy (with gloves) for the most durable joint.",
             check="No gaps along the glue line; squeeze-out along its full length."),
        dict(step="Lay out and rough out", detail="As for a self bow: plan view to the width template, then the side profile.",
             check="Widths to the station table ±0.5 mm."),
        dict(step="Tiller", detail="As for a self bow: floor tiller, long string, brace, then staged draws.",
             check="Stage forces from the tillering table; brace height {brace_mm} mm; tiller {tiller_target}."),
        dict(step="Finish and string", detail="{string_line}",
             check="Brace height {brace_mm} mm with a {string_mm} mm string."),
        dict(step="Test", detail="Shoot it in and measure.",
             check="Predicted arrow speed {v_ms} m/s ({v_fps} ft/s) with a {arrow_g} g arrow."),
    ],
    "glass_laminate": [
        dict(step="Build the form",
             detail="Cut the form from the side-profile template's back line, allowing for any pressure strip "
                    "or caul you use. Laminate MDF or plywood to the bow's width plus 10 mm.",
             alternatives="Buy a form for a similar profile and adjust the design to it in bowsim.",
             check="Form surface fair (no bumps) and square across; profile within 1 mm of the template."),
        dict(step="Make the riser",
             detail="Shape a hardwood block (or laminated block) to the riser outline: length {riser_mm} mm, "
                    "grip about {grip_mm} mm wide.",
             check="Limb seating faces flat; riser length {riser_mm} mm."),
        dict(step="Prepare the laminations",
             detail="Cut glass and core strips to the cut list. Taper the core to the station table. Clean glue "
                    "faces (degrease glass, sand to a fresh surface).",
             alternatives="Buy pre-tapered core laminations.",
             check="Core thickness at each station within ±0.05 mm of the table; glass thickness {glass_text}."),
        dict(step="Lay up and press",
             detail="Wear nitrile gloves and a respirator. Mix epoxy exactly by weight, wet every face, stack the "
                    "lay-up back to belly on the form, apply pressure and cure in the heat box to the epoxy "
                    "datasheet.",
             alternatives="Clamps and a pressure strip instead of a hose press.",
             check="Even squeeze-out along both edges; no dry spots; cure temperature logged."),
        dict(step="Cut out the limbs",
             detail="Transfer the width template, cut just outside the line and sand to it. Glass dust: "
                    "extraction and a respirator.",
             check="Widths to the station table ±0.5 mm; limbs symmetric about the centreline."),
        dict(step="Tips and nocks", detail="Fit tip overlays and file the string grooves."),
        dict(step="Tiller and tune",
             detail="On glass bows weight and tiller are adjusted mostly by narrowing the limbs, not by thinning "
                    "them. Remove width evenly and in small steps.",
             check="Draw weight {dw_lbf} lbf at {draw_mm} mm (tillering table); brace height {brace_mm} mm; tiller "
                   "{tiller_target}; string tracks down the centre of both limbs."),
        dict(step="Finish", detail="Seal exposed wood, finish the grip, fit a rest and nocking point.",
             check="Nocking point {nock_text}."),
        dict(step="String", detail="{string_line}", check="String length {string_mm} mm nock to nock."),
        dict(step="Test",
             detail="Shoot it in at partial draw before full draw. Check the limbs for cracks or lifting "
                    "glass after the first sessions.",
             check="Predicted arrow speed {v_ms} m/s ({v_fps} ft/s) with a {arrow_g} g arrow."),
    ],
    "composite": [
        dict(step="Learn first",
             detail="A horn bow is a long project with many judgements no plan can capture. Build a self bow "
                    "first and, if you can, learn alongside an experienced composite bowyer.",
             check="You have tillered at least one wooden bow successfully."),
        dict(step="Make the core",
             detail="Shape the wood or bamboo core and splice on the siyahs (length {siyah_mm} mm at "
                    "{siyah_deg}°).",
             check="Core thickness to the station table; siyah angle {siyah_deg}°."),
        dict(step="Fit and glue the horn",
             detail="Fit horn plates to the belly, groove both glue faces, glue with hide glue and bind tightly.",
             check="Tight, gap-free joint; rest 4–6 weeks before sinewing."),
        dict(step="Prepare and lay the sinew",
             detail="Dry, pound and comb the sinew into fibres; lay it on the back in thin coats soaked in hide "
                    "glue, with the bow bent into reflex.",
             check="Each coat dry before the next; total sinew layer about {sinew_mm} mm."),
        dict(step="Cure", detail="Cure for months at steady, low humidity.",
             check="Weight stable for several weeks."),
        dict(step="Tiller", detail="Brace with great care (composite limbs can twist) and tiller in small stages.",
             check="Stage forces from the tillering table; brace height {brace_mm} mm."),
        dict(step="Finish and string", detail="Seal against moisture (traditionally bark, leather or lacquer). {string_line}",
             check="Brace height {brace_mm} mm with a {string_mm} mm string."),
    ],
}

# indicative ranges in GBP; unit says what the range is for
COSTS = {
    # materials
    "yew_stave": ("Seasoned yew stave", "each", 60, 250),
    "osage_stave": ("Osage stave", "each", 80, 250),
    "hardwood_board": ("Bow-grade hardwood board", "each", 25, 70),
    "wood_lam": ("Hardwood lamination strip", "per strip-metre", 3, 10),
    "tapered_lam": ("Pre-tapered core lamination", "per strip-metre", 8, 20),
    "bamboo": ("Bamboo strip", "per strip-metre", 5, 15),
    "bow_glass": ("Bow glass (unidirectional) strip", "per strip-metre", 12, 30),
    "carbon": ("Carbon bow laminate strip", "per strip-metre", 30, 70),
    "horn": ("Horn plates", "per limb", 20, 60),
    "sinew": ("Dried sinew", "per 100 g", 10, 30),
    "hide_glue": ("Hide glue", "per 500 g", 15, 30),
    "epoxy": ("Bow-laminating epoxy", "per kit (about 500 g)", 35, 80),
    "riser_block": ("Hardwood riser block", "each", 20, 80),
    "string_buy": ("Made-to-measure bowstring", "each", 15, 40),
    "string_make": ("String material, serving thread and wax", "set", 25, 50),
    "finish": ("Finish, abrasives, grip leather, tip material", "set", 20, 45),
    "arrows": ("Arrows matched to the bow", "set of 6", 40, 120),
    # equipment
    "bow_scale": ("Bow or luggage scale", "each", 10, 30),
    "tillering_tree": ("Tillering tree (make from scrap)", "each", 0, 15),
    "stringer": ("Bow stringer", "each", 8, 20),
    "ppe": ("Safety glasses, dust masks, gloves", "set", 20, 60),
    "hand_kit": ("Bow-making hand tools you may not own (rasp, scraper, drawknife)", "set", 40, 150),
    "clamps": ("Extra clamps", "set", 40, 150),
    "form": ("Laminating form (make from MDF/plywood)", "each", 20, 60),
    "pressure": ("Pressure system (air-hose press or clamps)", "each", 40, 200),
    "heat_box": ("Heat box (insulation, heater, thermostat, cut-out)", "each", 40, 100),
    "composite_forms": ("Forms, binding cord, wedges", "set", 20, 60),
}

# what kind of supplier stocks each category (no businesses are named)
SOURCING = [
    ("Bow woods and staves",
     "Specialist bowyer and traditional-archery suppliers; hardwood timber merchants; tree surgeons and "
     "estate managers for green wood (with the landowner's permission, then season it for 1–2 years)."),
    ("Bow glass, carbon and laminating epoxy",
     "Bowyer's supply houses sell bow-specific glass, carbon and epoxy. General composites suppliers stock "
     "related materials but check that glass is unidirectional and the epoxy is rated for laminated bows."),
    ("Horn, sinew and hide glue",
     "Traditional-craft and bowyer suppliers; sinew and horn sometimes from butchers, abattoirs or tanneries "
     "(ask about provenance and cleanliness)."),
    ("Strings, serving, arrows and accessories",
     "Archery shops (in person or online) and traditional-archery suppliers. A local club is the best place "
     "to ask which ones are good."),
    ("Tools, clamps and safety kit",
     "Hardware stores and tool suppliers. Many tools can be borrowed from a makerspace, men's shed or "
     "woodworking club."),
]

REGION_NOTES = {
    "UK": ["Archery clubs affiliated to the national governing body can point you to local bowyers and courses.",
           "Native yew is protected in many places (churchyards, nature reserves): never take yew without the "
           "landowner's written permission."],
    "": ["Check local rules on shooting, transporting bows, and importing natural materials such as horn "
         "and sinew."],
}
