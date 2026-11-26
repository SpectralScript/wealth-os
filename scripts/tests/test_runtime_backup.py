"""联合备份的清单、停写与独立目标边界。"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ops"))

import runtime_backup as ops  # noqa: E402


class RuntimeBackupTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(
            self.stack.enter_context(tempfile.TemporaryDirectory())
        ).resolve()
        self.bundle = self.root / "bundle"
        self.target = self.root / "target"
        self.inputs = {}
        for name in ops.STORES:
            directory = self.root / name
            directory.mkdir(mode=0o700)
            self.inputs[name] = directory / "payload"
            self.inputs[name].write_bytes(name.encode())
        self.stack.enter_context(
            patch.dict(
                os.environ,
                {
                    **{key: str(self.root / name) for name, key in ops.STORES.items()},
                    "CONFIRM_RESTORE": "restore:restore_test",
                    "ARTIFACT_STORAGE_BACKEND": "local",
                },
            )
        )
        self.args = argparse.Namespace(
            bundle=self.bundle,
            target_root=self.target,
            execution_environment_id="sha256:" + "a" * 64,
            postgres_container="postgres_test",
            user="wealth_os",
            database="restore_test",
            quiesced=True,
        )
        self.quiesced = self.stack.enter_context(patch.object(ops, "assert_quiesced"))
        self.verify_pg = self.stack.enter_context(patch.object(ops, "verify_files"))
        self.pg = self.stack.enter_context(
            patch.object(ops, "postgres", side_effect=self.fake_pg)
        )

    def fake_pg(self, command, args, **paths):
        if command == "backup":
            for key in ("BACKUP_FILE", "BACKUP_MANIFEST"):
                path = Path(paths[key])
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b"stage-test")
        else:
            Path(paths["RESTORE_RECEIPT"]).write_text('{"status":"verified"}')

    def test_清单包含全部目录且恢复后保留内容与权限(self):
        ops.capture(self.args)
        self.assertEqual(self.quiesced.call_count, 2)
        ops.restore(self.args)
        self.verify_pg.assert_called_once_with(
            self.bundle / ops.PG_MANIFEST, self.bundle / ops.PG_DUMP
        )
        self.assertEqual(
            [call.args[0] for call in self.pg.call_args_list], ["backup", "restore"]
        )
        for name, path in self.inputs.items():
            self.assertEqual(
                ops.index_tree(path.parent), ops.index_tree(self.target / name)
            )
        receipt = json.loads((self.target / "runtime-restore.json").read_text())
        self.assertEqual(receipt["status"], "restored_awaiting_application_checks")

    def test_停写或受管目录检查失败时不调用数据库备份(self):
        self.args.quiesced = False
        with self.assertRaisesRegex(ValueError, "暂停所有写入者"):
            ops.capture(self.args)
        self.args.quiesced = True
        (self.root / "quant" / "linked").symlink_to(self.inputs["artifacts"])
        with self.assertRaisesRegex(ValueError, "符号链接"):
            ops.capture(self.args)
        self.pg.assert_not_called()
        self.assertFalse(self.bundle.exists())

    def test_停写窗口内变更会拒绝封存(self):
        def mutate(command, args, **paths):
            self.fake_pg(command, args, **paths)
            self.inputs["quant"].write_bytes(b"changed")

        self.pg.side_effect = mutate
        with self.assertRaisesRegex(ValueError, "停写窗口内目录发生变化"):
            ops.capture(self.args)
        self.assertFalse(self.bundle.exists())
        self.assertEqual(self.inputs["quant"].read_bytes(), b"changed")

    def test_损坏内容或运行环境不匹配时不创建恢复目标(self):
        ops.capture(self.args)
        self.pg.reset_mock()
        original = self.args.execution_environment_id
        self.args.execution_environment_id = "sha256:" + "b" * 64
        with self.assertRaisesRegex(ValueError, "运行环境"):
            ops.restore(self.args)
        self.args.execution_environment_id = original
        (self.bundle / "stores" / "results" / "payload").write_bytes(b"damaged")
        with self.assertRaisesRegex(ValueError, "完整性校验失败"):
            ops.restore(self.args)
        self.assertFalse(self.target.exists())
        self.pg.assert_not_called()

    def test_远程制品存储不进入本地联合备份或恢复(self):
        with patch.dict(os.environ, {"ARTIFACT_STORAGE_BACKEND": "s3"}):
            for action in (ops.capture, ops.restore):
                with self.assertRaisesRegex(ValueError, "仅支持本地制品存储"):
                    action(self.args)
        self.assertFalse(self.bundle.exists())
        self.assertFalse(self.target.exists())
        self.pg.assert_not_called()

    def test_恢复失败时只清理新目录并拒绝覆盖已存在目标(self):
        ops.capture(self.args)
        self.pg.side_effect = subprocess.CalledProcessError(1, "test")
        with self.assertRaises(subprocess.CalledProcessError):
            ops.restore(self.args)
        self.assertFalse(self.target.exists())
        self.assertTrue((self.bundle / ops.MANIFEST).is_file())
        self.target.mkdir()
        marker = self.target / "keep"
        marker.write_text("existing")
        with self.assertRaises(FileExistsError):
            ops.restore(self.args)
        self.assertEqual(marker.read_text(), "existing")
