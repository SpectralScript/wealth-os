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

WORKDIR /app/apps/api

FROM base AS development

ARG TARGETARCH

COPY infra/quant-development/pyproject.toml infra/quant-development/uv.lock /app/infra/quant-development/
COPY --from=wealth_quant pyproject.toml README.md /wealth-quant/
COPY --from=wealth_quant src /wealth-quant/src
ENV UV_PROJECT=/app/infra/quant-development \
    UV_PROJECT_ENVIRONMENT=/app/infra/quant-development/.venv

RUN case "${TARGETARCH:-amd64}" in \
      amd64) uv sync --frozen --dev --extra quant-sources-cn --extra quant-optimization --extra quant-qlib ;; \
      *) echo "目标 Linux 架构 ${TARGETARCH} 没有 pyqlib 0.9.7 wheel，安装核心开发依赖；Qlib 任务将由具备 WealthQuant qlib extra 的 Worker 执行。" \
        && uv sync --frozen --dev --extra quant-sources-cn --extra quant-optimization ;; \
    esac

RUN chown -R 10001:10001 /app/infra/quant-development/.venv

ENV UV_NO_SYNC=true
COPY apps/api /app/apps/api

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "/app/apps/api/app", "--reload-dir", "/wealth-quant/src"]

FROM base AS test

ARG TARGETARCH

COPY apps/api/pyproject.toml apps/api/uv.lock /app/apps/api/
COPY apps/api/vendor /app/apps/api/vendor
RUN case "${TARGETARCH:-amd64}" in \
      amd64) uv sync --frozen --dev --extra quant-sources-cn --extra quant-optimization --extra quant-qlib ;; \
      *) uv sync --frozen --dev --extra quant-sources-cn --extra quant-optimization ;; \
    esac

# API 测试会校验 Web 契约、工程基线和项目清单，因此测试镜像需要完整的
# 仓库构建上下文；.dockerignore 负责排除凭据、虚拟环境和构建产物。
COPY . /app

CMD ["uv", "run", "python", "-m", "pytest", "-q", "tests"]

FROM base AS production

COPY apps/api/pyproject.toml apps/api/uv.lock /app/apps/api/
COPY apps/api/vendor /app/apps/api/vendor
RUN uv sync --frozen --no-dev --extra quant-sources-cn --extra quant-optimization

COPY apps/api /app/apps/api

EXPOSE 8000

USER 10001:10001

CMD ["/app/apps/api/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
