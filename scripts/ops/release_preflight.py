#!/usr/bin/env python3
"""核对实际解析的部署配置，输出可安全记录的镜像与角色身份。"""

from __future__ import annotations

import json
import re
import sys
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit

ROLES = (
    "api",
    "research-worker",
    "signal-worker",
    "research-scheduler",
    "data-worker",
    "data-scheduler",
)
SHARED_KEYS = ("APP_ENV", "APP_VERSION", "DATABASE_URL", "REDIS_URL")
ADMISSION_KEYS = (
    "WEALTH_QUANT_PRODUCTION_INVENTORY_STATUS",
    "WEALTH_QUANT_CUTOVER_AUTHORIZED",
    "WEALTH_QUANT_CUTOVER_APPROVAL_REFERENCE",
    "WEALTH_QUANT_CUTOVER_EVIDENCE_HASH",
)


def require_digest(image: str) -> None:
    if re.fullmatch(r"[^\s@]+@sha256:[0-9a-f]{64}", image) is None:
        raise ValueError("API_IMAGE 必须固定到完整仓库 digest。")


def check_config(
    config: dict[str, Any],
    environment: str,
    version: str,
    image: str,
    database: str,
    user: str,
) -> None:
    require_digest(image)
    services = config["services"]
    api = services["api"]["environment"]
    if api.get("APP_ENV") != environment or api.get("APP_VERSION") != version:
        raise ValueError("解析后的 API 环境或版本与部署输入不一致。")
    postgres = services["postgres"]["environment"]
    url = urlsplit(api.get("DATABASE_URL", ""))
    location_overrides = {
        "host",
        "hostaddr",
        "port",
        "user",
        "dbname",
        "database",
        "service",
    }
    if (
        url.scheme not in {"postgresql", "postgresql+psycopg"}
        or url.hostname != "postgres"
        or url.port not in {None, 5432}
        or unquote(url.username or "") != user
        or unquote(url.path) != f"/{database}"
        or any(key.lower() in location_overrides for key, _ in parse_qsl(url.query))
        or postgres.get("POSTGRES_DB") != database
        or postgres.get("POSTGRES_USER") != user
    ):
        raise ValueError("应用与备份的 PostgreSQL 目标不一致。")
    if (
        api.get("WEALTH_QUANT_PRODUCTION_INVENTORY_STATUS") != "COMPLETE"
        or api.get("WEALTH_QUANT_CUTOVER_AUTHORIZED") != "true"
        or not api.get("WEALTH_QUANT_CUTOVER_APPROVAL_REFERENCE", "").strip()
        or not re.fullmatch(
            r"sha256:[0-9a-f]{64}", api.get("WEALTH_QUANT_CUTOVER_EVIDENCE_HASH", "")
        )
    ):
        raise ValueError("部署环境缺少盘点或切换准入证据。")
    if services["artifact-init"].get("image") != image:
        raise ValueError("制品初始化镜像与固定 API_IMAGE 不一致。")
    for name in ROLES:
        service = services[name]
        settings = service["environment"]
        if service.get("image") != image:
            raise ValueError(f"{name} 镜像与固定 API_IMAGE 不一致。")
        if any(
            not api.get(key) or settings.get(key) != api[key] for key in SHARED_KEYS
        ):
            raise ValueError(f"{name} 与 API 的环境、版本或连接配置不一致。")
        if any(settings.get(key) != api[key] for key in ADMISSION_KEYS):
            raise ValueError(f"{name} 与 API 的切换准入不一致。")
    for name in ("research-worker", "signal-worker", "research-scheduler"):
        if services[name]["environment"].get("CELERY_RESEARCH_QUEUE") != api.get(
            "CELERY_RESEARCH_QUEUE"
        ):
            raise ValueError(f"{name} 与 API 的研究队列不一致。")


def main() -> int:
    try:
        environment, version, image, database, user = sys.argv[1:]
        check_config(json.load(sys.stdin), environment, version, image, database, user)
    except (ValueError, KeyError, TypeError, AttributeError):
        print(
            "部署配置预检未通过，请核对镜像 digest、角色、版本及连接配置。",
            file=sys.stderr,
        )
        return 1
    print(f"部署配置预检通过：{environment} {version} {image}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
