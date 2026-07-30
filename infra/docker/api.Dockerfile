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

ARG TARGETARCH

RUN case "${TARGETARCH:-amd64}" in \
      amd64) uv sync --frozen --dev --extra qlib-native ;; \
      *) echo "目标 Linux 架构 ${TARGETARCH} 没有 pyqlib 0.9.7 wheel，安装核心开发依赖并跳过可选 Qlib 冒烟。" \
        && uv sync --frozen --dev ;; \
    esac

COPY apps/api /app/apps/api

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

FROM development AS test

COPY apps/web /app/apps/web
COPY packages/wealth_quant_data /app/packages/wealth_quant_data
COPY docs/project/data-module-legacy-inventory.json /app/docs/project/data-module-legacy-inventory.json
COPY infra/prometheus /app/infra/prometheus
COPY infra/grafana /app/infra/grafana

ENV PYTHONPATH=/app/packages/wealth_quant_data/src

CMD ["uv", "run", "python", "-m", "pytest", "-q", "tests", "../../packages/wealth_quant_data/tests"]

FROM base AS production

RUN uv sync --frozen --no-dev

COPY apps/api /app/apps/api

EXPOSE 8000

USER 10001:10001

CMD ["/app/apps/api/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM production AS sandbox-gateway

USER 0:0

RUN apt-get update \
    && apt-get install --no-install-recommends -y docker-cli \
    && rm -rf /var/lib/apt/lists/*

CMD ["/app/apps/api/.venv/bin/uvicorn", "app.sandbox.gateway:app", "--host", "0.0.0.0", "--port", "8090"]

FROM base AS qlib-sandbox

ARG TARGETARCH

RUN case "${TARGETARCH:-amd64}" in \
      amd64) uv sync --frozen --no-dev --extra qlib-native ;; \
      *) echo "Qlib sandbox 仅支持具有 pyqlib 0.9.7 wheel 的 linux/amd64。" >&2; exit 1 ;; \
    esac

COPY apps/api /app/apps/api

USER 10001:10001

CMD ["/app/apps/api/.venv/bin/python", "-m", "app.sandbox.runner", "-", "-"]

FROM production AS ibkr-connector

EXPOSE 8091

CMD ["/app/apps/api/.venv/bin/uvicorn", "app.connectors.ibkr_agent:app", "--host", "0.0.0.0", "--port", "8091"]
