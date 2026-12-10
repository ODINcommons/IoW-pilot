# Proposal: funding bowsim through services, not ownership

**Status:** DRAFT. Not yet opened for consent.
**Proposed by:** SeaWizard-ODIN (to confirm before opening)
**Drafted:** 2026-12-10, with AI assistance (Claude Code). The proposer should edit it into their own words before opening it.
**Decision process:** Consent / Concern / Block, following the draft ODIN Constitution v0.1 §3.2 (unratified). See "How to respond" at the end.

---

## In one paragraph

bowsim (the bow simulator in this repository) can now give someone a design, a plain-English explanation of it, and a build plan with full-size templates. People may pay for help turning that into a real bow. This proposal says how ODIN could take that money without fencing anything off. Everything stays open under CC BY-SA 4.0. Money comes only from **services around the open material**: tailored design, support, kits, printing and workshops. All of it goes through open books, with contributors paid fairly and any surplus going to a commons fund. Nothing is sold until a practising bowyer has checked the workshop knowledge and at least one design has been built and measured.

---

## Where things stand (as of 2026-12-10)

Be clear about what is and is not true today:

* **What exists.** bowsim's simulator, its browser workspace, its wiki and its build-plan generator exist as code. They live on the branch `claude/zen-carson-7bz0g5` of this repository. They are not merged into `main`.
* **Nothing has been sold or used.** No plan has been sold, no customer exists, and no money has changed hands. Nobody outside the project has used it.
* **Every example design is flagged.** The yew longbow, horn bow and carbon recurve each have a layer over its working limit. The glass recurve fails a deliberately cautious check on its wood core. None is fit to build as it stands.
* **The workshop knowledge is unchecked.** The equipment, processes, costs and sourcing in `bowsim/src/bowsim/buildknowledge.py` are a first draft. No practising bowyer has checked them. The costs are rough ranges, not quotes.
* **ODIN has no money arrangements.** No legal entity, bank account, treasury or investor policy for ODIN is recorded in this repository. The investor policy and commons funding one-pager planned in 2025 were never written.
* **bowsim is not part of the SOLE pilot.** It shares this repository but is a separate strand. The pilot's first sessions have not yet run.

---

## What is not up for consent

The following are fixed by the licence and by the project's founding commitments. Consent cannot change them, so the proposal does not ask about them.

* **The licence floor.** Everything stays CC BY-SA 4.0: the code, the wiki, the knowledge base and every generated plan. No more restrictive licence is added, including a Peer Production License (CONTRIBUTING.md; LICENSE).
* **No paywall and no exclusivity.** The plan generator stays free to use, in the workspace and on the command line. No "premium" plans, no locked features, no DRM, no terms of use that take away what the licence grants.
* **No enclosure.** No equity, no selling bowsim or any part of ODIN, no spin-out that takes the work private (Constitution §2.2 and §5.4, draft).
* **No partners who extract.** No partners who cannot respect open knowledge (Core Protocol §4, working draft).
* **Safeguarding comes first.** Nothing here involves the pilot's children (see "Separation from the schools pilot").

One consequence follows and should be said plainly. **Anyone may sell bowsim plans, or services built on them, without asking ODIN.** That is what share-alike means. ODIN's offer has to be worth paying for on its own merits: expertise, care, convenience and trust. It cannot rest on control.

---

## What is proposed

### 1. What may be paid for

Paid work is labour and physical goods, never access:

| Service | What the buyer pays for | What stays open |
|---|---|---|
| **Tailored design** | Someone's time: understanding the archer, running and checking the optimisation, choosing materials, explaining the result | The resulting design and plan, released CC BY-SA |
| **Build support** | Plan review, tillering check-ins (photos or video), troubleshooting | Any improvements to the wiki or knowledge base that come out of it |
| **Kits** | Materials and the work of preparing them: pre-tapered laminations, forms, durable full-size templates | The kit's design files and instructions |
| **Printing** | Full-size plotter prints and bound plan packs | The PDF itself, free to download |
| **Workshops and courses** | Teaching, space, tools, materials and insurance | Course materials, published CC BY-SA |

Pay-what-you-can and donations sit alongside these. They are never a condition of using anything.

### 2. Where the money goes: open books

* **Every pound in and out is published.** It goes in a public ledger in this repository (a `finance/` log beside `ovn-contributions.md`), so anyone can see what came in, what it paid for and who received it. This is open value accounting applied to money (Constitution §5.2, draft).
* **The order of priority:**
  1. direct costs (materials, printing, insurance, fees);
  2. fair pay to the people who did the work, at a rate agreed openly before the work starts;
  3. any surplus to a **commons fund**.
* **No distributed profit.** No share of the surplus goes to anyone who did not contribute labour (Constitution §5.4, draft, the anti-extraction clause).
* **What the commons fund pays for** is itself decided by proposals like this one. Obvious first candidates are:
  * the schools pilot's real costs (safeguarding checks, session materials);
  * bowsim's upkeep;
  * paying the bowyers who verify the knowledge base.
* **Every paid contribution is logged.** It goes in `ovn-contributions.md`, with the six existing types. Being paid does not remove the duty to attribute.

### 3. Who holds the money

Something must hold money before any is taken. This proposal does **not** choose. It asks for a separate, open decision between options such as these:

