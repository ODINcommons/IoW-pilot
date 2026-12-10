# Material library

The materials bowsim knows, with the numbers it uses. Natural materials vary a lot from piece to piece (±30 % is normal), so treat these as typical values and override them with your own measurements in a model's `materials` block.

> This page is generated from `src/bowsim/materials.py` by `bowsim wiki`. Edit that file, not this page.

---

## How to read the table

* **Stiffness (E)** – how hard the material is to bend or stretch. Stiffer is not automatically better: a stiff material just needs to be thinner.
* **Tension and compression limits** – the stress at which it starts to fail or take a permanent bend. The back of a limb is stretched (tension), the belly is squashed (compression); see [materials](materials.md).
* **Density** – mass per volume. Light limbs make fast bows.
* **Energy per kg** – how much energy a kilogram of the material can store in bending before its weaker side reaches its limit (σ² / 2Eρ, using the lower of the two limits). It is a rough figure of merit for limb materials: it explains why glass and carbon make such light, efficient limbs, and why yew was prized.

---

## Limb materials

| Material | Key | Kind | Stiffness E (GPa) | Tension limit (MPa) | Compression limit (MPa) | Density (kg/m³) | Energy per kg (J/kg) | Notes |
|---|---|---|---:|---:|---:|---:|---:|---|
| UD S-Glass pultrusion | `s_glass` | modern | 50.0 | 1400 | 900 | 1990 | 4070 |  |
| UD R-Glass pultrusion | `r_glass` | modern | 48.0 | 1200 | 850 | 2000 | 3763 |  |
| UD Carbon, standard modulus | `carbon_sm` | modern | 135.0 | 2000 | 1200 | 1550 | 3441 |  |
| UD Carbon, intermediate modulus | `carbon_im` | modern | 165.0 | 2400 | 1300 | 1580 | 3241 |  |
| UD E-Glass pultrusion (bow glass) | `e_glass` | modern | 41.0 | 900 | 650 | 1950 | 2642 |  |
| UD Carbon, high modulus | `carbon_hm` | modern | 230.0 | 1500 | 800 | 1600 | 870 | Stiff but brittle; low strain to failure. |
| Aramid (Nomex-type) honeycomb core | `aramid_honeycomb` | modern | 0.1 | 2 | 2 | 64 | 625 | Ultra-light core; check shear separately. |
| Epoxy (neat resin bond line) | `epoxy` | modern | 3.0 | 60 | 100 | 1150 | 522 |  |
| Carbon +/-45 deg plies | `carbon_45` | modern | 17.0 | 150 | 150 | 1550 | 427 | Torsion/shear layer; little bending contribution. |
| Water Buffalo Horn | `horn` | natural | 3.0 | 100 | 140 | 1300 | 1282 | Belly of composite (horn-wood-sinew) bows. |
| European Yew (heartwood) | `yew_heart` | natural | 9.0 | 120 | 75 | 670 | 466 | Compression-strong belly wood. |
| European Yew (sapwood) | `yew_sap` | natural | 7.5 | 135 | 55 | 620 | 325 | Tension-strong natural backing. |
| Sinew (in hide glue) | `sinew` | natural | 1.3 | 110 | 30 | 1200 | 288 | Tension backing; very low compressive strength. |
| Hide / Fish Glue | `hide_glue` | natural | 2.5 | 40 | 60 | 1270 | 252 | Thin bond lines; minor structural contribution. |
| Osage Orange | `osage` | natural | 11.6 | 140 | 70 | 850 | 248 |  |
| Bamboo (culm wall) | `bamboo` | natural | 18.0 | 200 | 70 | 750 | 181 |  |
| Hard (Rock) Maple | `hard_maple` | natural | 12.6 | 110 | 55 | 705 | 170 | Common laminated-bow core. Between glass/carbon facings the core runs at the facing strain; its unconfined compressive limit is conservative there. |
| Aluminium 7075-T6 | `aluminium_7075` | rigid | 71.7 | 400 | 400 | 2810 | 397 |  |

---

## String materials

| Material | Key | Notes |
|---|---|---|
| Dacron B-50 (polyester) | `dacron` | High stretch, forgiving; traditional bows. |
| FastFlight / Dyneema (HMPE) | `fastflight` | Low stretch; check bow is rated for it. |
| Kevlar (aramid) | `kevlar` | Low stretch but abrades/fatigues quickly. |

---

*This document is licensed under CC BY-SA 4.0. Fork it, adapt it, translate it. Carry the attribution.*
