"""验证部署渲染后的角色身份与 PostgreSQL 备份目标。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ops"))

from release_preflight import ROLES, check_config  # noqa: E402


class ReleasePreflightTests(unittest.TestCase):
    def setUp(self):
        self.image = "registry.example/wealth-os-api@sha256:" + "a" * 64
        settings = {
            "APP_ENV": "staging",
            "APP_VERSION": "1.2.3",
            "DATABASE_URL": "postgresql+psycopg://wealth_os:test@postgres:5432/wealth_os",
            "REDIS_URL": "redis://redis:6379/0",
            "CELERY_RESEARCH_QUEUE": "research",
        }
        settings.update(
            WEALTH_QUANT_PRODUCTION_INVENTORY_STATUS="COMPLETE",
            WEALTH_QUANT_CUTOVER_AUTHORIZED="true",
            WEALTH_QUANT_CUTOVER_APPROVAL_REFERENCE="test-review",
            WEALTH_QUANT_CUTOVER_EVIDENCE_HASH="sha256:" + "b" * 64,
        )
        self.services = {
            name: {"image": self.image, "environment": settings.copy()}
            for name in ROLES
        }
        self.services["postgres"] = {
            "environment": {"POSTGRES_DB": "wealth_os", "POSTGRES_USER": "wealth_os"}
        }
        self.services["artifact-init"] = {"image": self.image}

    def check(self, image=None):
        check_config(
            {"services": self.services},
            "staging",
            "1.2.3",
            image or self.image,
            "wealth_os",
            "wealth_os",
        )

    def test_相同的镜像与部署配置通过(self):
        self.check()

    def test_拒绝可变标签和混合镜像(self):
        with self.assertRaisesRegex(ValueError, "完整仓库 digest"):
            self.check("registry.example/wealth-os-api:1.2.3")
        self.services["research-worker"]["image"] = self.image[:-1] + "e"
        with self.assertRaisesRegex(ValueError, "research-worker 镜像"):
            self.check()

    def test_拒绝版本队列和连接漂移(self):
        for role, field, value in (
            ("data-worker", "APP_VERSION", "0.0.1"),
            ("research-scheduler", "CELERY_RESEARCH_QUEUE", "other"),
            ("signal-worker", "CELERY_RESEARCH_QUEUE", "other"),
            ("data-scheduler", "REDIS_URL", "redis://redis:6379/1"),
        ):
            with self.subTest(role=role, field=field):
                env = self.services[role]["environment"]
                previous, env[field] = env[field], value
                with self.assertRaisesRegex(ValueError, role):
                    self.check()
                env[field] = previous

    def test_拒绝备份目标和应用数据库不同(self):
        for url in (
            "postgresql://wealth_os:test@other-host:5432/wealth_os",
            "postgresql://wealth_os:test@postgres:5432/wealth_os?host=other-host",
        ):
            for service in ROLES:
                self.services[service]["environment"]["DATABASE_URL"] = url
            with self.assertRaisesRegex(ValueError, "备份的 PostgreSQL 目标不一致"):
                self.check()

    def test_拒绝缺少切换准入证据(self):
        del self.services["api"]["environment"]["WEALTH_QUANT_CUTOVER_EVIDENCE_HASH"]
        with self.assertRaisesRegex(ValueError, "缺少盘点或切换准入证据"):
            self.check()

    def test_拒绝缺失或漂移的工作进程准入(self):
        for role in (
            "research-worker",
            "signal-worker",
            "research-scheduler",
            "data-worker",
            "data-scheduler",
        ):
            with self.subTest(role=role):
                env = self.services[role]["environment"]
                approval = env.pop("WEALTH_QUANT_CUTOVER_APPROVAL_REFERENCE")
                with self.assertRaisesRegex(
                    ValueError, f"{role} 与 API 的切换准入不一致"
                ):
                    self.check()
                env["WEALTH_QUANT_CUTOVER_APPROVAL_REFERENCE"] = approval

    def test_拒绝不同的制品初始化镜像(self):
        self.services["artifact-init"]["image"] = self.image[:-1] + "e"
        with self.assertRaisesRegex(ValueError, "制品初始化镜像"):
            self.check()