* the proposer as a sole trader, with books open as above (simplest, but deepens the single-founder dependency);
* a community interest company, whose asset lock keeps surplus for community benefit;
* a cooperative owned by those who contribute;
* a fiscal-hosting arrangement that publishes its accounts.

Whichever is chosen, take legal and tax advice first. That includes product liability and insurance for selling plans, kits and courses for sporting equipment that can injure people.

### 4. Quality and safety gates

ODIN-run services hold themselves to these rules:

* **No overstressed designs.** No paid plan, kit or course for any design that bowsim flags "do not build" (the plan's own stop notice).
* **The knowledge base is checked first.** At least one practising bowyer must review `buildknowledge.py` (equipment, processes, safety, costs) before anything is sold. They are credited in the OVN log and paid if they wish.
* **Prices are refreshed and dated.** Cost ranges are updated and date-stamped before each offering.
* **Adults only for now.** Paid services and courses are for adults (18+) until a separate safeguarding review says otherwise.
* **No paid placement.** No paid placement or sponsorship in the sourcing guidance. Any supplier list is community-curated, and every relationship with a supplier is disclosed next to it.

### 5. Separation from the schools pilot

Bows can injure people, and the pilot works with children in state schools. A school or parent could reasonably ask why a children's water-learning project is also selling bow-building. So:

* bowsim services are run and described as a **separate strand** of ODIN, not part of the SOLE pilot;
* no pilot session, artefact or child's contribution is connected with bowsim, and bowsim is never used with pilot children, unless a separate proposal and safeguarding review allows it;
* this proposal also asks whether bowsim should move to **its own repository** under the ODINcommons organisation, with its history and attribution kept, so the pilot repository stays focused on the pilot.

### 6. Reciprocity: asked for, not required

The licence cannot require anyone to give back, and this proposal does not try to make it. It does set a published norm. Anyone selling services on bowsim is **invited** to:

* send improvements upstream;
* credit the project visibly;
* consider contributing to the commons fund.

This is a request made in good faith, not a condition of use.

---

## How it would happen, in stages

No stage starts until the one before it is done, and each one is recorded in this repository.

| Stage | What happens | Money? | Done when |
|---|---|---|---|
| **0. Decide** | Open this proposal; gather consent, concerns and blocks; record the outcome below and in the project's decision chronicle | No | Outcome recorded |
| **1. Make it buildable** | Merge bowsim to `main` (or move it to its own repository); a bowyer reviews the knowledge base; produce at least one design that passes every check; build it, measure it (draw weight, force-draw, arrow speed) and calibrate the materials | No | One real bow built, measured and written up |
| **2. Choose who holds money** | A separate proposal picks the arrangement; take legal, tax and insurance advice | No | Arrangement in place, finance log created |
| **3. Small open trial** | Offer a few tailored plans or one workshop, pay-what-you-can, books open, feedback published | Yes, small | Trial written up |
| **4. Review** | Continue, change or stop, against the criteria below | Depends | Review recorded |

Stopping at any stage is a legitimate outcome. A strand that ends, documented, is compost, not failure (Constitution §6.4, draft).

---

## How we will know if it is working

At the stage 4 review, ask:

* Did income cover direct costs, and were contributors paid the rates agreed?
* Did anything get fenced off, or did anyone report feeling locked out? (It should be no.)
* Were there any safety incidents, or near misses with a plan, kit or course? (There must be none.)
* Did work flow back into the commons: wiki fixes, knowledge-base corrections, calibrated material data, new contributors?
* Did it pull time and attention away from the schools pilot? If so, it is costing more than it earns.

---

## Concerns worth raising

So responders do not have to find them alone:

* **Focus.** The schools pilot has not run a session yet. A side business could eat the time it needs.
* **The founder bottleneck.** With one active driver, "services" means one person's time, and the open-books commitment adds admin work.
* **Liability.** Plans and kits for equipment that can injure people need insurance and careful wording. This draft is not legal advice.
* **Reputation.** Archery next to a children's project needs the separation in section 5 to be real, not just stated.
* **Whether people will pay.** There is no evidence yet that anyone will pay for these services. Stage 3 exists to find out cheaply.

---

## How to respond

Respond on a GitHub issue or pull request that links to this file. Use one of three signals, each with a short reason:

* **Consent.** "I can live with this and support trying it."
* **Concern.** "I can live with it, but this needs addressing: …" Under the draft protocol, the proposal does not move forward until each concern is addressed, by changing the proposal rather than dropping it.
* **Block.** Only for a breach of ODIN's core values, and it **must** include a constructive alternative.

**Open period:** [to set when opening, for example four weeks].

A note on legitimacy. As of 2026-12-10 the Constitution is an unratified draft, the Hexagon council has never met, and the proposer is the only contributor recorded in `ovn-contributions.md`. A decision made now is therefore a decision of whoever takes part. It is recorded openly so that it can be revisited when more people join. Following the draft process anyway is how it earns the right to be ratified. That process cannot override the fixed points listed above.

---

## Decision record

*To be completed when the open period closes.*

| Date | Responder | Signal | Summary |
|---|---|---|---|
| | | | |

**Outcome:** [adopted / adopted with changes / not adopted]
**Follow-ups:**
* Add an entry to the decision chronicle (`.claude/skills/odin-decision-archaeology`).
* Log contributions in `ovn-contributions.md`.

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
