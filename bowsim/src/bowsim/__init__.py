"""bowsim - programmable bow physics & design simulator.

Quick start::

    import bowsim
    res = bowsim.simulate("examples/glass_recurve.json")
    print(res.metrics["draw_weight_lbf"], res.metrics["stored_energy_J"])

    rows = bowsim.sweep("examples/glass_recurve.json",
                        {"riser.setback_mm": [0, 10, 20]})
"""
import os as _os

# The FE matrices are small and dense: multi-threaded BLAS only adds overhead
# (and oversubscribes the CPU in parallel sweeps).  Respect explicit settings.
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    _os.environ.setdefault(_v, "1")

__version__ = "0.3.0"

from .model import BowModel  # noqa: E402
from .api import simulate, variant, as_model, get_path, set_path  # noqa: E402
from .sweep import sweep, rank, pareto, run_spec, design_points  # noqa: E402
from .optimize import optimize, run_optimize_spec, OptimizeResult  # noqa: E402
from .materials import MATERIALS, STRING_MATERIALS, Material, StringMaterial  # noqa: E402
from .geometry import golden_riser_layout, PHI  # noqa: E402

__all__ = ["BowModel", "simulate", "variant", "as_model", "get_path", "set_path",
           "sweep", "rank", "pareto", "run_spec", "design_points", "optimize",
           "run_optimize_spec", "OptimizeResult", "MATERIALS", "STRING_MATERIALS",
           "Material", "StringMaterial", "golden_riser_layout", "PHI"]
