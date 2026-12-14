# Release

The `Release` workflow, [`release.yml`](../.github/workflows/release.yml),
builds the wheels, the model bundle and the two container images. It publishes
them when you push a tag that matches `v*.*.*`. A push to master that changes
more than documentation builds the images and tags them `sha-<short commit>`;
the production host deploys them ([Deploys](deploy.md#deploys)).

## What a release ships

- The `tsdhn-api` and `tsdhn-backup` images on GHCR, tagged with the version.
- A GitHub release with the model bundle, which `tsdhn assets install`
  downloads, and the `tsdhn-ttt` wheel and sdist.

The web app is a Cloudflare Worker and deploys apart from a release
([Deploy](deploy.md#web-worker)).

Nothing goes to PyPI. `tsdhn` and `tsdhn-api` depend on the workspace packages
`tsunami` and `tsdhn-ttt`, so a wheel of either installs only from a checkout.
`tsdhn-ttt` depends on numpy and numba alone, so its wheel installs anywhere.

## Cut a release

1. Set the version in every package with `uv version <version> --project DIR`
   (the workspace root and each directory under `packages/`) and
   `npm pkg set version=<version>` in `apps/web` and `libs/api-client`. Run
   `uv lock` and `mise run gen:client`: the API reports its package version in
   the OpenAPI schema.
2. Make the first line of `.github/release-notes.md` read
   `tsdhn <version> is out.` The rest of the file is the release body.
3. Merge the change. The workflow runs on the pull request first (see
   [Dry run](#dry-run)).
4. Tag the merge commit and push the tag:

   ```sh
   git tag v<version>
   git push origin v<version>
   ```

The tag run fails at once if the tag differs from the package version or the
notes name another version.

## Dry run

A manual run (`workflow_dispatch`) runs the whole workflow without a tag. It
builds the same artifacts and checks every upload that has a dry-run mode. It
skips only the steps that publish and have none: the image promotion and the
GitHub release. Those steps name the tag ref in their `if:`.

A pull request always runs the cheap jobs. It runs the image jobs, the smoke
test and the promotion check only when it changes an image input, or the release
notes, which makes it a release pull request. The list of inputs is
`IMAGE_INPUTS` in [`changes.py`](../scripts/ci/changes.py). The
[CI table](testing.md#ci) shows which job runs on which change.

| Job                  | What the dry run proves                                    |
| -------------------- | ---------------------------------------------------------- |
| `changes`            | Which jobs this run needs.                                 |
| `build-sdist-wheels` | Every package builds. The notes match the package version. |
| `build-model-assets` | The model bundle builds.                                   |
| `build-app-images`   | The API and backup images build.                           |
| `compose-smoke`      | The candidate images start and pass the smoke test.        |
| `promote-images`     | Every candidate image exists in the registry.              |
| `release-notes`      | The notes file and the model bundle are present.           |

A push to master runs `changes`, the image jobs and `promote-images`.
`promote-images` tags the tested candidates `sha-<short commit>` and signs them
with cosign; the production host finds that tag and deploys the commit. A push
that changes only documentation runs none of them.

The image jobs push candidate images, tagged `candidate-<run id>`, because jobs
on other runners pull them. The tag has no attempt number: a rerun of the failed
jobs finds the images the first attempt pushed, and a full rerun overwrites
them. A pull request from a fork cannot push, so it builds no images, as if it
changed no image input.

## Image build cache

A build cache written on a pull request is visible to that branch alone. Other
branches read the default branch's cache. So only the image build of a push to
master writes it. Pull requests, manual runs and tag runs read the cache and do
not write it.
