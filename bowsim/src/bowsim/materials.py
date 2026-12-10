"""Material and string-material preset library.

All values are *indicative* literature/bowyer-practice figures meant as editable
starting points, not certified design allowables. Wood and natural materials
vary by +/-30 % between samples; calibrate against your own stock (e.g. a
simple three-point bending test) before trusting absolute numbers.

Units used throughout the library (converted to SI at load time):
    E, G        GPa
    rho         kg/m^3
    sigma_t/c   MPa   (tensile / compressive working limits, positive numbers)
"""

from __future__ import annotations

from dataclasses import dataclass, asdict, replace
from typing import Dict


@dataclass(frozen=True)
class Material:
    name: str
    E: float          # Young's modulus along the limb axis [Pa]
    G: float          # shear modulus [Pa] (used for future Timoshenko / torsion checks)
    rho: float        # density [kg/m^3]
    sigma_t: float    # tensile working limit [Pa]
    sigma_c: float    # compressive working limit [Pa]
    category: str = "custom"
    notes: str = ""

    @staticmethod
    def from_user_units(name, E_GPa, G_GPa, rho, sigma_t_MPa, sigma_c_MPa,
                        category="custom", notes=""):
        return Material(name, E_GPa * 1e9, G_GPa * 1e9, rho,
                        sigma_t_MPa * 1e6, sigma_c_MPa * 1e6, category, notes)

    def to_user_units(self) -> dict:
        return {"name": self.name, "E_GPa": self.E / 1e9, "G_GPa": self.G / 1e9,
                "rho": self.rho, "sigma_t_MPa": self.sigma_t / 1e6,
                "sigma_c_MPa": self.sigma_c / 1e6, "category": self.category,
                "notes": self.notes}


@dataclass(frozen=True)
class StringMaterial:
    name: str
    strand_EA: float        # axial stiffness of ONE strand [N]
    strand_density: float   # linear density of ONE strand [kg/m]
    damping_ratio: float    # modal damping ratio for the string (dynamics)
    strand_break: float     # break load of one strand [N]
    notes: str = ""


_M = Material.from_user_units

# key -> Material.  Keys are what you reference from JSON ("material": "yew_heart").
MATERIALS: Dict[str, Material] = {
    # ---- Natural / traditional -------------------------------------------
    "yew_heart": _M("European Yew (heartwood)", 9.0, 0.6, 670, 120, 75, "natural",
                    "Compression-strong belly wood."),
    "yew_sap": _M("European Yew (sapwood)", 7.5, 0.5, 620, 135, 55, "natural",
                  "Tension-strong natural backing."),
    "osage": _M("Osage Orange", 11.6, 0.8, 850, 140, 70, "natural"),
    "hard_maple": _M("Hard (Rock) Maple", 12.6, 0.9, 705, 110, 55, "natural",
                     "Common laminated-bow core. Between glass/carbon facings the core runs at "
                     "the facing strain; its unconfined compressive limit is conservative there."),
    "horn": _M("Water Buffalo Horn", 3.0, 1.1, 1300, 100, 140, "natural",
               "Belly of composite (horn-wood-sinew) bows."),
    "sinew": _M("Sinew (in hide glue)", 1.3, 0.4, 1200, 110, 30, "natural",
                "Tension backing; very low compressive strength."),
    "hide_glue": _M("Hide / Fish Glue", 2.5, 0.9, 1270, 40, 60, "natural",
                    "Thin bond lines; minor structural contribution."),
    "bamboo": _M("Bamboo (culm wall)", 18.0, 1.0, 750, 200, 70, "natural"),
    # ---- Modern / aerospace ------------------------------------------------
    "e_glass": _M("UD E-Glass pultrusion (bow glass)", 41, 4.5, 1950, 900, 650, "modern"),
    "s_glass": _M("UD S-Glass pultrusion", 50, 5.0, 1990, 1400, 900, "modern"),
    "r_glass": _M("UD R-Glass pultrusion", 48, 5.0, 2000, 1200, 850, "modern"),
    "carbon_sm": _M("UD Carbon, standard modulus", 135, 4.5, 1550, 2000, 1200, "modern"),
    "carbon_im": _M("UD Carbon, intermediate modulus", 165, 5.0, 1580, 2400, 1300, "modern"),
    "carbon_hm": _M("UD Carbon, high modulus", 230, 5.0, 1600, 1500, 800, "modern",
                    "Stiff but brittle; low strain to failure."),
    "carbon_45": _M("Carbon +/-45 deg plies", 17, 33, 1550, 150, 150, "modern",
                    "Torsion/shear layer; little bending contribution."),
    "aramid_honeycomb": _M("Aramid (Nomex-type) honeycomb core", 0.05, 0.04, 64, 2, 2, "modern",
                           "Ultra-light core; check shear separately."),
    "epoxy": _M("Epoxy (neat resin bond line)", 3.0, 1.1, 1150, 60, 100, "modern"),
    # ---- Riser / rigid parts ----------------------------------------------
    "aluminium_7075": _M("Aluminium 7075-T6", 71.7, 26.9, 2810, 400, 400, "rigid"),
}

STRING_MATERIALS: Dict[str, StringMaterial] = {
    # Indicative per-strand values; calibrate with a measured string stretch.
    "dacron": StringMaterial("Dacron B-50 (polyester)", 3_500.0, 1.9e-4, 0.05, 222.0,
                             "High stretch, forgiving; traditional bows."),
    "fastflight": StringMaterial("FastFlight / Dyneema (HMPE)", 13_000.0, 1.2e-4, 0.02, 400.0,
                                 "Low stretch; check bow is rated for it."),
    "kevlar": StringMaterial("Kevlar (aramid)", 7_500.0, 1.5e-4, 0.03, 350.0,
                             "Low stretch but abrades/fatigues quickly."),
}


def get_material(key_or_obj, custom: Dict[str, Material] | None = None) -> Material:
    if isinstance(key_or_obj, Material):
        return key_or_obj
    custom = custom or {}
    if key_or_obj in custom:
        return custom[key_or_obj]
    try:
        return MATERIALS[key_or_obj]
    except KeyError:
        raise KeyError(f"Unknown material '{key_or_obj}'. Known: "
                       f"{sorted(set(MATERIALS) | set(custom))}") from None


def get_string_material(key: str, custom: Dict[str, StringMaterial] | None = None) -> StringMaterial:
    custom = custom or {}
    if key in custom:
        return custom[key]
    try:
        return STRING_MATERIALS[key]
    except KeyError:
        raise KeyError(f"Unknown string material '{key}'. Known: "
                       f"{sorted(set(STRING_MATERIALS) | set(custom))}") from None


def library_as_dict() -> dict:
    return {
        "materials": {k: m.to_user_units() for k, m in MATERIALS.items()},
        "strings": {k: asdict(s) for k, s in STRING_MATERIALS.items()},
    }


__all__ = ["Material", "StringMaterial", "MATERIALS", "STRING_MATERIALS",
           "get_material", "get_string_material", "library_as_dict", "replace"]
