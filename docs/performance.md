# Performance

Where a run spends its time, how to measure it, and the seam a faster kernel
plugs into. The hazard's Green's functions are the heaviest job in the package:
the records of 640 subfaults at five gauges, three hours long, on a 1′ grid
([Hazard](hazard.md)).

## Measure

```sh
python -m tsunami.bench
python -m tsunami.bench --bathymetry ETOPO_2022_v1_60s_N90W180_bed.nc \
  --dtypes float64 --threads 1,2,4,8
```

The bench times each stage on the hazard domain: Okada's deformation, the
horizontal term and the Kajiura filter for one subfault on its own window, the
whole uplift with its tail over the grid, then the leapfrog for every precision
and thread count given. It prints the best of `--repeat` runs. Without
`--bathymetry` it builds a synthetic margin, a sea floor falling 40 m per km off
the coast to 5000 m, so it needs no data.

Compare timings on one host, single-threaded, with the host otherwise idle.
Multi-threaded timings on a desk with mixed core types vary by half or more from
run to run.

## Where the time goes

On a Core i5-6500, synthetic margin, 1′ grid of 630 by 630 cells, one thread.
The first three stages run on the subfault's own window of 251 by 251 cells:

| Stage                       | Time    |
| --------------------------- | ------- |
| Okada deformation           | 20 ms   |
| Horizontal term             | 1.4 ms  |
| Kajiura filter              | 34 ms   |
| Uplift with its tail        | 72 ms   |
| Leapfrog, one step, float64 | 1.19 ms |
| Leapfrog, one step, float32 | 0.65 ms |

A three-hour run takes 2080 steps, about 2.5 s in float64. The zone's Green's
functions take one uplift per subfault and one run per gauge, so the 640 uplifts
and the five runs take about the same time. The Kajiura filter on the own window
is now the largest part of an uplift, and the tail over the whole grid takes
about a quarter.

## What made it faster

- **One run per gauge.** The linear equations are reciprocal: a unit of volume
  at a gauge raises a source cell as much as the same volume at that cell raises
  the gauge. `reciprocal` runs the leapfrog once from each gauge and reads every
  subfault's record from it. The zone took 76 minutes with one run per subfault.
  It now takes 11 minutes and 5.4 minutes of CPU time. Other work loaded the
  host both times. The records differ from the old ones by at most 5.5e-8 m, a
  millionth of their peak.
- **A shorter Kajiura pad.** The filter padded its transform to twice the
  window. Its response falls off within a few depths, so ten depths of padding
  give the same result to 2e-9 of the peak, in about a third of the time.
- **One sweep per step.** The kernel updates each row's discharge and then the
  elevation behind it, so a row is read from memory once. The fields are
  identical to those of two sweeps. One thread gains 15 to 30%.
- **Each subfault on its own window.** Each Green's function computed its uplift
  on the zone's whole window. Now a subfault's uplift is computed at the grid's
  step and filtered on its own window, 2° plus half its size around it. Beyond
  that window the uplift is a broad subsidence near 1e-5 of the slip that still
  holds 12 to 18% of its volume. It is computed unfiltered at the centres of
  blocks about 10 km across, over the whole grid. The zone's window had cut that
  tail. On a Core i5-6500 with four workers, the zone's Green's functions took
  152 s, down from 402 s. A reference computed at the grid's step over the whole
  grid took 479 s. Against it, the hazard scenarios' peaks at the gauges now
  differ by at most 0.16%, down from 2.9%. A rerun from saved records still
  takes 21 s.
- **Records read in batches.** `reciprocal` weighed each sample's field against
  all 640 uplifts in its own product, so the 610 MB of uplifts were read from
  memory once per sample. It now keeps 64 samples' fields and weighs them in one
  product, which reads the uplifts once per batch.
- **The build sent to each worker once.** A worker used to receive the grid with
  every subfault. Now the pool hands it to each worker when it starts.
- **Okada compiled.** numba compiles Okada's equations into one loop over the
  points, with the four corners and three dislocations summed in registers
  instead of whole-window temporaries. The terms are the same; the results agree
  with the numpy version to 5e-15 of the peak, opening, vertical and
  surface-breaking faults included. On the i5-6500 the evaluation fell from 63
  to 20 ms per window.

  With these three changes, the zone's Green's functions take 68 s on the
  i5-6500 with four workers, against 156 s for the previous version run back to
  back under the same load. The records agree to float32 rounding: at most
  7.8e-8 m, 3e-6 of the peak.

## Flood in float32

`inundate` runs its nested grids in float32, and each stage advances the rows in
one vectorised pass. One flood of Callao on the glo30 terrain, 11,117 s of sea
after an Mw 8.5 source, on one four-core host that other work shared. The
several-pass solver is the one this replaced:

| Quantity               | One pass, float32 | Several passes, float32 | Several passes, float64 |
| ---------------------- | ----------------- | ----------------------- | ----------------------- |
| Wall time              | 3,556 s           | 9,836 s                 | 13,052 s                |
| Flooded area           | 4.962 km²         | 4.967 km²               | 4.962 km²               |
| Deepest water          | 7.084 m           | 7.124 m                 | 7.099 m                 |
| Reach inland           | 0.587 km          | 0.587 km                | 0.587 km                |
| Cells deeper than 1 cm | 242,757           | 242,768                 | 242,757                 |

The deepest water is in the same cell in all three. Over the 366,000 cells of the
finest grid, the greatest depths of the one-pass solver differ from the float64
run by 1.6 mm on average, by 3.1 cm at the 99th percentile and by 32 cm at most;
6 cells disagree on being deeper than 1 cm. The several-pass float32 run differs
from it by 5 mm on average and 29 cm at most.

The one-pass float32 run took 825 s on a Ryzen 7 5700G with eight cores, and
gave the same depths bit for bit.

Milliseconds per step on a synthetic coast of 888 by 888 cells, four threads on
the same four-core host:

| Precision | Several passes | One pass |
| --------- | -------------- | -------- |
| float32   | 63 to 64       | 25 to 28 |
| float64   | 75 to 86       | 41 to 42 |

`Flood` itself defaults to float64, and the benchmarks in [flood.md](flood.md)
run in it.

## Numba and Rust

A Rust port of the two-sweep leapfrog gave the same field and was no faster than
numba, which compiles through LLVM too. Milliseconds per float32 step, one
thread:

| Grid         | numba | Rust | Rust, native target |
| ------------ | ----- | ---- | ------------------- |
| 630 by 630   | 0.40  | 0.68 | 0.45                |
| 2520 by 2520 | 32.3  | 38.6 | 32.2                |

A single-sweep Rust port for the native target took 21.9 ms on the larger grid
and 0.43 ms on the smaller. The number of runs decides the time, not the
language.

## Kernel seam

`tsunami/kernels/` holds the leapfrog. `Leapfrog` holds the per-cell
coefficients of a grid in one precision. A backend holds the state of one source
and implements the `Backend` protocol: `advance` steps it, `sample` reads chosen
cells, and `fields` returns the surface, maximum and arrival when it tracks
them. `propagation.py` builds the time step and gauge sampling and drives any
backend through that protocol.

`kernels/cpu.py` is the numba backend. A new backend goes in its own module, is
named in `kernels.backend`, and must pass the tests in `test_propagation.py`.

## GPU and NPU

There is no GPU backend, because the CPU beat the integrated GPU on both hosts
measured. An OpenCL port of the leapfrog, two kernels per step, matched the
CPU's surface to 2e-6 in float32 and 3e-15 in float64. Time per step on the
synthetic margin, the CPU's with the earlier two-sweep kernel:

| Host              | Precision | iGPU            | CPU, 1 thread | CPU, all threads used |
| ----------------- | --------- | --------------- | ------------- | --------------------- |
| Core Ultra 7 265K | float32   | 0.49 ms, Arc    | 0.31 ms       | 0.05 ms, 8 threads    |
| Core Ultra 7 265K | float64   | 1.07 ms, Arc    | 0.54 ms       | 0.06 ms, 8 threads    |
| Core i5-6500      | float32   | 0.74 ms, HD 530 | 0.58 ms       | 0.30 ms, 4 threads    |
| Core i5-6500      | float64   | 1.72 ms, HD 530 | 1.36 ms       | 1.06 ms, 4 threads    |

The leapfrog has not been measured on a discrete GPU. The flood solver has: a
CUDA port that compiles the solver's own flux functions for the device, on a
synthetic coast of 884 by 884 cells. Milliseconds per step:

| Precision | Ryzen 7 5700G, 8 cores | RTX 4070 Ti SUPER | Greatest depths differ by |
| --------- | ---------------------- | ----------------- | ------------------------- |
| float32   | 7.4                    | 1.4 to 1.7        | 9e-5 m of 188 m           |
| float64   | 13.4                   | 3.9               | 2e-13 m of 188 m          |

A float32 step takes as long on 116 by 116 cells as on 884 by 884, so on grids
of this size the time goes to launching kernels and copying the sides, not to
the arithmetic. The port covers one grid and not the nesting. The solver has no
GPU backend, because no host that runs floods for users has a discrete GPU.

Intel's NPU does not suit the leapfrog. It
[computes in float16](https://docs.openvino.ai/2025/openvino-workflow/running-inference/inference-devices-and-modes/npu-device.html),
which rounds each value to about one part in 2000, and a three-hour run adds
2080 small changes to each discharge. WSL also exposes no NPU device.
