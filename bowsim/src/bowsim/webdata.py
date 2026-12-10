"""JSON payloads for the web workspace (``bowsim serve``).

Turns a :class:`~bowsim.metrics.StaticResults` into plain, JSON-ready data:
metrics, curves, the bow's shape in its states (back and belly lines of every
limb, coloured by stress utilisation in the browser), layer stresses along
the limb, and the shot's time series and playback frames.  Lengths in the
geometry are metres in the bow frame (x toward the archer, y up, grip pivot
at the origin); everything else carries its unit in the key.
"""

from __future__ import annotations

import math
from typing import Any, List

import numpy as np

from .metrics import StaticResults, node_stresses, stress_ratios
from .plotting import _limbs, _limb_lines, _string_full

DEC = 5          # metres: 0.01 mm


def clean(o: Any) -> Any:
    """Recursively convert numpy types to Python and non-finite floats to None."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, (np.bool_, bool)):
        return bool(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        f = float(o)
        return f if math.isfinite(f) else None
    return o


def _xy(a: np.ndarray, dec: int = DEC) -> dict:
    a = np.round(np.asarray(a, float), dec)
    return {"x": a[:, 0].tolist(), "y": a[:, 1].tolist()}


class _U:
    def __init__(self, u):
        self.u = u


def _ratio(asm, u) -> np.ndarray:
    return stress_ratios(asm, node_stresses(asm, _U(u))).max(axis=1)


def _limb_shapes(res: StaticResults, state, stress: bool = True, getters=None) -> List[dict]:
    out = []
    for a_, getu, sg in getters or _limbs(res):
        u = getu(state)
        back, belly = _limb_lines(a_, u, sg)
        d = {"back": _xy(back), "belly": _xy(belly)}
        if stress:
            d["ratio"] = np.round(_ratio(a_, u), 4).tolist()
        out.append(d)
    return out


def _riser(res: StaticResults) -> dict:
    rx, ry = res.assembly.riser.outline()
    if res.full_bow:
        lx, ly = res.lower_assembly.riser.outline()
        pts = np.stack([np.concatenate([rx, lx[::-1]]), np.concatenate([ry, -ly[::-1]])], 1)
    else:
        pts = np.stack([np.concatenate([rx, rx[::-1]]), np.concatenate([ry, -ry[::-1]])], 1)
    return _xy(pts)


def _limb_meta(res: StaticResults) -> List[dict]:
    names = ["upper", "lower"]
    out = []
    for i, (a_, _, _) in enumerate(_limbs(res)):
        out.append({"name": names[i], "s_mm": np.round(a_.s_nodes * 1e3, 2).tolist(),
                    "rigid": a_.node_rigid.astype(bool).tolist(),
                    "width_mm": np.round(a_.width * 1e3, 3).tolist(),
                    "thickness_mm": np.round(a_.thickness * 1e3, 3).tolist()})
    return out


def geometry_payload(res: StaticResults, intermediate: int = 5) -> dict:
    n = len(res.states)
    idx = np.linspace(0, n - 1, intermediate + 2).astype(int)[1:-1]
    full = res.states[-1]
    g = {
        "riser": _riser(res),
        "limbs": _limb_meta(res),
        "unbraced": {"limbs": _limb_shapes(res, res.unbraced, stress=False)},
        "braced": {"limbs": _limb_shapes(res, res.braced, stress=False),
                   "string": _xy(_string_full(res.braced))},
        "intermediate": [{"limbs": _limb_shapes(res, res.states[k], stress=False),
                          "string": _xy(_string_full(res.states[k]))} for k in idx],
        "full": {"limbs": _limb_shapes(res, full), "string": _xy(_string_full(full))},
        "draw_length_m": res.assembly.draw_length,
        "brace_height_m": res.assembly.brace_height,
    }
    if res.full_bow:
        g["arrow_line"] = {"braced": [res.braced.x_nock, res.braced.y_nock],
                           "full": [full.x_nock, full.y_nock]}
    return g


def layer_stress_payload(res: StaticResults) -> dict:
    """Fibre stresses along each limb at full draw, with working limits."""
    sf = res.assembly.model.settings.safety_factor
    out = {"limbs": [], "layers": []}
    for li, mat in enumerate(res.assembly.layer_materials):
        out["layers"].append({"layer": li, "material": mat.name,
                              "limit_tension_MPa": mat.sigma_t / 1e6 / sf,
                              "limit_compression_MPa": mat.sigma_c / 1e6 / sf})
    pairs = [("upper", res.assembly, res.stress_full)]
    if res.full_bow:
        pairs.append(("lower", res.lower_assembly, res.stress_full_lower))
    for name, a_, sig in pairs:
        fib = a_.node_sections[0].fibres
        out["limbs"].append({
            "name": name, "s_mm": np.round(a_.s_nodes * 1e3, 2).tolist(),
            "rigid_ranges_mm": [[a * 1e3, b * 1e3] for a, b in a_.profile.rigid_ranges],
            "fibres": [{"layer": f.layer, "face": f.where, "material": f.material.name,
                        "stress_MPa": np.round(sig[:, j] / 1e6, 3).tolist()}
                       for j, f in enumerate(fib)],
        })
    return out


def shot_payload(res: StaticResults, max_points: int = 600) -> dict | None:
    sh = res.shot
    if sh is None or not np.isfinite(sh.launch_velocity):
        return None
    every = max(1, len(sh.t) // max_points)
    ts = sh.to_dict(every=every)
    ts["t_ms"] = [t * 1e3 for t in ts.pop("t")]
    out = {"series": ts, "t_exit_ms": sh.t_exit * 1e3,
           "launch_velocity": sh.launch_velocity, "frames": []}
    if not sh.snapshots:
        return out
    full = "u_lower" in sh.snapshots[0]
    if full:
        getters = [(res.assembly, lambda s: s["u"], 1.0),
                   (res.lower_assembly, lambda s: s["u_lower"], -1.0)]
    else:
        getters = [(res.assembly, lambda s: s["u"], 1.0), (res.assembly, lambda s: s["u"], -1.0)]
    ea = np.asarray(getattr(sh, "arrow_direction", np.array([1.0, 0.0])), float)
    nock0 = sh.xc[0] * ea / ea[0] if full else np.array([sh.xc[0], 0.0])
    L_arrow = res.assembly.draw_length + 0.05
    for snap in sh.snapshots:
        p = snap["string"]
        s = p if full else np.vstack([p[::-1] * [1.0, -1.0], p[1:]])
        travel = float(np.interp(snap["t"], sh.t, sh.arrow_pos))
        nock = nock0 - travel * ea
        tail = nock - L_arrow * ea
        out["frames"].append({
            "t_ms": snap["t"] * 1e3, "attached": bool(snap["attached"]),
            "limbs": _limb_shapes(res, snap, getters=getters),
            "string": _xy(s),
            "arrow": np.round([nock, tail], DEC).tolist(),
            "arrow_velocity": float(np.interp(snap["t"], sh.t, sh.arrow_vel)),
        })
    return out


def results_payload(res: StaticResults, model_dict: dict | None = None) -> dict:
    """Everything the workspace shows for one simulated design."""
    d = {
        "name": res.assembly.model.name,
        "full_bow": res.full_bow,
        "metrics": res.metrics,
        "warnings": res.warnings,
        "curves": res.curves_dict(),
        "geometry": geometry_payload(res),
        "layer_stress": layer_stress_payload(res),
        "shot": shot_payload(res),
        "model": model_dict if model_dict is not None else
        res.assembly.model.model_dump(mode="json"),
    }
    return clean(d)
