FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BLIS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMBA_CACHE_DIR=/tmp/numba-cache \
    NUMBA_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    VECLIB_MAXIMUM_THREADS=1 \
    UV_LINK_MODE=copy

WORKDIR /app

RUN pip install --no-cache-dir uv \
    && groupadd --gid 10001 app \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin app

COPY apps/api/pyproject.toml apps/api/uv.lock /app/apps/api/
WORKDIR /app/apps/api

FROM base AS development

RUN uv sync --frozen --dev --extra qlib-native

COPY apps/api /app/apps/api

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

FROM development AS test

CMD ["uv", "run", "pytest", "-q"]

FROM base AS production

RUN uv sync --frozen --no-dev

COPY apps/api /app/apps/api

EXPOSE 8000

USER 10001:10001

CMD ["uv", "run", "--no-dev", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM production AS sandbox-gateway

USER 0:0

RUN apt-get update \
    && apt-get install --no-install-recommends -y docker-cli \
    && rm -rf /var/lib/apt/lists/*

CMD ["/app/apps/api/.venv/bin/uvicorn", "app.sandbox.gateway:app", "--host", "0.0.0.0", "--port", "8090"]

FROM base AS qlib-sandbox

RUN uv sync --frozen --no-dev --extra qlib-native

COPY apps/api /app/apps/api

USER 10001:10001

CMD ["/app/apps/api/.venv/bin/python", "-m", "app.sandbox.runner", "-", "-"]

FROM production AS ibkr-connector

EXPOSE 8091

CMD ["uv", "run", "--no-dev", "uvicorn", "app.connectors.ibkr_agent:app", "--host", "0.0.0.0", "--port", "8091"]
