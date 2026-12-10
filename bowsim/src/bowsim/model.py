"""The bow design schema (JSON <-> Python), using pydantic v2.

User-facing units are bowyer-friendly: millimetres, degrees, grams, GPa/MPa.
Everything is converted to SI when the model is built (``bowsim.build``).

Export the JSON Schema with ``bowsim schema`` or ``BowModel.model_json_schema()``.
"""

from __future__ import annotations

from typing import Annotated, Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- tapers
class TaperSpec(_Base):
    """Knot values along the limb; ``pos`` is relative arc length 0 (root) .. 1 (tip)."""
    pos: List[float]
    mm: List[float]

    @model_validator(mode="after")
    def _check(self):
        if len(self.pos) != len(self.mm) or not self.pos:
            raise ValueError("pos and mm must have the same, non-zero length")
        if any(v <= 0 for v in self.mm):
            raise ValueError("taper values must be > 0")
        return self


TaperLike = Union[float, TaperSpec]


# ---------------------------------------------------------------- profile segments
class _Seg(_Base):
    rigid: bool = Field(False, description="Treat as rigid (e.g. a static-recurve siyah).")


class LineSpec(_Seg):
    type: Literal["line"] = "line"
    length_mm: float = Field(gt=0)


class ArcSpec(_Seg):
    type: Literal["arc"] = "arc"
    length_mm: float = Field(gt=0)
    turn_deg: float = Field(description="Heading change; + toward the back (reflex/recurve).")


class ClothoidSpec(_Seg):
    type: Literal["clothoid"] = "clothoid"
    length_mm: float = Field(gt=0)
    k0_per_m: float = 0.0
    k1_per_m: float = 0.0


class SpiralSpec(_Seg):
    """Logarithmic spiral curling toward its pole; the default growth is the
    golden / Fibonacci spiral (b = 2 ln(phi)/pi)."""
    type: Literal["spiral"] = "spiral"
    length_mm: float = Field(gt=0)
    turn_deg: float
    growth: Optional[float] = Field(None, description="Spiral growth b; default golden.")


class CurvatureSplineSpec(_Seg):
    type: Literal["curvature_spline"] = "curvature_spline"
    length_mm: float = Field(gt=0)
    pos: List[float] = Field(description="Relative knots 0..1 within the segment.")
    curvature_per_m: List[float]


class KinkSpec(_Seg):
    type: Literal["kink"] = "kink"
    turn_deg: float


SegmentSpec = Annotated[Union[LineSpec, ArcSpec, ClothoidSpec, SpiralSpec,
                              CurvatureSplineSpec, KinkSpec], Field(discriminator="type")]


# ---------------------------------------------------------------- parts
class RiserSpec(_Base):
    length_mm: float = Field(400.0, gt=0, description="Full riser length 2*L0.")
    setback_mm: float = Field(0.0, description="Pocket offset; + = reflex (pockets toward target), - = deflex.")
    limb_angle_deg: float = Field(0.0, description="Limb heading at the pocket vs. vertical; + toward the back.")
    fadeout_mm: Optional[float] = Field(None, ge=0, description="Stiffened fadeout length on the limb.")
    fadeout_stiffness_factor: float = Field(5.0, ge=1)
    grip_width_mm: float = 30.0
    golden_layout: bool = Field(False, description="Derive shelf split, grip oval and fadeout from phi.")


class LayerSpec(_Base):
    material: str
    thickness: TaperLike = Field(description="mm, constant or a taper")


class SiyahSpec(_Base):
    """Rigid static-recurve ear appended to the limb tip."""
    length_mm: float = Field(gt=0)
    angle_deg: float = Field(description="Kink between limb end and ear; + toward the back.")
    bridge_height_mm: float = Field(0.0, ge=0, description="String bridge height at the ear base (0 = none).")
    mass_g: float = Field(0.0, ge=0, description="Extra ear mass (dynamics).")
    inertia_kgm2: float = Field(0.0, ge=0, description="Ear rotational inertia J_e (dynamics).")


class SectionShapeSpec(_Base):
    shape: Literal["laminate", "elliptical", "d_shape", "ring", "rectangular"] = "laminate"
    area_factor: Optional[float] = None
    alpha: Optional[float] = Field(None, description="I / (A e^2) override.")
    centroid_ratio: Optional[float] = None


class LimbSpec(_Base):
    profile: List[SegmentSpec]
    width: TaperLike
    layers: List[LayerSpec] = Field(min_length=1, description="Ordered back -> belly.")
    section: SectionShapeSpec = SectionShapeSpec()
    siyah: Optional[SiyahSpec] = None
    elements: int = Field(40, ge=4, le=400)
    contact: bool = Field(True, description="String/limb contact (needed for recurves).")


