# Testing

Each suite answers a different question.

| Command                 | Question                                       | Needs                                                                   |
| ----------------------- | ---------------------------------------------- | ----------------------------------------------------------------------- |
| `mise run test:py`      | Do the Python units behave as specified?       | nothing                                                                 |
| `mise run test:jit`     | Does the compiled flood solver pass its tests? | nothing                                                                 |
| `bun --filter web test` | Do the web units behave as specified?          | nothing                                                                 |
| `mise run test:golden`  | Did the full pipeline output change?           | the tidemap binary, which `mise run install` installs                   |
| `mise run test:parity`  | Does Python match the MATLAB and Fortran runs? | `TSDHN_TOOLS_DIR` for Fortran cases; `ttt_client` for travel-time cases |

`mise run check` runs lint, typecheck, the unit tests, the flood solver tests
and the builds. `mise run check:web` runs the web part alone.

Run one test with:

```sh
uv run pytest packages/tsdhn/tests/test_legacy_propagation.py::test_mass_step_hand_computed
```

## Fast tests

`mise run test:py` runs the Python suite. It covers source parameters, longitude
conversion, file formats, numerical update rules, checkpoints, resume behavior
and report transformations with focused inputs. The map tests draw small PDFs
with the tidemap binary.

The suite turns off Numba's compiler so coverage can trace the kernels. Tests
that would then run for minutes carry the `jit` mark and run in
`mise run test:jit` instead, where coverage sees the code around the compiled
kernels but not inside them. These are the analytic and NTHMP benchmarks in
[Flood](flood.md#benchmarks), the nested grids and the coastal event run. A new
kernel branch needs a small test without the mark.

## Golden tests

`mise run test:golden` runs the full Python pipeline. It checks output sets,
fixed-width fingerprints and selected spatial values for a saved scenario. A
golden result tells you whether the output changed for that scenario. The
production pipeline needs the tidemap binary, but not the legacy binaries or
`ttt_client` used by the parity suite.

The numerical-value tests compare the checked-in Alaska model data. They are not
an independent scientific validation of the source relations. Their rectangle
values depend on the legacy rigidity constant and longitude frame.

## Parity tests

`mise run test:parity` compares Python checkpoints with saved MATLAB data and
compiled Fortran output within an explicit tolerance. [Parity](parity.md)
describes the references, the Fortran tools and the MATLAB capture.

## CI

A `Changes` job at the top of CI and Release reads the diff and turns jobs off
([`changes.py`](../scripts/ci/changes.py)). A skipped job reports as skipped, so
a required check is never left pending. Only a pull request skips jobs in CI. In
Release, a manual run and a tag run every job. A push to master that changes
more than documentation runs the image jobs and the promotion, and skips the
package and notes jobs, which ran on its pull request.

| Job                                                 | Workflow   | Runs when the change is |
| --------------------------------------------------- | ---------- | ----------------------- |
| `Check`                                             | CI         | not documentation only  |
| `Diff coverage gates`                               | CI         | not documentation only  |
| `Docs format`                                       | CI         | documentation only      |
| `CodeQL`, `Dependency audit` (both)                 | Security   | any                     |
| `Build sdist + wheels`                              | Release    | any pull request        |
| `Build model asset bundle`, `Create GitHub release` | Release    | any pull request        |
| `Build candidate Docker`, `Smoke candidate image`   | Release    | an image input          |
| `Promote Docker images`                             | Release    | an image input          |
| `Deploy the web Worker`                             | Deploy web | a master web change     |

Documentation is every file matching `*.md` or `docs/**`. A pull request from a
fork cannot push images, so it runs the image jobs on no change. On a pull
request that runs no image job, `Create GitHub release` only checks that the
notes file and the model bundle exist. `Deploy web` runs only on master, for a
push that changes `apps/web/`, the root `package.json`, `bun.lock` or
`mise.toml` ([Deploy](deploy.md#web-worker)).

An image input is a path the image Dockerfile `COPY`s or a file the smoke test
reads. `mise run check` already builds and tests the source under `packages/`,
so a change there does not rebuild the image. The manifests do:
`pyproject.toml`, `uv.lock` and `packages/*/pyproject.toml`. So do `deploy/`,
`.dockerignore`, `model/`, `release.yml` and `.github/release-notes.md`.
[Release](release.md#image-build-cache) explains the build cache.

## Choose evidence for a change

| Change                                     | Evidence                                          |
| ------------------------------------------ | ------------------------------------------------- |
| Refactor with unchanged numerical behavior | Focused tests and relevant comparison             |
| File-format change                         | Reader/writer test and downstream stage test      |
| Dtype or evaluation-order change           | Edge cases, comparison, and spatial golden output |
| New scientific relation                    | Independent worked example and source citation    |
| Boundary or wet-cell rule                  | Hand-computed small-grid test and comparison      |
| Checkpoint layout or meaning               | Resume equivalence and version rejection          |
| Display transformation                     | Raw-value preservation and report regression      |

When a comparison fails, start at the earliest failing checkpoint, because later
checkpoints differ when an earlier stage changed. Keep units, coordinate frames,
dtypes, indexing and output precision explicit in expected values.
