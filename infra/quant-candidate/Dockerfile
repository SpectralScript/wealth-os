# 固定多架构索引及 Python 补丁版本；平台子摘要见 environment.json。
FROM python:3.12.11-slim-bookworm@sha256:519591d6871b7bc437060736b9f7456b8731f1499a57e22e6c285135ae657bf7

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /candidate
COPY environment.json requirements.lock identity.json sample.py risk.json check.py Dockerfile ./
COPY wheels ./wheels
RUN python -m venv /candidate/.venv \
    && /candidate/.venv/bin/python -m pip install --no-index --no-compile --only-binary=:all: \
       --require-hashes --find-links=/candidate/wheels -r requirements.lock \
    && /candidate/.venv/bin/python -m pip uninstall -y pip \
    && mkdir -p storage/artifacts storage/work storage/logs \
    && chown -R 10001:10001 storage
USER 10001:10001
ENV HOME=/candidate/storage/work TMPDIR=/candidate/storage/work
ENTRYPOINT ["/candidate/.venv/bin/python", "-I", "-B", "/candidate/check.py", "--root", "/candidate"]
CMD ["--sample"]
