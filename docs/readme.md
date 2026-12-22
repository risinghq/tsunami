# Manual

The root [README](../readme.md) covers installation and a first run.
[Contributing](../.github/contributing.md) covers the contributor workflow.

## Research

The model, how it is checked, and the studies it has run.

1. [Science](science.md): input units, numerical rules and report
   transformations.
2. [Flood](flood.md): our own nonlinear solver for inundation and run-up, its
   papers and the NTHMP benchmarks it passes.
3. [Inundation](inundation.md): flood one coast with a forecast's source, the
   coasts and elevation models, and the files a run writes.
4. [Worked events](events.md): Pisco, Maule, Iquique and Illapel against DART
   buoys and tide gauges, from the USGS model and the legacy rectangle.
5. [Hazard](hazard.md): fifty-year tsunami hazard at the central Peru ports with
   stochastic slip, against Davila et al. (2025).
6. [Chorrillos](chorrillos.md): Chorrillos flooded for Mw 8.8 to 9.0, our solver
   against GeoClaw, and both against Davila et al. (2025).
7. [Parity](parity.md): the MATLAB and Fortran programs the Python stages are
   compared with.

## Run the service

8. [Forecasts](forecasts.md): the tsunami forecast that runs on its own for each
   large offshore earthquake USGS or IGP lists.
9. [Quakes](quakes.md): the service that maps the shaking of each earthquake
   IGP's accelerometers record, and the routes that serve the maps.
10. [Deploy](deploy.md): configure, start, inspect and stop the service stack.
11. [Release](release.md): cut a release, what it ships, and what its dry run
    checks.

## Develop

12. [Architecture](architecture.md): what each component owns and where its code
    is.
13. [Pipeline](pipeline.md): the stages, their files and the resume checkpoint.
14. [Jobs](jobs.md): a simulation's states, lifecycle, recovery and the rules
    that keep the stores consistent.
15. [Database](database.md): tables, schemas and runtime roles.
16. [Testing](testing.md): which suite answers which question.
17. [Performance](performance.md): the bench, where a run spends its time and
    the kernel seam.
18. [Design](design.md): the web app's fonts, colour, type, layout, motion and
    components.

## Common tasks

- [Add a flood coast](deploy.md#flood-coasts)
- [Add a worker host](deploy.md#add-a-worker-host)
- [Add a kernel backend](performance.md#kernel-seam)
- [Rerun the worked events](events.md)