class MaterialSpec(_Base):
    name: Optional[str] = None
    E_GPa: float = Field(gt=0)
    G_GPa: float = Field(1.0, gt=0)
    rho: float = Field(gt=0)
    sigma_t_MPa: float = Field(gt=0)
    sigma_c_MPa: float = Field(gt=0)
    base: Optional[str] = Field(None, description="Inherit from a preset, overriding given fields.")


class StringSpec(_Base):
    material: str = "dacron"
    strands: int = Field(14, ge=1)
    strand_EA_N: Optional[float] = None
    strand_density_kg_per_m: Optional[float] = None
    damping_ratio: Optional[float] = None
    serving_mass_g: float = Field(0.0, ge=0, description="Centre serving + nocking point, "
                                  "lumped at the string centre (dynamics only).")
    tip_mass_g: float = Field(0.0, ge=0, description="Per tip: end servings, loops, "
                              "silencers, lumped at each nock (dynamics only).")


class DrawSpec(_Base):
    brace_height_mm: float = Field(gt=0)
    draw_length_mm: float = Field(gt=0, description="Pivot point to string at full draw.")
    steps: int = Field(80, ge=5, le=2000)

    @model_validator(mode="after")
    def _check(self):
        if self.draw_length_mm <= self.brace_height_mm:
            raise ValueError("draw_length_mm must exceed brace_height_mm")
        return self


class ArrowSpec(_Base):
    mass_g: float = Field(25.0, gt=0)
    nock_clamp_N: float = Field(0.0, ge=0)


class SettingsSpec(_Base):
    safety_factor: float = Field(1.0, ge=1.0, description="Divides material working limits.")
    brace_steps: int = Field(20, ge=2)


class AsymmetrySpec(_Base):
    """Full-bow model: upper and lower limbs may differ, the grip need not be
    centred and the nocking point may sit off the pivot line.  When this block
    is present the whole bow is simulated (not a symmetric half)."""
    lower_limb: Dict[str, Any] = Field(
        default_factory=dict,
        description="Fields of the lower limb that differ from `limb` (each given field "
                    "replaces the upper limb's), e.g. {\"width\": ...} or {\"profile\": [...]}.")
    grip_offset_mm: float = Field(0.0, description="Pivot point above the riser centre; + makes the "
                                                   "upper riser half shorter (a low grip, e.g. a "
                                                   "yumi, is negative).")
    nock_height_mm: float = Field(0.0, description="Nocking point above the pivot line at brace "
                                                   "(along the string).")


class DynamicsSpec(_Base):
    enabled: bool = Field(True, description="Run the Newmark-beta shot simulation.")
    limb_damping_ratio: float = Field(0.02, ge=0, le=0.5,
                                      description="zeta_0 of the unbraced limb's first mode "
                                                  "(Rayleigh D = alpha K, alpha = 2 zeta_0/omega_0).")
    time_span_factor: float = Field(1.5, ge=1.0,
                                    description="Simulate up to this multiple of the arrow exit time.")
    steps_per_period: int = Field(200, ge=20,
                                  description="Max time step = T_1 / this (T_1: drawn bow + arrow).")
    tolerance: float = Field(1e-5, gt=0,
                             description="Local Newmark error tolerance, relative to the power stroke "
                                         "(1e-5: launch speed within ~0.05 %, peak forces ~0.5 %; "
                                         "1e-6 for reference runs).")
    max_time_s: float = Field(0.1, gt=0)
    snapshots: int = Field(60, ge=2, description="Shape snapshots stored for playback.")


class BowModel(_Base):
    name: str = "bow"
    comment: str = ""
    riser: RiserSpec = RiserSpec()
    limb: LimbSpec
    string: StringSpec = StringSpec()
    draw: DrawSpec
    arrow: ArrowSpec = ArrowSpec()
    materials: Dict[str, MaterialSpec] = Field(default_factory=dict,
                                               description="Custom/overridden materials by key.")
    settings: SettingsSpec = SettingsSpec()
    dynamics: DynamicsSpec = DynamicsSpec()
    asymmetry: Optional[AsymmetrySpec] = Field(
        None, description="Present -> simulate the full (possibly asymmetric) bow.")

    @classmethod
    def load(cls, path) -> "BowModel":
        with open(path) as f:
            return cls.model_validate_json(f.read())

    def save(self, path):
        with open(path, "w") as f:
            f.write(self.model_dump_json(indent=2, exclude_defaults=False))
