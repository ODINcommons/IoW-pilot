"""Design optimisation: single-objective (differential evolution, Nelder-Mead)
and multi-objective Pareto search, with constraints and draw-weight
normalisation.

Python:

    from bowsim import optimize
    res = optimize("examples/glass_recurve.json",
                   variables={"riser.setback_mm": {"min": 0, "max": 25},
                              "limb.profile.1.turn_deg": {"min": 40, "max": 100},
                              "limb.layers.0.material": {"values": ["e_glass", "carbon_sm"]}},
                   objectives=["-arrow_velocity_m_s"],
                   constraints={"max_stress_utilisation": {"max": 1.0}},
                   normalize_draw_weight_lbf=35, budget=150, processes=4)
    res.best["metrics"], res.best_model          # best feasible design
    res.front                                    # Pareto front (multi-objective)

JSON (``bowsim optimize spec.json``) uses the same keys plus ``"base"``.

Variables
    ``{"min": a, "max": b}``             continuous
    ``{"min": a, "max": b, "integer": true}``
    ``{"values": [...]}``                categorical (materials, string types, ...)

Methods
    ``de``      scipy differential evolution (default for one objective);
                the population is evaluated in parallel.
    ``nelder-mead``  local simplex search from the base design (continuous
                variables only; serial).
    ``pareto``  multi-objective differential evolution (DEMO: Robic &
                Filipic 2005) with non-dominated sorting and crowding
                distance (default for several objectives).
    ``sample``  Latin-hypercube sampling of the design space.

Constraints are handled by Deb's rules: a feasible design beats an
infeasible one, infeasible designs are compared by their total normalised
violation, failed simulations are worst of all.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Sequence, Union

import numpy as np

from .api import as_model, get_path, set_path
from .model import BowModel
from .sweep import (Cancelled, _run_one, needs_dynamics, feasible, non_dominated_sort, _objective_vector,
                    pareto, DEFAULT_OUTPUTS)

FAIL = 1e12


# ---------------------------------------------------------------- variables
@dataclass
class Variable:
    path: str
    lo: float = 0.0
    hi: float = 1.0
    kind: str = "float"            # float | int | choice
    values: list | None = None

    @classmethod
    def parse(cls, path, spec) -> "Variable":
        if isinstance(spec, (list, tuple)):
            spec = {"values": list(spec)}
        if "values" in spec:
            v = list(spec["values"])
            return cls(path, 0, len(v) - 1, "choice", v)
        lo, hi = float(spec["min"]), float(spec["max"])
        if hi <= lo:
            raise ValueError(f"variable {path}: max must exceed min")
        return cls(path, lo, hi, "int" if spec.get("integer") else "float")

    def decode(self, z: float):
        """Unit-interval coordinate -> parameter value."""
        z = float(np.clip(z, 0.0, 1.0))
        if self.kind == "choice":
            return self.values[int(min(len(self.values) - 1, np.floor(z * len(self.values))))]
        x = self.lo + z * (self.hi - self.lo)
        return int(round(x)) if self.kind == "int" else float(x)

    def encode(self, value) -> float:
        if self.kind == "choice":
            return (self.values.index(value) + 0.5) / len(self.values)
        return (float(value) - self.lo) / (self.hi - self.lo)


def parse_variables(variables: Dict[str, Any]) -> List[Variable]:
    return [Variable.parse(k, v) for k, v in variables.items()]


def violation(row: dict, constraints) -> float:
    """Total normalised constraint violation (0 = feasible); failed rows -> inf."""
    if row["status"] != "ok":
        return np.inf
    tot = 0.0
    for key, lim in (constraints or {}).items():
        v = row["metrics"].get(key)
        if v is None:
            tot += 1.0
            continue
        if isinstance(v, bool):
            tot += float("equals" in lim and v != lim["equals"])
            continue
        if "max" in lim and v > lim["max"]:
            tot += (v - lim["max"]) / max(abs(lim["max"]), 1e-9)
        if "min" in lim and v < lim["min"]:
            tot += (lim["min"] - v) / max(abs(lim["min"]), 1e-9)
    return tot


# ---------------------------------------------------------------- result
@dataclass
class OptimizeResult:
    method: str
    objectives: List[str]
    variables: List[Variable]
    history: List[dict]                       # every evaluated design (with "eval", "generation")
    best: dict | None                         # best feasible row (first objective)
    best_model: BowModel | None
    front: List[dict] = field(default_factory=list)   # Pareto front (feasible)
    message: str = ""

    @property
    def n_evals(self):
        return len(self.history)

    def summary(self) -> dict:
        return {"method": self.method, "objectives": self.objectives, "n_evals": self.n_evals,
                "best": self.best and {"params": self.best["params"],
                                       "metrics": self.best["metrics"],
                                       "width_scale": self.best.get("width_scale")},
                "front": [{"params": r["params"], "metrics": r["metrics"]} for r in self.front],
                "message": self.message}


# ---------------------------------------------------------------- evaluator
class _Evaluator:
    def __init__(self, base_d, variables, objectives, constraints, normalize, outputs,
                 processes, progress):
        self.base_d = base_d
        self.vars = variables
        self.objectives = objectives
        self.constraints = constraints or {}
        self.normalize = normalize
        self.outputs = outputs
        self.dyn = needs_dynamics(outputs)
        self.processes = processes
        self.progress = progress
        self.cache: Dict[tuple, dict] = {}
        self.history: List[dict] = []
        self.generation = 0
        self.pool = ProcessPoolExecutor(processes) if processes > 1 else None

    def close(self):
        if self.pool:
            self.pool.shutdown(cancel_futures=True)

    def params(self, z):
        return {v.path: v.decode(zi) for v, zi in zip(self.vars, z)}

    def _key(self, p):
        return tuple((k, round(v, 9) if isinstance(v, float) else v) for k, v in p.items())

    def evaluate(self, Z: np.ndarray) -> List[dict]:
        ps = [self.params(z) for z in Z]
        todo, seen = [], set()
        for p in ps:
            k = self._key(p)
            if k not in self.cache and k not in seen:
                todo.append(p)
                seen.add(k)
        jobs = [(self.base_d, p, self.normalize, self.outputs, self.dyn) for p in todo]
        it = self.pool.map(_run_one, jobs) if self.pool and len(jobs) > 1 else \
            (_run_one(j) for j in jobs)
        rows = []
        for p, r in zip(todo, it):
            r["eval"] = len(self.history) + 1
            r["generation"] = self.generation
            r["violation"] = violation(r, self.constraints)
            self.cache[self._key(p)] = r
            self.history.append(r)
            rows.append(r)
            if callable(self.progress):       # may raise Cancelled
                self.progress({"evals": len(self.history), "generation": self.generation,
                               "feasible": sum(h["violation"] == 0 for h in self.history),
                               "row": r, "best": self.best()})
        if rows:
            self.generation += 1
        if self.progress is True and rows:
            best = self.best()
            b = "-" if best is None else ", ".join(
                f"{k.lstrip('-')}={best['metrics'].get(k.lstrip('-')):.4g}" for k in self.objectives)
            nfeas = sum(r["violation"] == 0 for r in self.history)
            print(f"[gen {self.generation:3d}] evals {len(self.history):4d}, feasible {nfeas:4d}; "
                  f"best: {b}", flush=True)
        return [self.cache[self._key(p)] for p in ps]

    def fitness(self, row, penalty=True) -> float:
        """Scalar fitness for single-objective search (first objective); with
        ``penalty`` infeasible designs are pushed above every feasible one."""
        if row["status"] != "ok":
            return FAIL
        f = _objective_vector(row, self.objectives[:1])[0]
        if penalty and row["violation"] > 0:
            return FAIL / 10 * (1 + row["violation"])
        return f if np.isfinite(f) else FAIL

    def best(self):
        ok = [r for r in self.history if r["violation"] == 0]
        if not ok:
            return None
        return min(ok, key=lambda r: _objective_vector(r, self.objectives[:1])[0])


# ---------------------------------------------------------------- multi-objective DE
def _crowding(F):
    n, m = F.shape
    d = np.zeros(n)
    if n <= 2:
        return np.full(n, np.inf)
    for j in range(m):
        o = np.argsort(F[:, j])
        span = F[o[-1], j] - F[o[0], j]
        d[o[0]] = d[o[-1]] = np.inf
        if span > 0:
            d[o[1:-1]] += (F[o[2:], j] - F[o[:-2], j]) / span
    return d


def _constrained_dominates(a, b, Fa, Fb):
    va, vb = a["violation"], b["violation"]
    if va == 0 and vb > 0:
        return True
    if va > 0 or vb > 0:
        return va < vb
    return bool(np.all(Fa <= Fb) and np.any(Fa < Fb))


def _select(rows, Z, objectives, n):
    """Keep n designs: feasible by non-dominated fronts + crowding, then the
    least-violating infeasible ones."""
    feas = [i for i, r in enumerate(rows) if r["violation"] == 0]
    infeas = sorted([i for i, r in enumerate(rows) if r["violation"] > 0],
                    key=lambda i: rows[i]["violation"])
    keep = []
    if feas:
        F = np.array([_objective_vector(rows[i], objectives) for i in feas])
        F = np.where(np.isfinite(F), F, 1e30)
        for front in non_dominated_sort(F):
            idx = [feas[i] for i in front]
            if len(keep) + len(idx) <= n:
                keep += idx
            else:
                cd = _crowding(F[front])
                order = np.argsort(-cd)
                keep += [idx[i] for i in order[: n - len(keep)]]
                break
    keep += infeas[: n - len(keep)]
    return [rows[i] for i in keep], Z[keep]


def _demo(ev: _Evaluator, nvar, budget, pop, rng, F_w=0.5, CR=0.7):
    Z = _initial(nvar, pop, rng, ev)
    rows = ev.evaluate(Z)
    while len(ev.history) < budget:
        trials = np.empty_like(Z)
        n = len(Z)
        for i in range(n):
            a, b, c = rng.choice([j for j in range(n) if j != i], 3, replace=False)
            mutant = Z[a] + F_w * (Z[b] - Z[c])
            cross = rng.random(nvar) < CR
            cross[rng.integers(nvar)] = True
            t = np.where(cross, mutant, Z[i])
            # reflect into the unit box
            t = np.where(t < 0, -t, t)
            t = np.where(t > 1, 2 - t, t)
            trials[i] = np.clip(t, 0, 1)
        trows = ev.evaluate(trials)
        allrows, allZ = list(rows), [z for z in Z]
        for i, (tr, tz) in enumerate(zip(trows, trials)):
            Fp = _objective_vector(rows[i], ev.objectives)
            Ft = _objective_vector(tr, ev.objectives)
            if _constrained_dominates(tr, rows[i], Ft, Fp):
                allrows[i], allZ[i] = tr, tz          # trial replaces its parent
            elif not _constrained_dominates(rows[i], tr, Fp, Ft):
                allrows.append(tr); allZ.append(tz)   # neither dominates: keep both
        rows, Z = _select(allrows, np.array(allZ), ev.objectives, pop)
    return "budget reached"


def _initial(nvar, n, rng, ev, include_base=True):
    from scipy.stats import qmc
    Z = qmc.LatinHypercube(d=nvar, seed=rng).random(n)
    if include_base:
        try:
            Z[0] = [v.encode(get_path(ev.base_d, v.path)) for v in ev.vars]
        except (KeyError, IndexError, TypeError, ValueError):
            pass
    return np.clip(Z, 0, 1)


# ---------------------------------------------------------------- driver
def optimize(base: Union[BowModel, dict, str], variables: Dict[str, Any],
             objectives: Union[str, Sequence[str]] = "-arrow_velocity_m_s",
             constraints: Dict[str, Dict[str, float]] | None = None,
             normalize_draw_weight_lbf: float | None = None,
             method: str | None = None, budget: int = 150, population: int | None = None,
             processes: int | None = None, seed: int | None = 0,
             outputs: Sequence[str] | None = None, progress=False) -> OptimizeResult:
    """Optimise a bow design.  See the module docstring for the variable,
    objective and constraint formats.

    ``progress``: True prints a line per generation; a callable is called after
    every design with ``{"evals", "generation", "feasible", "row", "best"}`` and
    may raise :class:`bowsim.sweep.Cancelled` to stop (the result then holds the
    designs evaluated so far, with ``message == "cancelled"``)."""
    objectives = [objectives] if isinstance(objectives, str) else list(objectives)
    if not objectives:
        raise ValueError("at least one objective is needed")
    base_d = as_model(base).model_dump(mode="json")
    vars_ = parse_variables(variables)
    for v in vars_:                     # validate paths early
        get_path(base_d, v.path)
    nvar = len(vars_)
    constraints = dict(constraints or {})
    method = method or ("de" if len(objectives) == 1 else "pareto")
    if outputs is not None:
        out = list(outputs)
    elif needs_dynamics(objectives + list(constraints)):
        out = list(DEFAULT_OUTPUTS)
    else:                               # static-only problem: skip the shot (much faster)
        out = [k for k in DEFAULT_OUTPUTS if not needs_dynamics([k])]
    for k in [o.lstrip("-") for o in objectives] + list(constraints):
        if k not in out:
            out.append(k)
    if processes is None:
        processes = os.cpu_count() or 1
    pop = population or max(8, min(40, 5 * nvar))
    if method in ("de", "pareto"):
        pop = max(pop, 5)
    rng = np.random.default_rng(seed)
    ev = _Evaluator(base_d, vars_, objectives, constraints, normalize_draw_weight_lbf, out,
                    processes, progress)
    message = ""
    try:
        if method == "de":
            from scipy.optimize import differential_evolution, NonlinearConstraint

            def f(Zt):                                   # vectorised: Zt is (nvar, S)
                single = Zt.ndim == 1
                rows = ev.evaluate(Zt[None] if single else Zt.T)
                out = np.array([ev.fitness(r, penalty=False) for r in rows])
                return out[0] if single else out

            def g(Zt):                                   # constraint violation <= 0 (cached)
                single = Zt.ndim == 1
                rows = ev.evaluate(Zt[None] if single else Zt.T)
                out = np.array([[min(r["violation"], 1e6) for r in rows]])
                return out[:, 0] if single else out

            def stop(intermediate_result):
                if len(ev.history) >= budget:
                    raise StopIteration

            pop_mult = max(1, int(round(pop / nvar)))
            init = _initial(nvar, pop_mult * nvar, rng, ev)
            r = differential_evolution(
                f, [(0.0, 1.0)] * nvar, init=init, maxiter=10 ** 6, polish=False,
                vectorized=True, updating="deferred", rng=rng, callback=stop, tol=1e-8,
                mutation=(0.5, 1.0), recombination=0.7,
                constraints=[NonlinearConstraint(g, -np.inf, 0.0)] if constraints else ())
            message = "budget reached" if "callback" in str(r.message) else r.message
        elif method == "nelder-mead":
            from scipy.optimize import minimize
            if any(v.kind == "choice" for v in vars_):
                raise ValueError("nelder-mead needs numeric variables (use 'de' for choices)")
            z0 = np.clip([v.encode(get_path(base_d, v.path)) for v in vars_], 0.02, 0.98)
            r = minimize(lambda z: ev.fitness(ev.evaluate(np.clip(z, 0, 1)[None])[0]), z0,
                         method="Nelder-Mead",
                         options={"maxfev": budget, "xatol": 1e-4, "fatol": 1e-6,
                                  "initial_simplex": np.vstack(
                                      [z0] + [np.clip(z0 + 0.15 * np.eye(nvar)[i] *
                                                      (1 if z0[i] < 0.5 else -1), 0, 1)
                                              for i in range(nvar)])})
            message = r.message
        elif method == "pareto":
            message = _demo(ev, nvar, budget, pop, rng)
        elif method == "sample":
            ev.evaluate(_initial(nvar, budget, rng, ev))
            message = f"{budget} Latin-hypercube samples"
        else:
            raise ValueError(f"unknown method {method!r}")
    except Cancelled:
        message = "cancelled"
    finally:
        ev.close()

    hist = ev.history
    best = ev.best()
    best_model = row_model(base_d, best) if best is not None else None
    front = pareto(hist, objectives, constraints) if len(objectives) > 1 else \
        ([best] if best else [])
    return OptimizeResult(method, objectives, vars_, hist, best, best_model, front, str(message))


def row_model(base: Union[BowModel, dict, str], row: dict) -> BowModel:
    """The model of one evaluated design (a sweep or optimiser row): the base
    with the row's parameters applied and, if it was normalised to a draw
    weight, its limb width rescaled to match."""
    base_d = as_model(base).model_dump(mode="json")
    d = json.loads(json.dumps(base_d))
    for k, v in row["params"].items():
        set_path(d, k, v)
    if row.get("width_scale"):
        from .sweep import _scale_width
        # width_scale is relative to the base; the varied design may differ already
        _scale_width(d, row["width_scale"] / _width_ratio(base_d, d))
    return BowModel.model_validate(d)


def _width_ratio(base_d, d):
    wb, wd = base_d["limb"]["width"], d["limb"]["width"]
    if isinstance(wb, dict):
        return wd["mm"][0] / wb["mm"][0]
    return wd / wb


def run_optimize_spec(spec: Union[dict, str], processes: int | None = None, progress=False,
                      **overrides) -> OptimizeResult:
    if isinstance(spec, (str, Path)):
        spec_path = Path(spec)
        spec = json.loads(spec_path.read_text())
        base = spec["base"]
        if isinstance(base, str) and not Path(base).is_absolute():
            base = str(spec_path.parent / base)
    else:
        base = spec["base"]
    objs = spec.get("objectives", spec.get("objective", "-arrow_velocity_m_s"))
    kw = dict(variables=spec["variables"], objectives=objs,
              constraints=spec.get("constraints"),
              normalize_draw_weight_lbf=spec.get("normalize_draw_weight_lbf"),
              method=spec.get("method"), budget=spec.get("budget", 150),
              population=spec.get("population"), seed=spec.get("seed", 0),
              outputs=spec.get("outputs"))
    kw.update({k: v for k, v in overrides.items() if v is not None})
    return optimize(base, processes=processes, progress=progress, **kw)
