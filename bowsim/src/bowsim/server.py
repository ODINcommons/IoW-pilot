"""HTTP service and web workspace: ``bowsim serve``.

JSON API (every body and reply is JSON; models use the same schema as the
model files):

=======================================  =====================================================
``GET  /api/info``                       version, examples, materials, metric keys
``GET  /api/examples/{name}``            an example model
``GET  /api/schema``                     JSON Schema of the model
``POST /api/validate``                   ``{"model"}`` -> the model with defaults filled in
``POST /api/simulate``                   ``{"model", "dynamics"?, "frames"?}`` -> results
``POST /api/jobs``                       ``{"kind": "optimize" | "sweep", "spec"}`` -> job
``GET  /api/jobs``                       all jobs (status only)
``GET  /api/jobs/{id}?since=n``          status, progress, rows evaluated after ``n``, result
``POST /api/jobs/{id}/cancel``           stop early (the designs finished so far are kept)
``GET  /api/jobs/{id}/model/{eval}``     model of one evaluated design, ready to load
``POST /api/plan``                       ``{"model", "profile", "format": "json" | "zip"}`` -> build plan
``GET  /api/wiki``                       the wiki's pages, in reading order
``GET  /api/wiki/{page}``                one wiki page as HTML (figures under ``/wiki/img/``)
=======================================  =====================================================

``/api/info`` also carries ``explain``: a label, unit and one-line explanation for
every metric (from :mod:`bowsim.explain`), for tooltips.

Simulations run in a worker thread and are cached by model, so pinning or
re-opening a design does not re-run it.  Optimisation and sweep jobs run in
the background (in parallel processes) and report progress per design.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import threading
import time
import traceback
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from fastapi import FastAPI, HTTPException
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel as _PydModel, ValidationError

from . import __version__
from . import explain, wikigen
from .api import as_model, simulate
from .materials import MATERIALS, STRING_MATERIALS
from .metrics import DYNAMIC_KEYS
from .model import BowModel
from .statics import SolverError
from .sweep import Cancelled, DEFAULT_OUTPUTS, rank, pareto, sweep
from .webdata import clean, results_payload

WEB = Path(__file__).resolve().parent / "web"
DEFAULT_EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


# ---------------------------------------------------------------- request bodies
class SimulateRequest(_PydModel):
    model: Dict[str, Any]
    dynamics: Optional[bool] = None
    frames: int = 120


class ValidateRequest(_PydModel):
    model: Dict[str, Any]


class PlanRequest(_PydModel):
    model: Dict[str, Any]
    profile: Dict[str, Any] = {}
    format: str = "json"


class JobRequest(_PydModel):
    kind: str
    spec: Dict[str, Any]
    processes: Optional[int] = None


# ---------------------------------------------------------------- helpers
def _model_or_422(d: dict) -> BowModel:
    try:
        return BowModel.model_validate(d)
    except ValidationError as e:
        raise HTTPException(422, detail=[{"loc": ".".join(str(x) for x in err["loc"]),
                                          "msg": err["msg"]} for err in e.errors()])


def _flat_row(r: dict) -> dict:
    keep = ("eval", "generation", "params", "metrics", "violation", "status", "width_scale",
            "pareto_rank", "rank", "warnings", "error")
    return clean({k: r[k] for k in keep if k in r})


class _Cache:
    def __init__(self, size=16):
        self.size, self.d, self.lock = size, OrderedDict(), threading.Lock()

    def get(self, k):
        with self.lock:
            if k in self.d:
                self.d.move_to_end(k)
                return self.d[k]
        return None

    def put(self, k, v):
        with self.lock:
            self.d[k] = v
            self.d.move_to_end(k)
            while len(self.d) > self.size:
                self.d.popitem(last=False)


class Job:
    def __init__(self, kind: str, spec: dict, processes: int | None):
        self.id = uuid.uuid4().hex[:10]
        self.kind, self.spec, self.processes = kind, spec, processes
        self.status = "queued"
        self.started = time.time()
        self.finished: float | None = None
        self.rows: List[dict] = []
        self.progress: dict = {}
        self.result: dict | None = None
        self.error: str | None = None
        self.cancel = threading.Event()
        self.base = spec.get("base")
        self.lock = threading.Lock()

    def summary(self) -> dict:
        return {"id": self.id, "kind": self.kind, "status": self.status,
                "progress": self.progress, "error": self.error,
                "elapsed_s": (self.finished or time.time()) - self.started,
                "n_rows": len(self.rows)}

    # -- runners
    def run(self):
        self.status = "running"
        try:
            if self.kind == "optimize":
                self._optimize()
            elif self.kind == "sweep":
                self._sweep()
            else:
                raise ValueError(f"unknown job kind {self.kind!r}")
            self.status = "cancelled" if self.cancel.is_set() else "done"
        except Exception as e:  # report, keep the server alive
            self.status = "error"
            self.error = f"{type(e).__name__}: {e}"
            traceback.print_exc()
        finally:
            self.finished = time.time()

    def _check(self):
        if self.cancel.is_set():
            raise Cancelled

    def _optimize(self):
        from .optimize import run_optimize_spec
        budget = int(self.spec.get("budget", 150))

        def progress(info):
            with self.lock:
                self.rows.append(_flat_row(info["row"]))
                best = info["best"]
                self.progress = {"done": info["evals"], "total": budget,
                                 "generation": info["generation"],
                                 "feasible": info["feasible"],
                                 "best": _flat_row(best) if best else None}
            self._check()

        res = run_optimize_spec(self.spec, processes=self.processes, progress=progress)
        self.result = clean({
            "method": res.method, "objectives": res.objectives,
            "variables": [v.path for v in res.variables], "message": res.message,
            "n_evals": len(res.history),
            "best": _flat_row(res.best) if res.best else None,
            "best_model": res.best_model.model_dump(mode="json") if res.best_model else None,
            "front": [r["eval"] for r in res.front if r is not None],
        })
        # pareto ranks are assigned at the end: refresh the stored rows
        with self.lock:
            self.rows = [_flat_row(r) for r in res.history]

    def _sweep(self):
        from .sweep import design_points
        spec = self.spec
        rank_by = spec.get("rank_by", "-stored_energy_J")
        rank_by = [rank_by] if isinstance(rank_by, str) else list(rank_by)
        outputs = list(spec.get("outputs", DEFAULT_OUTPUTS))
        pareto_objs = list(spec.get("pareto", []))
        for k in [r.lstrip("-") for r in rank_by + pareto_objs] + list(spec.get("constraints", {})):
            if k not in outputs:
                outputs.append(k)
        total = len(spec["points"]) if spec.get("points") else \
            len(design_points(spec.get("parameters") or {}, spec.get("mode", "grid")))

        def progress(info):
            with self.lock:
                r = dict(info["row"]); r["eval"] = info["done"]
                self.rows.append(_flat_row(r))
                self.progress = {"done": info["done"], "total": total}
            self._check()

        rows = sweep(spec["base"], spec.get("parameters"), spec.get("mode", "grid"),
                     points=spec.get("points"),
                     normalize_draw_weight_lbf=spec.get("normalize_draw_weight_lbf"),
                     outputs=outputs, processes=self.processes, progress=progress)
        for i, r in enumerate(rows, 1):
            r["eval"] = i
        ranked = rank(rows, rank_by, spec.get("constraints"))
        if pareto_objs:
            pareto(rows, pareto_objs, spec.get("constraints"))
        with self.lock:
            self.rows = [_flat_row(r) for r in rows]
        self.result = clean({"ranked": [r["eval"] for r in ranked], "rank_by": rank_by,
                             "n_evals": len(rows)})


# ---------------------------------------------------------------- app
def create_app(examples_dir: str | os.PathLike | None = None,
               processes: int | None = None) -> FastAPI:
    ex_dir = Path(examples_dir) if examples_dir else DEFAULT_EXAMPLES
    app = FastAPI(title="bowsim", version=__version__,
                  description="Bow physics and design simulator: statics, shot, optimisation.")
    app.add_middleware(GZipMiddleware, minimum_size=2000)
    cache = _Cache()
    jobs: Dict[str, Job] = {}
    sim_lock = threading.Semaphore(max(1, (os.cpu_count() or 2) - 1))
    plot_lock = threading.Lock()      # matplotlib (plan figures and PDF) is not thread-safe

    def examples() -> List[str]:
        return sorted(p.stem for p in ex_dir.glob("*.json")) if ex_dir.is_dir() else []

    @app.get("/api/info")
    def info():
        return {
            "version": __version__,
            "examples": examples(),
            "materials": {k: {"name": m.name, "category": m.category, "E_GPa": m.E / 1e9,
                              "density": m.rho, "sigma_t_MPa": m.sigma_t / 1e6,
                              "sigma_c_MPa": m.sigma_c / 1e6, "notes": m.notes}
                          for k, m in MATERIALS.items()},
            "string_materials": {k: {"name": s.name, "notes": s.notes}
                                 for k, s in STRING_MATERIALS.items()},
            "outputs": list(DEFAULT_OUTPUTS),
            "dynamic_outputs": list(DYNAMIC_KEYS),
            "cpu_count": os.cpu_count() or 1,
            "explain": {k: {"label": e["label"], "unit": e["unit"], "short": e["short"],
                            "group": e["group"]} for k, e in explain.M.items()},
        }

    @app.get("/api/examples/{name}")
    def example(name: str):
        if name not in examples():
            raise HTTPException(404, f"no example {name!r}")
        d = json.loads((ex_dir / f"{name}.json").read_text())
        return as_model(d).model_dump(mode="json")

    @app.get("/api/schema")
    def schema():
        return BowModel.model_json_schema()

    @app.post("/api/validate")
    def validate(req: ValidateRequest):
        return _model_or_422(req.model).model_dump(mode="json")

    @app.post("/api/simulate")
    def run(req: SimulateRequest):
        model = _model_or_422(req.model)
        md = model.model_dump(mode="json")
        sim = copy.deepcopy(md)
        sim["dynamics"]["snapshots"] = max(int(req.frames), int(sim["dynamics"]["snapshots"]))
        key = hashlib.sha1(json.dumps([sim, req.dynamics], sort_keys=True).encode()).hexdigest()
        hit = cache.get(key)
        if hit is not None:
            return JSONResponse(hit)
        t0 = time.time()
        with sim_lock:
            try:
                res = simulate(BowModel.model_validate(sim), dynamics=req.dynamics)
            except (SolverError, ValueError, np.linalg.LinAlgError) as e:
                raise HTTPException(422, detail=[{"loc": "simulation",
                                                  "msg": f"{type(e).__name__}: {e}"}])
        out = results_payload(res, md)
        out["elapsed_s"] = time.time() - t0
        cache.put(key, out)
        return JSONResponse(out)

    @app.post("/api/jobs")
    def start_job(req: JobRequest):
        if req.kind not in ("optimize", "sweep"):
            raise HTTPException(422, f"unknown job kind {req.kind!r}")
        spec = dict(req.spec)
        if not isinstance(spec.get("base"), dict):
            raise HTTPException(422, "spec.base must be a model (JSON object)")
        spec["base"] = _model_or_422(spec["base"]).model_dump(mode="json")
        job = Job(req.kind, spec, req.processes or processes)
        jobs[job.id] = job
        threading.Thread(target=job.run, daemon=True, name=f"bowsim-job-{job.id}").start()
        return job.summary()

    @app.get("/api/jobs")
    def list_jobs():
        return [j.summary() for j in jobs.values()]

    def _job(job_id) -> Job:
        if job_id not in jobs:
            raise HTTPException(404, f"no job {job_id!r}")
        return jobs[job_id]

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: str, since: int = 0):
        j = _job(job_id)
        with j.lock:
            out = j.summary()
            out["rows"] = j.rows[since:]
            out["result"] = j.result
        return out

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        j = _job(job_id)
        j.cancel.set()
        return j.summary()

    @app.get("/api/jobs/{job_id}/model/{eval_id}")
    def job_model(job_id: str, eval_id: int):
        from .optimize import row_model
        j = _job(job_id)
        with j.lock:
            row = next((r for r in j.rows if r.get("eval") == eval_id), None)
        if row is None:
            raise HTTPException(404, f"no design {eval_id} in job {job_id}")
        return row_model(j.base, row).model_dump(mode="json")

    # -- build plans
    @app.post("/api/plan")
    def plan(req: PlanRequest):
        from .buildplan import BuilderProfile, make_plan
        model = _model_or_422(req.model)
        try:
            prof = BuilderProfile(**req.profile)
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, f"profile: {exc}")
        with plot_lock, sim_lock:
            try:
                p = make_plan(model, prof)
            except (SolverError, ValueError, np.linalg.LinAlgError) as exc:
                raise HTTPException(422, f"could not simulate the design: {exc}")
        if req.format == "zip":
            from fastapi.responses import Response
            name = p.data["design"]["name"]
            fn = "".join(c if c.isalnum() else "-" for c in name).strip("-")[:60] or "bow"
            return Response(p.zip(), media_type="application/zip",
                            headers={"Content-Disposition": f'attachment; filename="{fn}-plan.zip"'})
        return {"data": p.data, "html": p.html}

    # -- the wiki
    @app.get("/api/wiki")
    def wiki_pages():
        return wikigen.pages()

    @app.get("/api/wiki/{page}")
    def wiki_page(page: str):
        try:
            return wikigen.render_page(page)
        except KeyError:
            raise HTTPException(404, f"no wiki page {page!r}")

    if (wikigen.WIKI / "img").is_dir():
        app.mount("/wiki/img", StaticFiles(directory=wikigen.WIKI / "img"), name="wiki-img")

    # -- the workspace
    if WEB.is_dir():
        app.mount("/static", StaticFiles(directory=WEB), name="static")

        @app.middleware("http")
        async def revalidate_static(request, call_next):
            # a local app: always revalidate, so an upgraded workspace never runs stale JS
            response = await call_next(request)
            if request.url.path.startswith("/static/"):
                response.headers["Cache-Control"] = "no-cache"
            return response

        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})

    return app


def serve(host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True,
          examples_dir=None, processes: int | None = None):
    import multiprocessing
    import uvicorn
    # worker processes for optimisation jobs are started from a server thread:
    # 'spawn' avoids forking a multi-threaded process (and matches Windows/macOS)
    try:
        multiprocessing.set_start_method("spawn")
    except RuntimeError:
        pass
    app = create_app(examples_dir, processes)
    url = f"http://{host}:{port}/"
    print(f"bowsim {__version__}: workspace at {url}  (Ctrl+C to stop)", flush=True)
    if open_browser:
        import webbrowser
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
