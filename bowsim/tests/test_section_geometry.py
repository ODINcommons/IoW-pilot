import numpy as np
import pytest
from bowsim.materials import MATERIALS
from bowsim.section import laminate_section, shaped_section
from bowsim import geometry as geo


def test_single_layer_neutral_ei():
    m = MATERIALS["hard_maple"]
    s = laminate_section(0.04, [(m, 0.01)])
    assert s.EI_neutral == pytest.approx(m.E * 0.04 * 0.01 ** 3 / 12, rel=1e-12)
    assert s.neutral_axis == pytest.approx(-0.005)


def test_symmetric_laminate_neutral_axis_mid_depth():
    g, c = MATERIALS["e_glass"], MATERIALS["hard_maple"]
    s = laminate_section(0.03, [(g, 0.001), (c, 0.004), (g, 0.001)])
    assert s.neutral_axis == pytest.approx(-0.003, abs=1e-12)
    assert s.Cek / s.Cee == pytest.approx(0.003)


def test_stress_signs_when_drawing():
    m = MATERIALS["osage"]
    s = laminate_section(0.03, [(m, 0.012)])
    kappa = -2.0                               # bending toward the belly (drawing)
    eps_ref = kappa * s.neutral_axis           # reference strain so the neutral axis is unstrained
    sig = s.stresses(eps_ref, kappa)
    back, belly = sig[0], sig[1]
    assert back > 0 and belly < 0
    assert back == pytest.approx(-belly)


@pytest.mark.parametrize("shape,alpha", [("elliptical", 0.25), ("ring", 0.453), ("d_shape", 0.255)])
def test_shape_factor_definition(shape, alpha):
    m = MATERIALS["osage"]
    s = shaped_section(0.03, 0.02, m, shape)
    A = s.Cee / m.E
    c = -s.neutral_axis
    e = max(c, 0.02 - c)
    assert s.EI_neutral / m.E == pytest.approx(alpha * A * e ** 2, rel=1e-12)


def test_taper_positive_and_monotone():
    t = geo.Taper([0, 0.3, 0.7, 1], [0.04, 0.035, 0.012, 0.010])
    r = np.linspace(0, 1, 1001)
    v = t(r)
    assert np.all(v > 0)
    assert np.all(np.diff(v) <= 1e-15)        # no overshoot on monotone data


def test_arc_profile_closes_to_semicircle():
    prof = geo.build_profile([geo.ArcSegment(np.pi * 0.1, False, "arc", np.pi)], 0, 0, np.pi / 2)
    assert prof.x[-1] == pytest.approx(-0.2, abs=1e-6)
    assert prof.y[-1] == pytest.approx(0.0, abs=1e-6)


def test_golden_spiral_turn_and_growth():
    seg = geo.LogSpiralSegment(0.2, False, "spiral", np.radians(90))
    sig = np.linspace(0, 0.2, 20001)
    k = seg.curvature(sig)
    assert np.trapezoid(k, sig) == pytest.approx(np.pi / 2, rel=1e-6)
    # radius of curvature shrinks by phi per quarter turn
    rho = 1 / k
    assert rho[0] / rho[-1] == pytest.approx(geo.PHI, rel=1e-9)


def test_golden_layout():
    g = geo.golden_riser_layout(0.56)
    assert g["shelf_split_L1"] == pytest.approx(0.56 / geo.PHI)
    assert g["grip_depth"] / g["grip_width"] == pytest.approx(geo.PHI)
