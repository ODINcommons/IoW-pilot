"""Parametric bow geometry: riser, limb profile curve, width/thickness tapers.

Coordinate system (half bow, upper limb, all lengths in metres):

    y  ^  along the bow (grip centre at y = 0, upper limb tip at y > 0)
       |
       +----> x   toward the archer (draw direction).  The target is at -x.

* The arrow pivot point / grip throat is the origin.  Brace height and draw
  length are measured from it along +x.
* The limb *back* faces -x (target), the *belly* faces +x (archer).
* Heading angle ``psi`` is measured CCW from +x; a limb pointing straight up
  has psi = 90 deg.  A positive turn (CCW) bends the limb toward the back,
  i.e. the reflex / recurve direction.  Curvature kappa = d psi / ds.
* The profile curve is the **back** surface of the limb.  Layers are stacked
  from the back toward the belly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Sequence

import numpy as np
from scipy.interpolate import PchipInterpolator, CubicSpline

PHI = (1.0 + 5.0 ** 0.5) / 2.0
GOLDEN_SPIRAL_B = 2.0 * np.log(PHI) / np.pi   # growth rate of the golden (Fibonacci) spiral


# --------------------------------------------------------------------------------------
# Tapers
# --------------------------------------------------------------------------------------

class Taper:
    """Strictly positive 1-D taper along the limb, interpolated with a monotone
    piecewise-cubic Hermite (Fritsch-Carlson / PCHIP) interpolant.

    PCHIP never overshoots its knot values, so with positive knots the
    dimension stays strictly positive everywhere.  Note: PCHIP is C1, not C2;
    no cubic spline can be both C2 and shape-preserving in general, so we
    prefer guaranteed positivity/monotonicity over the extra smoothness.
    """

    def __init__(self, pos: Sequence[float], values: Sequence[float]):
        pos = np.asarray(pos, float)
        values = np.asarray(values, float)
        if pos.shape != values.shape or pos.ndim != 1:
            raise ValueError("taper pos/values must be 1-D and the same length")
        if np.any(values <= 0):
            raise ValueError("taper values must be strictly positive")
        order = np.argsort(pos)
        pos, values = pos[order], values[order]
        if np.any(np.diff(pos) <= 0):
            raise ValueError("taper positions must be distinct")
        self.pos, self.values = pos, values
        self._f = None if len(pos) == 1 else PchipInterpolator(pos, values, extrapolate=False)

    def __call__(self, rel):
        rel = np.clip(np.asarray(rel, float), self.pos[0], self.pos[-1])
        if self._f is None:
            return np.full_like(rel, self.values[0], dtype=float)
        return self._f(rel)

    @staticmethod
    def constant(v: float) -> "Taper":
        return Taper([0.0], [v])


# --------------------------------------------------------------------------------------
# Profile segments (each defined by its curvature function on [0, length])
# --------------------------------------------------------------------------------------

@dataclass
class Segment:
    length: float                 # [m]
    rigid: bool = False
    kind: str = "line"

    def curvature(self, sig: np.ndarray) -> np.ndarray:  # pragma: no cover - abstract
        return np.zeros_like(sig)

    def turn(self) -> float:
        """Exact total heading change of the segment [rad] (used for accuracy)."""
        sig = np.linspace(0, self.length, 4001)
        return float(np.trapezoid(self.curvature(sig), sig))


@dataclass
class LineSegment(Segment):
    def curvature(self, sig):
        return np.zeros_like(sig)

    def turn(self):
        return 0.0


@dataclass
class ArcSegment(Segment):
    turn_rad: float = 0.0

    def curvature(self, sig):
        return np.full_like(sig, self.turn_rad / self.length)

    def turn(self):
        return self.turn_rad


@dataclass
class ClothoidSegment(Segment):
    """Euler spiral: curvature varies linearly from k0 to k1 [1/m]."""
    k0: float = 0.0
    k1: float = 0.0

    def curvature(self, sig):
        return self.k0 + (self.k1 - self.k0) * sig / self.length

    def turn(self):
        return 0.5 * (self.k0 + self.k1) * self.length


@dataclass
class LogSpiralSegment(Segment):
    """Logarithmic spiral curling toward its pole; growth b = 2 ln(phi)/pi gives
    the golden / Fibonacci spiral.  Radius of curvature rho = b * (sigma0 - s),
    where sigma0 is the arc distance to the pole, chosen so the segment turns by
    ``turn_rad`` over its length."""
    turn_rad: float = 0.0
    b: float = GOLDEN_SPIRAL_B

    def _sigma0(self):
        a = abs(self.turn_rad)
        if a == 0:
            return np.inf
        return self.length / (1.0 - np.exp(-self.b * a))

    def curvature(self, sig):
        s0 = self._sigma0()
        if np.isinf(s0):
            return np.zeros_like(sig)
        return np.sign(self.turn_rad) / (self.b * (s0 - sig))

    def turn(self):
        return self.turn_rad


@dataclass
class CurvatureSplineSegment(Segment):
    """Curvature given at relative knots in [0, 1], interpolated by a natural
    cubic spline -> a G2-continuous free-form curve."""
    knots: Sequence[float] = (0.0, 1.0)
    kappas: Sequence[float] = (0.0, 0.0)

    def __post_init__(self):
        k = np.asarray(self.knots, float)
        v = np.asarray(self.kappas, float)
        if len(k) == 1:
            self._f = lambda r: np.full_like(r, v[0])
        elif len(k) == 2:
            self._f = lambda r: np.interp(r, k, v)
        else:
            self._f = CubicSpline(k, v, bc_type="natural")

    def curvature(self, sig):
        return self._f(sig / self.length)


@dataclass
class KinkSegment(Segment):
    """Zero-length heading jump (e.g. the joint between a limb and a rigid siyah)."""
    turn_rad: float = 0.0

    def curvature(self, sig):
        return np.zeros_like(sig)

    def turn(self):
        return self.turn_rad


# --------------------------------------------------------------------------------------
# Profile curve
# --------------------------------------------------------------------------------------

@dataclass
class Profile:
    s: np.ndarray        # arc length from the limb root (pocket) [m]
    x: np.ndarray
    y: np.ndarray
    psi: np.ndarray      # heading [rad]
    kappa: np.ndarray
    breaks: List[float]  # arc lengths of segment boundaries (incl. 0 and L)
    kinks: List[float]   # arc lengths of heading jumps
    rigid_ranges: List[tuple]
    length: float

    def point(self, s):
        return np.interp(s, self.s, self.x), np.interp(s, self.s, self.y)

    def heading(self, s, eps=1e-9):
        """Heading at s (average of both sides at a kink)."""
        a = np.interp(np.clip(s - eps, 0, self.length), self.s, self.psi)
        b = np.interp(np.clip(s + eps, 0, self.length), self.s, self.psi)
        return 0.5 * (a + b)

    def is_rigid(self, s):
        s = np.atleast_1d(s)
        out = np.zeros(s.shape, bool)
        for a, b in self.rigid_ranges:
            out |= (s >= a - 1e-12) & (s <= b + 1e-12)
        return out


def build_profile(segments: Sequence[Segment], x0: float, y0: float, psi0: float,
                  points_per_metre: int = 8000) -> Profile:
    s_all, x_all, y_all, psi_all, k_all = [0.0], [x0], [y0], [psi0], [0.0]
    breaks, kinks, rigid_ranges = [0.0], [], []
    s, x, y, psi = 0.0, x0, y0, psi0
    for seg in segments:
        if isinstance(seg, KinkSegment) or seg.length == 0:
            psi += seg.turn()
            kinks.append(s)
            s_all.append(s); x_all.append(x); y_all.append(y); psi_all.append(psi); k_all.append(0.0)
            continue
        n = max(64, int(seg.length * points_per_metre))
        sig = np.linspace(0.0, seg.length, n + 1)
        kap = seg.curvature(sig)
        # heading via cumulative trapezoid, then rescale to the exact segment turn
        dpsi = np.concatenate([[0.0], np.cumsum(0.5 * (kap[1:] + kap[:-1]) * np.diff(sig))])
        exact = seg.turn()
        if abs(dpsi[-1]) > 1e-14:
            dpsi *= exact / dpsi[-1]
        ps = psi + dpsi
        # positions: integrate (cos psi, sin psi) with Simpson-like midpoint rule
        pm = 0.5 * (ps[1:] + ps[:-1])
        ds = np.diff(sig)
        # second-order correction: chord of a circular arc with heading change d
        dd = np.diff(ps)
        corr = np.where(np.abs(dd) > 1e-12, np.sin(dd / 2) / (dd / 2 + 1e-300), 1.0)
        xs = x + np.concatenate([[0.0], np.cumsum(ds * corr * np.cos(pm))])
        ys = y + np.concatenate([[0.0], np.cumsum(ds * corr * np.sin(pm))])
        if seg.rigid:
            rigid_ranges.append((s, s + seg.length))
        s_all.extend((s + sig[1:]).tolist()); x_all.extend(xs[1:].tolist())
        y_all.extend(ys[1:].tolist()); psi_all.extend(ps[1:].tolist()); k_all.extend(kap[1:].tolist())
        s += seg.length; x, y, psi = xs[-1], ys[-1], ps[-1]
        breaks.append(s)
    if breaks[-1] != s:
        breaks.append(s)
    # merge adjacent rigid ranges
    merged = []
    for a, b in rigid_ranges:
        if merged and abs(merged[-1][1] - a) < 1e-12:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    return Profile(np.array(s_all), np.array(x_all), np.array(y_all), np.array(psi_all),
                   np.array(k_all), sorted(set(breaks + kinks)), kinks, merged, s)


# --------------------------------------------------------------------------------------
# Riser and golden-ratio layout
# --------------------------------------------------------------------------------------

@dataclass
class Riser:
    half_length: float          # L0 [m]
    setback: float = 0.0        # + = reflex (pockets toward the target, -x)
    limb_angle: float = 0.0     # [rad] limb heading at the pocket relative to vertical, + = toward back
    fadeout: float = 0.0        # [m] length of the stiffened fadeout region on the limb
    fadeout_factor: float = 5.0  # stiffness multiplier at the root of the fadeout
    grip_width: float = 0.03    # [m] (drawing / golden layout only)
    grip_depth: float = 0.03 * PHI
    shelf_height: float | None = None  # [m] above grip centre (drawing only)

    @property
    def pocket(self):
        return np.array([-self.setback, self.half_length])

    @property
    def pocket_heading(self):
        return np.pi / 2 + self.limb_angle

    def fadeout_multiplier(self, s_limb):
        """Stiffness multiplier along the limb (1 outside the fadeout)."""
        s_limb = np.asarray(s_limb, float)
        if self.fadeout <= 0 or self.fadeout_factor <= 1:
            return np.ones_like(s_limb)
        r = np.clip(s_limb / self.fadeout, 0, 1)
        smooth = 1 - (3 * r ** 2 - 2 * r ** 3)       # 1 -> 0 smoothstep
        return 1 + (self.fadeout_factor - 1) * smooth

    def outline(self, n=60):
        """A simple closed outline of the (upper half) riser for plotting."""
        p = self.pocket
        t = np.linspace(0, 1, n)
        back_x = -0.5 * self.grip_depth * (1 - t) + p[0] * t - 0.004 * np.sin(np.pi * t)
        belly_x = 0.5 * self.grip_depth * (1 - t) + (p[0] + 0.012) * t
        y = t * self.half_length
        return np.concatenate([back_x, belly_x[::-1]]), np.concatenate([y, y[::-1]])


def golden_riser_layout(riser_length: float, grip_width: float = 0.03) -> dict:
    """Golden-ratio (phi = 1.618) riser layout generator.

    * Arrow-shelf split: the riser is divided L1 : L2 = phi : 1 with
      L1 = L_riser / phi measured from the lower end, which puts the shelf
      0.118 L_riser above the grip centre.
    * Grip oval: depth / width = phi.
    * Fadeout length: L_riser / phi^4 (a short, feather-thin transition).
    * Nested golden ellipses (A/B = phi), each scaled by 1/phi, for the
      riser silhouette.
    Returns lengths in metres plus outline polylines (for plotting).
    """
    L = riser_length
    L1 = L / PHI
    shelf = -L / 2 + L1
    fade = L / PHI ** 4
    ellipses = []
    a = L / 2
    for k in range(5):
        b = a / PHI
        th = np.linspace(0, 2 * np.pi, 120)
        # long axis along the bow (y), centred on the grip
        ellipses.append({"semi_major": a, "semi_minor": b,
                         "x": (b * np.cos(th)).tolist(), "y": (a * np.sin(th)).tolist()})
        a /= PHI
    return {
        "phi": PHI,
        "riser_length": L,
        "shelf_split_L1": L1,
        "shelf_height_above_grip": shelf,
        "grip_width": grip_width,
        "grip_depth": grip_width * PHI,
        "fadeout_length": fade,
        "ellipses": ellipses,
    }


# --------------------------------------------------------------------------------------
# Meshing
# --------------------------------------------------------------------------------------

def mesh_stations(profile: Profile, n_elements: int, min_per_piece: int = 1) -> np.ndarray:
    """Node arc-length stations; every segment boundary/kink is a node, elements
    are distributed proportionally to length."""
    br = np.array(sorted(set(np.round(profile.breaks, 12))))
    br = br[(br >= 0) & (br <= profile.length + 1e-12)]
    pieces = np.diff(br)
    keep = pieces > 1e-9
    starts, lens = br[:-1][keep], pieces[keep]
    counts = np.maximum(min_per_piece, np.round(n_elements * lens / lens.sum()).astype(int))
    s = [0.0]
    for a, l, c in zip(starts, lens, counts):
        s.extend((a + l * np.arange(1, c + 1) / c).tolist())
    return np.array(s)
