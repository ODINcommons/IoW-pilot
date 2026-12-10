"""Cross-section mechanics: multi-layer laminates and shaped single-material sections.

Section coordinate ``y`` is measured from the reference line (the limb *back*)
positive toward the back, so every layer lives at y <= 0.  With axial strain
``eps`` of the reference line and curvature change ``kappa`` (positive toward
the back) the fibre stress is

    sigma(y) = E (eps - kappa * y)

and the section stiffnesses are

    C_ee = sum E_i A_i,   C_ek = -sum E_i A_i y_i,   C_kk = sum E_i I_i(ref)

so that  N = C_ee eps + C_ek kappa,  M = C_ek eps + C_kk kappa.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

import numpy as np

from .materials import Material

# shape -> (area_factor A/(w h), alpha = I_c/(A e^2), centroid depth from back / h)
# alpha uses e = distance from the centroid to the extreme fibre.
SHAPES = {
    "rectangular": (1.0, 1.0 / 3.0, 0.5),
    "elliptical": (np.pi / 4.0, 0.250, 0.5),
    # D-section (flat back, rounded belly); area factor and centroid are
    # indicative - override them for your own section.
    "d_shape": (0.75, 0.255, 0.45),
    # Hollow circular ring with inner/outer diameter ratio 0.90:
    # alpha = (1 + k^2)/4 = 0.453, area factor = pi (1 - k^2)/4.
    "ring": (np.pi * (1 - 0.812) / 4.0, 0.453, 0.5),
}


@dataclass
class Fibre:
    layer: int
    material: Material
    y: float          # fibre position [m]
    where: str        # "back" / "belly" side of the layer


@dataclass
class Section:
    width: float
    thickness: float          # total
    Cee: float
    Cek: float
    Ckk: float
    rhoA: float               # mass per unit length [kg/m]
    rhoI: float               # rotary inertia per unit length about the centroid [kg m]
    fibres: List[Fibre] = field(default_factory=list)

    @property
    def EI_neutral(self) -> float:
        return self.Ckk - self.Cek ** 2 / self.Cee

    @property
    def neutral_axis(self) -> float:
        """Position of the neutral axis (y, negative = below the back)."""
        return -self.Cek / self.Cee

    def stresses(self, eps, kappa):
        """Fibre stresses for arrays of eps/kappa -> array (..., n_fibres)."""
        eps = np.asarray(eps, float)[..., None]
        kappa = np.asarray(kappa, float)[..., None]
        E = np.array([f.material.E for f in self.fibres])
        y = np.array([f.y for f in self.fibres])
        return E * (eps - kappa * y)


def laminate_section(width: float, layers: Sequence[Tuple[Material, float]]) -> Section:
    """Rectangular multi-layer laminate. ``layers`` ordered back -> belly."""
    if width <= 0:
        raise ValueError("width must be positive")
    Cee = Cek = Ckk = rhoA = 0.0
    fibres = []
    y_top = 0.0
    parts = []
    for i, (mat, h) in enumerate(layers):
        if h <= 0:
            raise ValueError("layer thickness must be positive")
        y_bot = y_top - h
        A = width * h
        yc = 0.5 * (y_top + y_bot)
        I_ref = width * h ** 3 / 12.0 + A * yc ** 2
        Cee += mat.E * A
        Cek += -mat.E * A * yc
        Ckk += mat.E * I_ref
        rhoA += mat.rho * A
        parts.append((mat, A, yc, h))
        fibres.append(Fibre(i, mat, y_top, "back"))
        fibres.append(Fibre(i, mat, y_bot, "belly"))
        y_top = y_bot
    total = -y_top
    # rotary inertia about the mass centroid
    ym = sum(m.rho * A * yc for m, A, yc, h in parts) / rhoA
    rhoI = sum(m.rho * (width * h ** 3 / 12.0 + A * (yc - ym) ** 2) for m, A, yc, h in parts)
    return Section(width, total, Cee, Cek, Ckk, rhoA, rhoI, fibres)


def shaped_section(width: float, thickness: float, material: Material, shape: str,
                   area_factor: float | None = None, alpha: float | None = None,
                   centroid_ratio: float | None = None) -> Section:
    """Single-material non-rectangular section described by shape factors."""
    af0, al0, c0 = SHAPES[shape]
    af = af0 if area_factor is None else area_factor
    al = al0 if alpha is None else alpha
    c = c0 if centroid_ratio is None else centroid_ratio
    A = af * width * thickness
    e = max(c, 1 - c) * thickness
    Ic = al * A * e ** 2
    yc = -c * thickness
    E = material.E
    Cee = E * A
    Cek = -E * A * yc
    Ckk = E * (Ic + A * yc ** 2)
    fibres = [Fibre(0, material, 0.0, "back"), Fibre(0, material, -thickness, "belly")]
    return Section(width, thickness, Cee, Cek, Ckk, material.rho * A, material.rho * Ic, fibres)
