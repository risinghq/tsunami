# Parity

The Python stages are compared with the MATLAB and Fortran programs they
replace. A match shows that Python reproduces the reference within a tolerance.
It does not show that the reference is physically right.

## Reference map

| Python code                          | Reference               | Compared                                      |
| ------------------------------------ | ----------------------- | --------------------------------------------- |
| `calculator.py` and source relations | `model/fault_plane.f90` | Source dimensions, slip, and mechanism values |
| `fault_plane.py`                     | `model/fault_plane.f90` | Fault placement and intermediate files        |
| `deform.py`                          | `model/def_oka.f`       | Okada-based deformation                       |
| `tsunami.py`                         | `model/tsunami1.for`    | Linear shallow-water propagation              |
| Python checkpoints                   | Saved MATLAB traces     | Selected intermediate values                  |

`model/deform.for` is a different, Mansinha-Smylie deformation model. The
comparison uses `model/def_oka.f`, which `scripts/build-parity-tools.sh` and
`model/Makefile` build as `deform`.

## Preserved behavior

The Python stages keep these details of the references:

- mixed longitude frames between public inputs and model grids;
- one-based grid indices in intermediate files;
- integer truncation before fault-window snapping;
- a fixed 90-degree rake in the fault-plane path;
- float32 calculation in deformation and propagation;
- singular branches in the Okada calculation;
- fixed grid, time-step, sampling and update-order constants;
- fixed-width output fields and decimal quantization.

[Science](science.md) states the numerical rules and [Pipeline](pipeline.md) the
quantization between stages and the output formats.
[Science](science.md#legacy-substitutions) lists the rules that replace a
computed value with a fixed one.

Checkpoint state is Python's own and has no Fortran counterpart.

## Run the comparison

```sh
mise run test:parity
```

Python cases and the saved MATLAB traces need no extra tools. Fortran cases need
the programs `scripts/build-parity-tools.sh` compiles into `TSDHN_TOOLS_DIR`
(mise sets it to `.tsdhn/tools`) and are skipped without them.

Travel-time cases run NOAA's `ttt_client` from the TTT SDK and are skipped where
it is not installed. The SDK licence, `doc/TTTSDK_license.txt`, forbids
distributing it, so no repository file or image contains it:

> Users of the TTT SDK may build their own application by linking to the TTT
> SDK. They may also use the ttt_client executable; output from this tool may be
> used with GMT to make various maps. The TTT SDK and associated files may not
> be distributed; interested parties should contact ITIC/NOAA for further
> details.

The tsunami comparison gives both solvers the same fault-plane and deformation
inputs, so it isolates propagation. It does not compare two complete production
runs. Tolerances allow for float32 rounding and fixed-width quantization.

## Course reference: Huacho 1966

Liuba Ramos (UNMSM, "Tópicos avanzados en tsunamis") let us use her course cases
as a reference. Her repositories carry no licence, so nothing of hers is in this
repository: no code, binaries or grids. The comparison below ran locally on her
files and is recorded here as a result.

The case is her Huacho 1966 source: twelve 200 km by 120 km segments, strike
335, dip 12, rake 90, top depths 3.5, 11.8 and 20.1 km. Her `deform_a.grd` is
the vertical deformation on a 961 by 1201 grid of 1853.2488 m cells, from 84W
and 20S. `tsunami.source.okada.okada` ran each segment on that flat grid and the
results were summed.

| Measure                          | Value                          |
| -------------------------------- | ------------------------------ |
| Cells within the grid's rounding | 95 % (the grid has 1 mm steps) |
| RMS difference                   | 0.34 mm                        |
| Largest difference               | 17 mm, in the far corner       |
| Range of her grid                | -2.264 to 5.361 m              |

The kernels agree. The largest differences sit more than 400 km from the fault,
where a float32 sum of four large corner terms leaves rounding error.

Her segment table places each segment in two conventions that differ from
`Subfault`:

- `I0` and `J0` count cells from the grid corner to the segment's origin, so the
  origin is `I0` cells away, not `I0-1`: her code measures offsets as
  `(I-1)-I0`. Using `I0-1` shifts the fault by one cell and the RMS rises from
  0.34 mm to 21 mm.
- The origin is the start of the top edge. The centre of the rectangle is half a
  length along strike and half the horizontal width down dip from it, and its
  depth is the top depth plus half the width times sin(dip).

Her geographic cases (Callao, Chimbote, Paracas) are not a solver reference. Her
repositories hold the topography and bathymetry preparation for those ports, a
COMCOT control file and the TUNAMI source, but no wave heights, arrival times or
tide-gauge series. The solver comparison waits for her propagation output, not
for more inputs.

## Refresh the MATLAB traces

The saved traces are captured evidence. A refresh records the input case, the
source, the checkpoint names and the reason for the new capture.

```sh
uv run python scripts/capture_matlab_fixtures.py fault_plane
```

The script runs MATLAB in a container and needs the MathWorks image and a
license. `mise run capture:matlab` runs the same script. The comparison code is
described in [`packages/tsdhn-parity`](../packages/tsdhn-parity/readme.md).
