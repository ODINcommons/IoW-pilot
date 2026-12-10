"""Parameter sweeps, constraint filtering and ranking.

Python:

    from bowsim import sweep, BowModel
    rows = sweep("examples/glass_recurve.json",
                 {"riser.setback_mm": [0, 5, 10, 15, 20, 25],
                  "limb.layers.0.material": ["e_glass", "carbon_sm"]},
                 normalize_draw_weight_lbf=35, processes=4)
    best = rank(rows, by="-static_quality_q", constraints={"max_stress_utilisation": {"max": 1.0}})

JSON (``bowsim sweep spec.json``):

    {
      "base": "glass_recurve.json",
      "mode": "grid",                              # or "zip"
      "parameters": {
        "riser.setback_mm": {"linspace": [0, 25, 6]},
        "limb.layers.0.material": ["e_glass", "carbon_sm"]
      },
      "normalize_draw_weight_lbf": 35,
      "constraints": {"max_stress_utilisation": {"max": 1.0}},
      "rank_by": ["-static_quality_q"],
      "outputs": ["draw_weight_lbf", "stored_energy_J", "static_quality_q",
                  "arrow_velocity_m_s", "efficiency"]
    }

Set ``"dynamics.enabled": false`` in the base model (or as a parameter) to
skip the shot simulation for fast static-only sweeps.

Add ``"pareto": ["-arrow_velocity_m_s", "max_stress_utilisation"]`` to mark
the non-dominated designs (``pareto_rank`` 1 = Pareto front).

Parameter paths use dots, list indices are numbers (``limb.layers.0.material``).
``rank_by`` keys prefixed with ``-`` are maximised, others minimised.
"""

from __future__ import annotations

import copy
import itertools
import json
import os
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Union

import numpy as np

from .api import as_model, get_path, set_path, simulate
from .metrics import N_PER_LBF, DYNAMIC_KEYS
from .model import BowModel

DEFAULT_OUTPUTS = [
    "draw_weight_lbf", "stored_energy_J", "se_per_pdf_in", "static_quality_q",
    "hump_ratio", "stacking_rate_lbf_per_in", "max_stress_utilisation",
    "string_tension_max_static_N", "limb_mass_g", "max_width_mm", "braced_stable",
    "lateral_stability_ok",
    "arrow_velocity_m_s", "efficiency", "virtual_mass_g", "peak_string_force_N",
    "peak_recoil_N", "max_stress_utilisation_dynamic",
]


def expand_values(spec) -> list:
    if isinstance(spec, dict):
        if "linspace" in spec:
            a, b, n = spec["linspace"]
            return np.linspace(a, b, int(n)).round(10).tolist()
        if "arange" in spec:
            a, b, st = spec["arange"]
            return np.arange(a, b + 1e-12, st).round(10).tolist()
        if "values" in spec:
            return list(spec["values"])
        raise ValueError(f"unknown parameter spec {spec}")
    if isinstance(spec, (list, tuple)):
        return list(spec)
    return [spec]


def design_points(parameters: Dict[str, Any], mode: str = "grid") -> List[Dict[str, Any]]:
    keys = list(parameters)
    vals = [expand_values(parameters[k]) for k in keys]
    if mode == "grid":
        combos = itertools.product(*vals)
    elif mode == "zip":
        n = {len(v) for v in vals}
        if len(n) != 1:
            raise ValueError("zip mode needs equally long value lists")
        combos = zip(*vals)
    else:
        raise ValueError(mode)
    return [dict(zip(keys, c)) for c in combos]


def _scale_width(d: dict, k: float):
    w = d["limb"]["width"]
    if isinstance(w, dict):
        w["mm"] = [v * k for v in w["mm"]]
    else:
        d["limb"]["width"] = w * k


def needs_dynamics(keys: Iterable[str]) -> bool:
    """True if any requested output/objective/constraint comes from the shot."""
    return any(k.lstrip("-") in DYNAMIC_KEYS for k in keys)


class Cancelled(Exception):
    """Raised by a progress callback to stop a sweep or optimisation early."""


