# Performance

Where a run spends its time, how to measure it, and the seam a faster kernel
plugs into. The hazard's Green's functions are the heaviest job in the package:
640 subfaults, each propagated for three hours on a 1′ grid
([Hazard](hazard.md)).

## Measure

```sh
python -m tsunami.bench
python -m tsunami.bench --bathymetry ETOPO_2022_v1_60s_N90W180_bed.nc \
  --dtypes float32 --batches 1,4 --threads 1,2,4,8
```

The bench times each stage of one Green's function run on the hazard domain:
Okada's deformation, the horizontal term and the Kajiura filter on the zone's
window, then the leapfrog for every precision, batch size and thread count
given. It prints the best of `--repeat` runs. Without `--bathymetry` it builds a
synthetic margin, a sea floor falling 40 m per km off the coast to 5000 m, so it
needs no data. Timings depend on the grid's size, not its depths.

Compare timings on one host, single-threaded, with the host otherwise idle.
Multi-threaded timings on a desk with mixed core types vary by half from run to
run.

## Where the time goes

On a Core Ultra 7 265K, synthetic margin, 1′ grid of 630 by 630 cells, window of
576 by 537:

| Stage                                  | Time         |
| -------------------------------------- | ------------ |
| Okada deformation                      | 160 ms       |
| Horizontal term                        | 3 ms         |
| Kajiura filter                         | 330 ms       |
| Leapfrog, one step, float64, 1 thread  | 0.57–0.61 ms |
| Leapfrog, one step, float32, 1 thread  | 0.31–0.36 ms |
| Leapfrog, one step, float64, 8 threads | 0.08–0.17 ms |
| Leapfrog, one step, float32, 8 threads | 0.08–0.13 ms |

A three-hour Green's function takes 2080 steps of 5.2 s. On one thread in
float64 that is 1.2 s of leapfrog against 0.5 s for the source stages; in
float32, 0.7 s against 0.5 s.

What the numbers show:

- float32 halves a single-threaded step against float64. Five subfaults'
  three-hour records at three gauges differ from float64 by at most 1.5e-8 m per
  metre of slip, a millionth of their peak, and the whole run is 1.65 times
  faster. `greens` steps in float32; `propagate` keeps float64. On 8 threads
  both precisions reach the memory bandwidth, about 5 Gcell/s, and float32 gains
  nothing there.
- The Kajiura filter took 800 ms. It pads its transform to at least twice the
  window, and 2 × 537 = 1074 has the prime factor 179, which pocketfft
  transforms slowly. Padding up to 1080, whose factors are 2, 3 and 5, and
  building each level's 1/cosh from a running product of e^-kh brought it to 330
  ms with the same result to 5e-13.
- A batch of sources gains nothing on this grid. Four float64 sources on one
  thread take 0.88 ms per source-step against 0.61 ms for one, because their
  state no longer fits in cache. Float32 batches on 8 threads only match single
  sources. Processes with one thread each, one source at a time, are the most
  work per core.
- Tracking each cell's maximum and arrival costs about 37% of a step.
  `propagate` tracks them for a map; `propagate_many`, which the Green's
  functions use, does not.

## Kernel seam

`tsunami/kernels/` holds the leapfrog. `Leapfrog` holds the per-cell
coefficients of a grid in one precision. A backend holds the state of a batch of
sources, shape (sources, lat, lon), and implements the `Backend` protocol:
`advance` steps it, `sample` reads gauge cells, and `fields` returns the
surface, maximum and arrival when it tracks them. `propagation.py` builds the
time step and gauge sampling and drives any backend through that protocol.

`kernels/cpu.py` is the numba backend. Each thread takes whole rows, runs every
source through a row before the next, and loops along contiguous longitudes,
which the compiler vectorises. A new backend goes in its own module, is named in
`kernels.backend`, and must pass the batch test in `test_propagation.py`: a
batch records what each source records alone.

## GPU and NPU

There is no GPU backend, because the CPU beat the integrated GPU on both hosts
measured. An OpenCL port of the leapfrog, two kernels per step, matched the
CPU's surface to 2e-6 in float32 and 3e-15 in float64. Time per step on the
synthetic margin:

| Host              | Precision | iGPU            | CPU, 1 thread | CPU, all threads used |
| ----------------- | --------- | --------------- | ------------- | --------------------- |
| Core Ultra 7 265K | float32   | 0.49 ms, Arc    | 0.31 ms       | 0.05 ms, 8 threads    |
| Core Ultra 7 265K | float64   | 1.07 ms, Arc    | 0.54 ms       | 0.06 ms, 8 threads    |
| Core i5-6500      | float32   | 0.74 ms, HD 530 | 0.58 ms       | 0.30 ms, 4 threads    |
| Core i5-6500      | float64   | 1.72 ms, HD 530 | 1.36 ms       | 1.06 ms, 4 threads    |

A discrete GPU has not been measured.

Intel's NPU does not suit the leapfrog. It
[computes in float16](https://docs.openvino.ai/2025/openvino-workflow/running-inference/inference-devices-and-modes/npu-device.html),
which rounds each value to about one part in 2000, and a three-hour run adds
2080 small changes to each discharge. WSL also exposes no NPU device.
