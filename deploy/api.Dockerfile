# check=skip=InvalidDefaultArgInFrom
# Compute API and worker image.
# The pipeline is Python plus the tidemap wheel, so the image needs no system
# scientific packages. curl serves the compose healthcheck.
#
# Build context is the repo root. Pass UV_VERSION as a build argument; the uv
# version is pinned in mise.toml, and `mise current uv` prints it. UV_VERSION
# has no default so the pin has one source; the check directive above skips
# the lint that asks for one.
ARG UV_VERSION
FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

FROM ubuntu:26.04 AS base

# UV_FROZEN keeps `uv run` on the lock, so the runtime never resolves the git
# dependency (rqueue) and needs no git.
ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_FROZEN=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python

COPY --from=uv /uv /uvx /usr/local/bin/

# git fetches rqueue during the sync and stays out of the runtime image.
FROM base AS build

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates git \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages ./packages
RUN uv python install 3.14 \
 && uv sync --no-dev --package tsdhn-api \
 && uv run --no-dev tidemap --version

FROM base

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*

RUN groupadd -r appuser \
 && useradd --no-log-init -r -g appuser -m -d /app -s /bin/bash -c "application-user" appuser

WORKDIR /app
COPY --from=build /opt/uv-python /opt/uv-python
COPY --from=build /app /app

# TSDHN_MODEL_DIR points at this copied model tree at runtime.
COPY model ./model
RUN mkdir -p /var/tmp/jobs \
 && chown -R appuser:appuser /app /var/tmp/jobs

# The forecast model's Pacific bathymetry is a release asset, not a git file
# (docs/deploy.md, "Forecast bathymetry"). It comes after the chown so the
# 150 MB grid is not copied into a second layer; the worker only reads it.
ADD --checksum=sha256:1da9f43d10387b0bb6f9f24d23f6174750484ae706584252aab6a7b93d988025 \
    https://github.com/totallynotdavid/tsunami/releases/download/data-pacific-etopo-60s/pacific-etopo-60s.nc \
    /app/model/bathy/pacific-etopo-60s.nc

# The compose files set the object store and its credentials.
ENV TSDHN_HOST=0.0.0.0 \
    TSDHN_PORT=8000 \
    TSDHN_MODEL_DIR=/app/model \
    TSDHN_JOBS_DIR=/var/tmp/jobs

USER appuser

EXPOSE 8000
CMD ["uv", "run", "--no-dev", "tsdhn-api"]
