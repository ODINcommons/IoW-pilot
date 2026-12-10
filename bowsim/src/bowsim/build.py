"""Turn a validated :class:`BowModel` into the discrete half-bow FE assembly."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np

from . import geometry as geo
from .fem import BeamMesh
from .materials import Material, StringMaterial, get_material, get_string_material, MATERIALS
from .model import BowModel, TaperSpec
from .section import Section, laminate_section, shaped_section
from .string import Candidate, StringModel

MM = 1e-3


def _taper(t) -> geo.Taper:
    if isinstance(t, TaperSpec):
        return geo.Taper(t.pos, np.asarray(t.mm) * MM)
    return geo.Taper.constant(float(t) * MM)


def _segments(specs) -> List[geo.Segment]:
    out = []
    for sp in specs:
        rigid = sp.rigid
        if sp.type == "line":
            out.append(geo.LineSegment(sp.length_mm * MM, rigid))
        elif sp.type == "arc":
            out.append(geo.ArcSegment(sp.length_mm * MM, rigid, "arc", np.radians(sp.turn_deg)))
        elif sp.type == "clothoid":
            out.append(geo.ClothoidSegment(sp.length_mm * MM, rigid, "clothoid", sp.k0_per_m, sp.k1_per_m))
        elif sp.type == "spiral":
            b = sp.growth if sp.growth is not None else geo.GOLDEN_SPIRAL_B
            out.append(geo.LogSpiralSegment(sp.length_mm * MM, rigid, "spiral", np.radians(sp.turn_deg), b))
        elif sp.type == "curvature_spline":
            out.append(geo.CurvatureSplineSegment(sp.length_mm * MM, rigid, "curvature_spline",
                                                  sp.pos, sp.curvature_per_m))
        elif sp.type == "kink":
            out.append(geo.KinkSegment(0.0, rigid, "kink", np.radians(sp.turn_deg)))
        else:  # pragma: no cover
            raise ValueError(sp.type)
    return out


def resolve_materials(model: BowModel) -> Dict[str, Material]:
    custom = {}
    for key, ms in model.materials.items():
        data = ms.model_dump(exclude_unset=True)
        if ms.base:
            b = get_material(ms.base).to_user_units()
            b.pop("category", None); b.pop("notes", None)
            b.update({k: v for k, v in data.items() if k != "base"})
            data = b
        custom[key] = Material.from_user_units(
            data.get("name") or key, data["E_GPa"], data.get("G_GPa", 1.0), data["rho"],
            data["sigma_t_MPa"], data["sigma_c_MPa"], "custom")
    return custom


@dataclass
class BowAssembly:
    model: BowModel
    riser: geo.Riser
    profile: geo.Profile
    s_nodes: np.ndarray
    rel_nodes: np.ndarray
    X0: np.ndarray
    psi0: np.ndarray
    node_sections: List[Section]
    elem_sections: List[Section]
    elem_rigid: np.ndarray
    node_rigid: np.ndarray
    mesh: BeamMesh
    string: StringModel
    string_material: StringMaterial
    string_EA: float
    string_linear_density: float
    layer_materials: List[Material]
    brace_height: float
    draw_length: float
    node_mass: np.ndarray
    node_inertia: np.ndarray
    golden: dict | None = None
    width: np.ndarray = field(default=None)
    thickness: np.ndarray = field(default=None)
    layer_thickness: np.ndarray = field(default=None)

    @property
    def free_limb_dofs(self) -> np.ndarray:
        return np.arange(3, self.mesh.n_dofs)

    @property
    def limb_mass(self) -> float:
        return float(self.node_mass.sum())


def build(model: BowModel) -> BowAssembly:
    custom = resolve_materials(model)
    r = model.riser
    golden = None
    fade = (r.fadeout_mm or 0.0) * MM
    shelf = None
    if r.golden_layout:
        golden = geo.golden_riser_layout(r.length_mm * MM, r.grip_width_mm * MM)
        if r.fadeout_mm is None:
            fade = golden["fadeout_length"]
        shelf = golden["shelf_height_above_grip"]
    riser = geo.Riser(half_length=0.5 * r.length_mm * MM, setback=r.setback_mm * MM,
                      limb_angle=np.radians(r.limb_angle_deg), fadeout=fade,
                      fadeout_factor=r.fadeout_stiffness_factor,
                      grip_width=r.grip_width_mm * MM, grip_depth=r.grip_width_mm * MM * geo.PHI,
                      shelf_height=shelf)

    limb = model.limb
    segs = _segments(limb.profile)
    if limb.siyah is not None:
        segs.append(geo.KinkSegment(0.0, False, "kink", np.radians(limb.siyah.angle_deg)))
        segs.append(geo.LineSegment(limb.siyah.length_mm * MM, True))
    if not any(s.length > 0 for s in segs):
        raise ValueError("limb profile has zero length")
    p0 = riser.pocket
    profile = geo.build_profile(segs, p0[0], p0[1], riser.pocket_heading)
    s_nodes = geo.mesh_stations(profile, limb.elements)
    xn, yn = profile.point(s_nodes)
    X0 = np.stack([xn, yn], 1)
    psi0 = profile.heading(s_nodes)
    rel = s_nodes / profile.length

    width_t = _taper(limb.width)
    mats = [get_material(L.material, custom) for L in limb.layers]
    th_t = [_taper(L.thickness) for L in limb.layers]
    shape = limb.section

    def section_at(rel_pos):
        w = float(width_t(rel_pos))
        hs = [float(t(rel_pos)) for t in th_t]
        if shape.shape == "laminate":
            return laminate_section(w, list(zip(mats, hs)))
        if len(mats) != 1:
            raise ValueError(f"section shape '{shape.shape}' requires exactly one layer")
        return shaped_section(w, hs[0], mats[0], shape.shape, shape.area_factor,
                              shape.alpha, shape.centroid_ratio)

    node_sections = [section_at(r_) for r_ in rel]
    s_mid = 0.5 * (s_nodes[1:] + s_nodes[:-1])
    elem_sections = [section_at(sm / profile.length) for sm in s_mid]
    elem_rigid = profile.is_rigid(s_mid)
    node_rigid = profile.is_rigid(s_nodes)
    # an element is rigid only if its midpoint lies in a rigid range; a node is
    # "rigid" for stress reporting only if both neighbouring elements are rigid
    nr = np.zeros(len(s_nodes), bool)
    nr[1:-1] = elem_rigid[:-1] & elem_rigid[1:]
    nr[-1] = elem_rigid[-1]
    nr[0] = elem_rigid[0]
    node_rigid = nr

    mult = riser.fadeout_multiplier(s_mid)
    Cee = np.array([sc.Cee for sc in elem_sections]) * mult
    Cek = np.array([sc.Cek for sc in elem_sections]) * mult
    Ckk = np.array([sc.Ckk for sc in elem_sections]) * mult
    # rigid elements (siyah ears) are eliminated exactly by the solver (slave
    # nodes follow the ear-base node rigidly), so no stiffness penalty is needed.
    mesh = BeamMesh(X0, psi0, Cee, Cek, Ckk)

    # lumped masses (half of each element to each end node)
    Le = mesh.L0
    me = np.array([sc.rhoA for sc in elem_sections]) * Le
    Je = np.array([sc.rhoI for sc in elem_sections]) * Le
    node_mass = np.zeros(len(s_nodes)); node_inertia = np.zeros(len(s_nodes))
    node_mass[:-1] += me / 2; node_mass[1:] += me / 2
    node_inertia[:-1] += Je / 2; node_inertia[1:] += Je / 2
    node_inertia[:-1] += me / 2 * Le ** 2 / 12; node_inertia[1:] += me / 2 * Le ** 2 / 12
    if limb.siyah is not None:
        node_mass[-1] += limb.siyah.mass_g * 1e-3
        node_inertia[-1] += limb.siyah.inertia_kgm2

    # string
    sm = get_string_material(model.string.material)
    sEA = model.string.strand_EA_N or sm.strand_EA
    sden = model.string.strand_density_kg_per_m or sm.strand_density
    EA = sEA * model.string.strands
    thick = np.array([sc.thickness for sc in node_sections])
    cands = []
    if limb.contact:
        for i in range(1, len(s_nodes) - 1):
            cands.append(Candidate(i, 0.0, thick[i], "belly"))
    if limb.siyah is not None and limb.siyah.bridge_height_mm > 0:
        kink_s = profile.kinks[-1]
        i_b = int(np.argmin(np.abs(s_nodes - kink_s)))
        cands.append(Candidate(i_b, 0.0, thick[i_b] + limb.siyah.bridge_height_mm * MM, "bridge"))
        cands.sort(key=lambda c: (c.node, c.b))
    cands.append(Candidate(len(s_nodes) - 1, 0.0, thick[-1], "nock"))
    string = StringModel(cands, EA, mesh.n_dofs, psi0).attach(X0)

    layer_th = np.array([[float(t(r_)) for t in th_t] for r_ in rel])
    return BowAssembly(
        model=model, riser=riser, profile=profile, s_nodes=s_nodes, rel_nodes=rel, X0=X0,
        psi0=psi0, node_sections=node_sections, elem_sections=elem_sections,
        elem_rigid=elem_rigid, node_rigid=node_rigid, mesh=mesh, string=string,
        string_material=sm, string_EA=EA, string_linear_density=sden * model.string.strands,
        layer_materials=mats, brace_height=model.draw.brace_height_mm * MM,
        draw_length=model.draw.draw_length_mm * MM, node_mass=node_mass,
        node_inertia=node_inertia, golden=golden,
        width=np.array([sc.width for sc in node_sections]), thickness=thick,
        layer_thickness=layer_th)