def _run_one(args):
    base, changes, normalize, outputs = args[:4]
    want_dyn = args[4] if len(args) > 4 else True
    row = {"params": changes, "status": "ok", "warnings": []}
    try:
        d = copy.deepcopy(base)
        for k, v in changes.items():
            set_path(d, k, v)
        model = BowModel.model_validate(d)
        dyn = model.dynamics.enabled and want_dyn
        # with normalisation, the width-correction passes only need the
        # full-draw force: a coarse static solve; the final design gets the
        # full draw resolution (and the shot)
        coarse = min(20, model.draw.steps)
        res = simulate(model, draw_steps=coarse if normalize else None,
                       dynamics=dyn and not normalize)
        if normalize:
            # draw force scales ~linearly with limb width (stresses do not):
            # two secant-free corrections land within ~0.1 % of the target
            for _ in range(2):
                k = normalize / res.metrics["draw_weight_lbf"]
                if abs(k - 1) < 1e-3:
                    break
                _scale_width(d, k)
                res = simulate(BowModel.model_validate(d), draw_steps=coarse, dynamics=False)
            res = simulate(BowModel.model_validate(d), dynamics=dyn)
            row["width_scale"] = (d["limb"]["width"]["mm"][0] / base["limb"]["width"]["mm"][0]
                                  if isinstance(d["limb"]["width"], dict)
                                  else d["limb"]["width"] / base["limb"]["width"])
        m = res.metrics
        row["metrics"] = {k: m.get(k) for k in outputs}
        row["warnings"] = res.warnings
    except Exception as e:  # keep sweeping; record the failure
        row["status"] = "failed"
        row["error"] = f"{type(e).__name__}: {e}"
        row["metrics"] = {k: None for k in outputs}
    return row


def sweep(base: Union[BowModel, dict, str], parameters: Dict[str, Any] | None = None,
          mode: str = "grid", points: Sequence[Dict[str, Any]] | None = None,
          normalize_draw_weight_lbf: float | None = None,
          outputs: Sequence[str] = DEFAULT_OUTPUTS, processes: int | None = None,
          progress=False) -> List[dict]:
    """Run a design sweep; returns one row dict per design point.

    ``progress``: True prints a line per design; a callable is called with
    ``{"done", "total", "row"}`` after each design and may raise
    :class:`Cancelled` to stop early (the finished rows are returned).

    The shot simulation only runs if one of ``outputs`` is a shot quantity."""
    base_d = as_model(base).model_dump(mode="json")
    pts = list(points) if points is not None else design_points(parameters or {}, mode)
    dyn = needs_dynamics(outputs)
    jobs = [(base_d, p, normalize_draw_weight_lbf, list(outputs), dyn) for p in pts]
    if processes is None:
        processes = min(len(jobs), os.cpu_count() or 1)
    rows = []

    def report(i, r):
        if callable(progress):
            progress({"done": i + 1, "total": len(jobs), "row": r})
        elif progress:
            print(f"[{i+1}/{len(jobs)}] {r['params']} -> {r['status']}", flush=True)

    try:
        if processes <= 1 or len(jobs) == 1:
            for i, j in enumerate(jobs):
                rows.append(_run_one(j))
                report(i, rows[-1])
        else:
            ex = ProcessPoolExecutor(processes)
            try:
                for i, r in enumerate(ex.map(_run_one, jobs)):
                    rows.append(r)
                    report(i, r)
            finally:
                ex.shutdown(cancel_futures=True)
    except Cancelled:
        pass                       # return the rows finished so far
    return rows


def feasible(row: dict, constraints: Dict[str, Dict[str, float]] | None) -> bool:
    if row["status"] != "ok":
        return False
    for key, lim in (constraints or {}).items():
        v = row["metrics"].get(key)
        if v is None:
            return False
        if isinstance(v, bool):
            if "equals" in lim and v != lim["equals"]:
                return False
            continue
        if "min" in lim and v < lim["min"]:
            return False
        if "max" in lim and v > lim["max"]:
            return False
    return True


