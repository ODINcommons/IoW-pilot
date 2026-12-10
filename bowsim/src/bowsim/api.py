"""High-level Python API.

    >>> import bowsim
    >>> model = bowsim.BowModel.load("examples/yew_longbow.json")
    >>> res = bowsim.simulate(model)
    >>> res.metrics["draw_weight_lbf"]
"""

from __future__ import annotations

import copy
import os

import numpy as np
from typing import Any, Dict, Union

from .build import build
from .metrics import StaticResults, compute_metrics
from .model import BowModel
from .statics import StaticSolver, SolverError
from .dynamics import simulate_shot


def as_model(obj: Union[BowModel, dict, str]) -> BowModel:
    if isinstance(obj, BowModel):
        return obj
    if isinstance(obj, dict):
        return BowModel.model_validate(obj)
    if isinstance(obj, (str, os.PathLike)):
        return BowModel.load(obj)
    raise TypeError(type(obj))


def simulate(model: Union[BowModel, dict, str], draw_steps: int | None = None,
             dynamics: bool | None = None) -> StaticResults:
    """Build, brace, draw and (unless disabled) shoot a bow.

    Returns :class:`StaticResults` with metrics; ``res.shot`` holds the
    :class:`~bowsim.dynamics.ShotResult` time series when the shot was run.
    ``dynamics`` overrides ``model.dynamics.enabled``."""
    model = as_model(model)
    if model.asymmetry is not None:
        from .fullbow import build_halves, FullBowSolver, FullBowDynamics
        asm, asm_l = build_halves(model)
        solver = FullBowSolver(asm, asm_l, model.asymmetry.nock_height_mm * 1e-3)
        shoot = lambda b, d: FullBowDynamics(solver, b, d).run()
    else:
        asm, asm_l = build(model), None
        solver = StaticSolver(asm)
        shoot = lambda b, d: simulate_shot(asm, solver, b, d)
    unbraced = solver.unbraced()
    braced = solver.brace()
    states = solver.draw(braced, draw_steps)
    res = StaticResults(asm, unbraced, braced, states, warnings=list(solver.warnings),
                        lower_assembly=asm_l)
    run_dyn = model.dynamics.enabled if dynamics is None else dynamics
    if run_dyn:
        try:
            res.shot = shoot(braced, states[-1])
            res.warnings.extend(res.shot.warnings)
        except (SolverError, np.linalg.LinAlgError) as exc:
            res.warnings.append(f"Shot simulation failed: {exc}")
    compute_metrics(res)
    return res


# ---------------------------------------------------------------- path helpers for sweeps
def _split(path: str):
    out = []
    for part in path.split("."):
        out.append(int(part) if part.lstrip("-").isdigit() else part)
    return out


def get_path(d: Dict[str, Any], path: str):
    cur = d
    for k in _split(path):
        cur = cur[k]
    return cur


def set_path(d: Dict[str, Any], path: str, value):
    """Set a value in a nested dict/list using dotted notation, e.g.
    ``limb.layers.0.material`` or ``riser.setback_mm``."""
    keys = _split(path)
    cur = d
    for k in keys[:-1]:
        cur = cur[k]
    cur[keys[-1]] = value
    return d


def variant(model: Union[BowModel, dict], **changes) -> BowModel:
    """Return a copy of ``model`` with dotted-path changes applied:

    >>> variant(m, **{"riser.setback_mm": 15, "limb.layers.0.material": "carbon_sm"})
    """
    base = model.model_dump(mode="json") if isinstance(model, BowModel) else copy.deepcopy(model)
    for k, v in changes.items():
        set_path(base, k, v)
    return BowModel.model_validate(base)
