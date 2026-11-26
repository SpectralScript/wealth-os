"""验证核心证据覆盖、制品摘要和非开发交付闸口。"""

import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from verify_wealth_os_core_delivery import (  # noqa: E402
    RELEASE_CHECKS,
    digest,
    main,
    pending_release_checks,
    verify,
)


class CoreDeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / "docs/project"
        self.project.mkdir(parents=True)
        (self.project / "wealth-os-development-plan.md").write_text(
            "| OS-P01-S01 盘点 |\n| OS-P05-S01 模型 |\n| OS-P06-S03 连续模拟 |\n"
            "| OS-P08-S04 AI |\n| OS-P08-S07 发布 |\n| OS-P08-S08 交付 |\n"
        )
        self.sample = self.project / "sample.txt"
        self.sample.write_text("固定样本\n")
        self.release = self.project / "release.json"
        self.release_evidence = {
            "round": "OS-P08-S07",
            "wealth_quant": {"release_admitted": False},
            "blockers": [{"id": "G01"}],
            "evidence_files": {self.sample.name: digest(self.sample)},
        }
        self.release.write_text(json.dumps(self.release_evidence))
        self.record = {
            "schema_version": "wealth-os.core-delivery/v1",
            "round": "OS-P08-S08",
            "release_admitted": False,
            "evidence_files": {self.sample.name: digest(self.sample)},
            "core_rounds": [
                {
                    "round": "OS-P01-S01",
                    "path": self.sample.name,
                    "sha256": digest(self.sample),
                    "verified_files": 0,
                },
                {
                    "round": "OS-P08-S07",
                    "path": self.release.name,
                    "sha256": digest(self.release),
                    "verified_files": 1,
                },
            ],
        }

    def test_可核对源码证据且保留发布阻断(self):
        self.assertEqual(verify(self.root, self.record), (2, 1, False))

    def test_拒绝缺项和把扩展证据充作核心轮次(self):
        self.record["core_rounds"][0]["round"] = "OS-P08-S04"
        with self.assertRaisesRegex(ValueError, "核心轮次覆盖"):
            verify(self.root, self.record)

    def test_拒绝已替换的成员文件(self):
        self.sample.write_text("替换后的样本\n")
        self.record["core_rounds"][0]["sha256"] = digest(self.sample)
        with self.assertRaisesRegex(ValueError, "摘要不一致"):
            verify(self.root, self.record)

    def test_拒绝用源码验收覆盖非开发阻断(self):
        self.record["release_admitted"] = True
        with self.assertRaisesRegex(ValueError, "发布状态.*不一致"):
            verify(self.root, self.record)

    def test_由前置证据确认非开发准入(self):
        self.release_evidence["wealth_quant"]["release_admitted"] = True
        self.release_evidence["blockers"] = []
        self.release.write_text(json.dumps(self.release_evidence))
        self.record["core_rounds"][1]["sha256"] = digest(self.release)
        self.record["release_admitted"] = True
        self.assertEqual(verify(self.root, self.record), (2, 1, True))
        self.record["verification"] = {key: "passed" for key in RELEASE_CHECKS}
        self.assertEqual(
            pending_release_checks(self.root, self.record),
            list(RELEASE_CHECKS.values()),
        )

        manifest = self.project / "wealth-os-core-delivery-evidence.json"
        manifest.write_text(json.dumps(self.record))
        with (
            patch("verify_wealth_os_core_delivery.ROOT", self.root),
            patch.object(sys, "argv", ["core-delivery", "--require-release"]),
            redirect_stdout(StringIO()),
        ):
            self.assertEqual(main(), 1)
            self.add_release_checks()
            manifest.write_text(json.dumps(self.record))
            self.assertEqual(main(), 0)

    def add_release_checks(self):
        result = self.project / "staging-results.json"
        result.write_text('{"environment": "staging"}\n')
        checks = {
            key: {"status": "passed", "path": result.name, "sha256": digest(result)}
            for key in RELEASE_CHECKS
        }
        self.record["release_verification"] = {
            "s07_manifest_sha256": digest(self.release),
            "checks": checks,
        }
        return result, checks

    def test_要求同一候选的全部非开发复验(self):
        _, checks = self.add_release_checks()
        self.assertEqual(pending_release_checks(self.root, self.record), [])
        del checks["chrome"]
        self.assertEqual(
            pending_release_checks(self.root, self.record), ["Chrome 复验"]
        )
        self.record["core_rounds"][1]["sha256"] = "a" * 64
        self.assertEqual(
            pending_release_checks(self.root, self.record),
            list(RELEASE_CHECKS.values()),
        )

    def test_拒绝复用源码证据和被替换的非开发证据(self):
        _, checks = self.add_release_checks()
        checks["api"] = {
            "status": "passed",
            "path": self.sample.name,
            "sha256": digest(self.sample),
        }
        with self.assertRaisesRegex(ValueError, "引用了 S08 源码验收证据"):
            pending_release_checks(self.root, self.record)

        result, _ = self.add_release_checks()
        result.write_text('{"environment": "development"}\n')
        with self.assertRaisesRegex(ValueError, "摘要不一致"):
            pending_release_checks(self.root, self.record)
