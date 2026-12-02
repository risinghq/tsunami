"""GeoClaw settings for a run directory written by tsunami.inundation.

This file runs under clawpack's Python, not tsunami's: `python setrun.py`
in the run directory reads run.json and writes GeoClaw's .data files. It
imports nothing from tsunami.
"""

import json
from pathlib import Path

from clawpack.clawutil import data
from clawpack.geoclaw import fgmax_tools


def setrun(claw_pkg: str = "geoclaw") -> data.ClawRunData:
    run = json.loads(Path("run.json").read_text())
    rundata = data.ClawRunData(claw_pkg, 2)
    domain = run["domain"]

    claw = rundata.clawdata
    claw.lower = [domain["west"], domain["south"]]
    claw.upper = [domain["east"], domain["north"]]
    claw.num_cells = [
        round((domain["east"] - domain["west"]) / run["step"]),
        round((domain["north"] - domain["south"]) / run["step"]),
    ]
    claw.num_eqn, claw.num_aux, claw.capa_index = 3, 3, 2
    claw.t0 = 0.0
    claw.output_style = 1
    claw.num_output_times = run["outputs"]
    claw.tfinal = run["duration"]
    claw.output_t0 = False
    claw.output_format = "binary32"
    claw.output_q_components = "all"
    claw.output_aux_components = "none"
    claw.verbosity = 0
    claw.dt_variable = True
    claw.dt_initial = 0.2
    claw.cfl_desired, claw.cfl_max = 0.75, 1.0
    claw.steps_max = 1_000_000
    claw.order = 2
    claw.dimensional_split = "unsplit"
    claw.transverse_waves = 2
    claw.num_waves = 3
    claw.limiter = ["mc", "mc", "mc"]
    claw.use_fwaves = True
    claw.source_split = "godunov"
    claw.num_ghost = 2
    claw.bc_lower = ["extrap", "extrap"]
    claw.bc_upper = ["extrap", "extrap"]
    claw.checkpt_style = 0

    amr = rundata.amrdata
    ratios = run["ratios"]
    amr.amr_levels_max = len(ratios) + 1
    amr.refinement_ratios_x = list(ratios)
    amr.refinement_ratios_y = list(ratios)
    amr.refinement_ratios_t = list(ratios)
    amr.aux_type = ["center", "capacity", "yleft"]
    amr.flag_richardson = False
    amr.flag2refine = True
    amr.regrid_interval = 3
    amr.regrid_buffer_width = 2
    amr.clustering_cutoff = 0.7
    amr.verbosity_regrid = 0

    for region in run["regions"]:
        box = region["box"]
        rundata.regiondata.regions.append(
            [
                region["min_level"],
                region["max_level"],
                region["start"],
                1e10,
                box["west"],
                box["east"],
                box["south"],
                box["north"],
            ]
        )

    geo = rundata.geo_data
    geo.gravity = 9.81
    geo.coordinate_system = 2
    geo.earth_radius = 6367.5e3
    geo.coriolis_forcing = False
    geo.sea_level = 0.0
    geo.dry_tolerance = 1e-3
    geo.friction_forcing = True
    geo.manning_coefficient = run["manning"]
    geo.friction_depth = 1e6
    rundata.refinement_data.variable_dt_refinement_ratios = True
    rundata.refinement_data.wave_tolerance = 0.02

    for name in run["topo"]:
        rundata.topo_data.topofiles.append([3, str(Path(name).resolve())])
    rundata.dtopo_data.dtopofiles.append([3, str(Path(run["dtopo"]).resolve())])
    rundata.dtopo_data.dt_max_dtopo = 0.2
    rundata.qinit_data.qinit_type = 0

    rundata.fgmax_data.num_fgmax_val = 1
    box, finest = run["fgmax"], run["finest"]
    grid = fgmax_tools.FGmaxGrid()
    grid.point_style = 2
    grid.x1, grid.x2 = box["west"] + finest / 2, box["east"] - finest / 2
    grid.y1, grid.y2 = box["south"] + finest / 2, box["north"] - finest / 2
    grid.dx = finest
    grid.tstart_max = run["fgmax_start"]
    grid.tend_max = 1e10
    grid.dt_check = 0.0
    grid.min_level_check = amr.amr_levels_max
    grid.arrival_tol = 1e-2
    grid.interp_method = 0
    rundata.fgmax_data.fgmax_grids.append(grid)
    return rundata


if __name__ == "__main__":
    setrun().write()
