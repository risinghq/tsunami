FROM ghcr.io/astral-sh/uv:0.13.17 AS uv

FROM ubuntu:26.04 AS base

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONUNBUFFERED=1

FROM base AS build

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /usr/local/bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages ./packages
RUN uv python install 3.14 \
 && uv sync --frozen --no-dev --no-editable --package tsdhn-api \
 && .venv/bin/tidemap --version

FROM base

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*

RUN groupadd -r appuser \
 && useradd --no-log-init -r -g appuser -m -d /app -s /bin/bash -c "application-user" appuser \
 && install -d -o appuser -g appuser /var/tmp/jobs /var/lib/tsdhn

WORKDIR /app
COPY --from=build /opt/uv-python /opt/uv-python
COPY --from=build --chown=appuser:appuser /app/.venv /app/.venv
COPY --chown=appuser:appuser model ./model
ADD --chmod=444 --checksum=sha256:1da9f43d10387b0bb6f9f24d23f6174750484ae706584252aab6a7b93d988025 \
    https://github.com/risinghq/tsunami/releases/download/data-pacific-etopo-60s/pacific-etopo-60s.nc \
    /app/model/bathy/pacific-etopo-60s.nc

# The release build passes the commit; a local build leaves it empty and the
# worker sends no revision.
ARG TSDHN_REVISION=
ENV PATH=/app/.venv/bin:$PATH \
    TSDHN_MODEL_DIR=/app/model \
    TSDHN_JOBS_DIR=/var/tmp/jobs \
    TSDHN_REVISION=$TSDHN_REVISION

USER appuser

CMD ["tsdhn-worker"]
