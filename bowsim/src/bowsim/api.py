"""High-level Python API.

    >>> import bowsim
    >>> model = bowsim.BowModel.load("examples/yew_longbow.json")
    >>> res = bowsim.simulate(model)
    >>> res.metrics["draw_weight_lbf"]
"""

from __future__ import annotations

import copy
import os
from typing import Any, Dict, Union

from .build import build
from .metrics import StaticResults, compute_metrics
from .model import BowModel
from .statics import StaticSolver


def as_model(obj: Union[BowModel, dict, str]) -> BowModel:
    if isinstance(obj, BowModel):
        return obj
    if isinstance(obj, dict):
        return BowModel.model_validate(obj)
    if isinstance(obj, (str, os.PathLike)):
        return BowModel.load(obj)
    raise TypeError(type(obj))


def simulate(model: Union[BowModel, dict, str], draw_steps: int | None = None) -> StaticResults:
    """Build, brace and draw a bow; returns :class:`StaticResults` with metrics."""
    model = as_model(model)
    asm = build(model)
    solver = StaticSolver(asm)
    unbraced = solver.unbraced()
    braced = solver.brace()
    states = solver.draw(braced, draw_steps)
    res = StaticResults(asm, unbraced, braced, states, warnings=list(solver.warnings))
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
