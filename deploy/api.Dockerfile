# Compute API and worker image.
# The toolchain base provides GMT, and Intel Fortran for the parity tests.
#
# Build context is the repo root. Pass UV_VERSION as a build argument; the uv
# version is pinned in mise.toml, and `mise current uv` prints it.
ARG TOOLCHAIN_IMAGE=ghcr.io/totallynotdavid/tsdhn-toolchain:master
ARG UV_VERSION
FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

FROM ${TOOLCHAIN_IMAGE}

USER root
ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python

COPY --from=uv /uv /uvx /usr/local/bin/

WORKDIR /app

# Install dependencies before copying the remaining source.
COPY pyproject.toml uv.lock ./
COPY packages ./packages
RUN uv python install 3.14 \
 && uv sync --frozen --no-dev --package tsdhn-api

# TSDHN_MODEL_DIR points at this copied model tree at runtime.
# The pipeline uses Python plus GMT. The compiled Fortran binaries are used by
# parity tests, not by normal simulation runs.
COPY model ./model
RUN command -v gmt \
 && command -v gs

# Ghostscript is restricted to its allowed paths in the container. Keep its
# session files and simulation workspaces under /var/tmp.
RUN mkdir -p /var/tmp/jobs \
 && chown -R appuser:appuser /app /var/tmp/jobs

# The forecast model's Pacific bathymetry is a release asset, not a git file
# (docs/deploy.md, "Forecast bathymetry"). It comes after the chown so the
# 150 MB grid is not copied into a second layer; the worker only reads it.
ADD --checksum=sha256:1da9f43d10387b0bb6f9f24d23f6174750484ae706584252aab6a7b93d988025 \
    https://github.com/totallynotdavid/tsunami/releases/download/data-pacific-etopo-60s/pacific-etopo-60s.nc \
    /app/model/bathy/pacific-etopo-60s.nc

ENV TSDHN_HOST=0.0.0.0 \
    TSDHN_PORT=8000 \
    TSDHN_S3_ENDPOINT=storage:9000 \
    TSDHN_S3_ACCESS_KEY=tsdhn-local \
    TSDHN_S3_SECRET_KEY=tsdhn-local-secret \
    TSDHN_S3_BUCKET=tsdhn-results \
    TSDHN_MODEL_DIR=/app/model \
    TSDHN_JOBS_DIR=/var/tmp/jobs \
    HOME=/var/tmp

USER appuser

EXPOSE 8000
CMD ["uv", "run", "--no-dev", "tsdhn-api"]