def rank(rows: List[dict], by: Union[str, Sequence[str]] = "-stored_energy_J",
         constraints: Dict[str, Dict[str, float]] | None = None) -> List[dict]:
    """Feasible rows sorted by one or more keys ('-' prefix = maximise)."""
    keys = [by] if isinstance(by, str) else list(by)
    ok = [r for r in rows if feasible(r, constraints)]

    def sort_key(r):
        out = []
        for k in keys:
            sign = -1.0 if k.startswith("-") else 1.0
            v = r["metrics"].get(k.lstrip("-"))
            out.append(np.inf if v is None else sign * float(v))
        return out

    ok.sort(key=sort_key)
    for i, r in enumerate(ok):
        r["rank"] = i + 1
    return ok


def _objective_vector(row, objectives):
    out = []
    for k in objectives:
        v = row["metrics"].get(k.lstrip("-"))
        sign = -1.0 if k.startswith("-") else 1.0
        out.append(np.inf if v is None or not np.isfinite(float(v)) else sign * float(v))
    return np.array(out)


def non_dominated_sort(F: np.ndarray) -> List[np.ndarray]:
    """Fronts of a minimisation problem (rows of F = objective vectors)."""
    n = len(F)
    if n == 0:
        return []
    le = (F[:, None, :] <= F[None, :, :]).all(-1)
    lt = (F[:, None, :] < F[None, :, :]).any(-1)
    dom = le & lt                     # dom[i, j]: i dominates j
    count = dom.sum(0)
    fronts = []
    cur = np.where(count == 0)[0]
    while len(cur):
        fronts.append(cur)
        count = count - dom[cur].sum(0)
        count[np.concatenate(fronts)] = -1
        cur = np.where(count == 0)[0]
    return fronts


def pareto(rows: List[dict], objectives: Sequence[str],
           constraints: Dict[str, Dict[str, float]] | None = None) -> List[dict]:
    """Non-dominated sorting of the feasible rows ('-' prefix = maximise).

    Sets ``row["pareto_rank"]`` (1 = Pareto front) and returns the front,
    sorted by the first objective."""
    ok = [r for r in rows if feasible(r, constraints)]
    if not ok:
        return []
    F = np.array([_objective_vector(r, objectives) for r in ok])
    for level, idx in enumerate(non_dominated_sort(F), start=1):
        for i in idx:
            ok[i]["pareto_rank"] = level
    front = [r for r in ok if r.get("pareto_rank") == 1]
    front.sort(key=lambda r: _objective_vector(r, objectives[:1])[0])
    return front


def rows_to_csv(rows: List[dict], path):
    import csv
    pkeys = sorted({k for r in rows for k in r["params"]})
    mkeys = list(dict.fromkeys(k for r in rows for k in r["metrics"]))
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rank", "pareto_rank"] + pkeys + ["width_scale"] + mkeys + ["status", "warnings"])
        for r in rows:
            w.writerow([r.get("rank", ""), r.get("pareto_rank", "")] +
                       [r["params"].get(k, "") for k in pkeys] +
                       [r.get("width_scale", "")] + [r["metrics"].get(k, "") for k in mkeys] +
                       [r["status"], " | ".join(r.get("warnings", [])) or r.get("error", "")])


def run_spec(spec: Union[dict, str], processes: int | None = None, progress=False):
    if isinstance(spec, (str, Path)):
        spec_path = Path(spec)
        spec = json.loads(spec_path.read_text())
        base = spec["base"]
        if isinstance(base, str) and not Path(base).is_absolute():
            base = str(spec_path.parent / base)
    else:
        base = spec["base"]
    rank_by = spec.get("rank_by", "-stored_energy_J")
    rank_by = [rank_by] if isinstance(rank_by, str) else list(rank_by)
    outputs = list(spec.get("outputs", DEFAULT_OUTPUTS))
    pareto_objs = list(spec.get("pareto", []))
    for k in [r.lstrip("-") for r in rank_by + pareto_objs] + list(spec.get("constraints", {})):
        if k not in outputs:
            outputs.append(k)
    rows = sweep(base, spec.get("parameters"), spec.get("mode", "grid"),
                 points=spec.get("points"),
                 normalize_draw_weight_lbf=spec.get("normalize_draw_weight_lbf"),
                 outputs=outputs, processes=processes, progress=progress)
    ranked = rank(rows, rank_by, spec.get("constraints"))
    if pareto_objs:
        pareto(rows, pareto_objs, spec.get("constraints"))   # sets row["pareto_rank"]
    return rows, ranked
