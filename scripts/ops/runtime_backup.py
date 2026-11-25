#!/usr/bin/env python3
"""在停写窗口内打包本地运行时，并向独立环境恢复数据库与文件。"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from postgres_backup_manifest import sha256_file, verify_files

SCRIPT_DIR = Path(__file__).resolve().parent
SCHEMA = "wealth-os.runtime-backup/v1"
MANIFEST = "runtime-backup.json"
PG_DUMP = Path("postgres/runtime.dump")
PG_MANIFEST = Path("postgres/runtime.dump.manifest.json")
STORES = {
    "quant": "WEALTH_QUANT_RUNTIME_ROOT",
    "results": "PROGRAM_RUN_RESULT_ROOT",
    "artifacts": "ARTIFACT_LOCAL_ROOT",
    "packages": "STRATEGY_PACKAGE_ROOT",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical_path(path: Path) -> Path:
    if not path.is_absolute() or path != path.resolve() or path == Path("/"):
        raise ValueError(f"请使用没有符号链接的规范绝对路径：{path}")
    return path


def require_disjoint(paths: list[Path]) -> None:
    for index, path in enumerate(paths):
        if any(
            path.is_relative_to(other) or other.is_relative_to(path)
            for other in paths[:index]
        ):
            raise ValueError("备份、恢复目标及各受管目录必须彼此独立。")


def index_tree(root: Path) -> dict[str, dict[str, Any]]:
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"受管目录不存在或类型无效：{root.name}")
    items = {}
    for path in (root, *sorted(root.rglob("*"))):
        relative = path.relative_to(root).as_posix()
        info = path.lstat()
        mode = stat.S_IMODE(info.st_mode)
        if mode & 0o7000:
            raise ValueError(f"受管目录含特殊权限：{relative}")
        if stat.S_ISDIR(info.st_mode):
            items[relative] = {"mode": mode}
        elif stat.S_ISREG(info.st_mode):
            items[relative] = {
                "mode": mode,
                "bytes": info.st_size,
                "sha256": sha256_file(path),
            }
        else:
            raise ValueError(f"受管目录含符号链接或特殊文件：{relative}")
    return items


def source_stores() -> dict[str, Path]:
    stores = {}
    for name, key in STORES.items():
        if not os.environ.get(key):
            raise ValueError(f"请显式指定 {key}。")
        stores[name] = canonical_path(Path(os.environ[key]))
    return stores


def require_local_artifacts() -> None:
    if os.environ.get("ARTIFACT_STORAGE_BACKEND", "local") != "local":
        raise ValueError("联合备份与恢复仅支持本地制品存储。")


def assert_quiesced(container: str, database: str, user: str) -> None:
    query = """SELECT
        (SELECT count(*) FROM pg_stat_activity
         WHERE datname = current_database() AND pid <> pg_backend_pid()
           AND backend_type = 'client backend'),
        (SELECT count(*) FROM program_runs WHERE status IN ('QUEUED', 'RUNNING'))"""
    state = subprocess.check_output(
        [
            "docker",
            "exec",
            container,
            "psql",
            "-XAt",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            user,
            "-d",
            database,
            "-c",
            query,
        ],
        text=True,
    ).strip()
    if state != "0|0":
        raise ValueError("源库仍有客户端连接或未终结运行，请完成停写与排空后再备份。")


def postgres(command: str, args: argparse.Namespace, **overrides: str) -> None:
    subprocess.run(
        ["bash", str(SCRIPT_DIR / f"{command}_postgres.sh")],
        env={
            **os.environ,
            "DRY_RUN": "0",
            "POSTGRES_CONTAINER": args.postgres_container,
            "POSTGRES_DB": args.database,
            "POSTGRES_USER": args.user,
            **overrides,
        },
        check=True,
    )


def write_json(path: Path, value: dict[str, Any]) -> None:
    with path.open("x", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2)
        file.write("\n")


def capture(args: argparse.Namespace) -> None:
    require_local_artifacts()
    bundle = canonical_path(args.bundle)
    stores = source_stores()
    require_disjoint([bundle, *stores.values()])
    if not args.quiesced:
        raise ValueError("请在暂停所有写入者后指定 --quiesced。")
    assert_quiesced(args.postgres_container, args.database, args.user)
    started = utc_now()
    original = {name: index_tree(path) for name, path in stores.items()}
    bundle.mkdir(mode=0o700)
    try:
        for name, path in stores.items():
            shutil.copytree(path, bundle / "stores" / name, symlinks=True)
        postgres(
            "backup",
            args,
            BACKUP_ROOT=str(bundle),
            BACKUP_FILE=str(bundle / PG_DUMP),
            BACKUP_MANIFEST=str(bundle / PG_MANIFEST),
            CREATED_AT=started,
        )
        for name, path in stores.items():
            if (
                index_tree(path) != original[name]
                or index_tree(bundle / "stores" / name) != original[name]
            ):
                raise ValueError(f"停写窗口内目录发生变化：{name}")
        assert_quiesced(args.postgres_container, args.database, args.user)
        marker = bundle / ".runtime-backup.partial"
        write_json(
            marker,
            {
                "schema_version": SCHEMA,
                "execution_environment_id": args.execution_environment_id,
                "quiesced_from": started,
                "backup_finished_at": utc_now(),
                "in_flight_program_runs": 0,
                "stores": original,
                "postgres": index_tree(bundle / "postgres"),
            },
        )
        marker.rename(bundle / MANIFEST)
    except BaseException:
        shutil.rmtree(bundle)
        raise
    print(f"联合备份已封存：{bundle}")


def verify_bundle(bundle: Path, environment_id: str) -> dict[str, Any]:
    marker = bundle / MANIFEST
    if not marker.is_file() or marker.is_symlink():
        raise ValueError("联合备份缺少完成清单。")
    if {item.name for item in bundle.iterdir()} != {"stores", "postgres", MANIFEST}:
        raise ValueError("联合备份目录包含缺失或额外内容。")
    manifest = json.loads(marker.read_text(encoding="utf-8"))
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != SCHEMA
        or manifest.get("in_flight_program_runs") != 0
    ):
        raise ValueError("联合备份清单版本或运行状态无效。")
    if manifest["execution_environment_id"] != environment_id:
        raise ValueError("联合备份的量化运行环境与目标不一致。")
    stores = bundle / "stores"
    index = manifest.get("stores")
    if (
        not isinstance(index, dict)
        or set(index) != set(STORES)
        or stores.is_symlink()
        or {path.name for path in stores.iterdir()} != set(STORES)
    ):
        raise ValueError("联合备份的受管目录集合不匹配。")
    for name in STORES:
        if index_tree(stores / name) != index[name]:
            raise ValueError(f"受管目录完整性校验失败：{name}")
    if index_tree(bundle / "postgres") != manifest["postgres"]:
        raise ValueError("PostgreSQL 备份完整性校验失败。")
    verify_files(bundle / PG_MANIFEST, bundle / PG_DUMP)
    return manifest


def restore(args: argparse.Namespace) -> None:
    require_local_artifacts()
    bundle = canonical_path(args.bundle)
    target = canonical_path(args.target_root)
    require_disjoint([bundle, target])
    if os.environ.get("CONFIRM_RESTORE") != f"restore:{args.database}":
        raise ValueError("恢复需要 CONFIRM_RESTORE=restore:<目标数据库>。")
    manifest = verify_bundle(bundle, args.execution_environment_id)
    target.mkdir(mode=0o700)
    try:
        for name in STORES:
            path = target / name
            shutil.copytree(bundle / "stores" / name, path, symlinks=True)
            if index_tree(path) != manifest["stores"][name]:
                raise ValueError(f"恢复目录完整性校验失败：{name}")
        postgres(
            "restore",
            args,
            BACKUP_MANIFEST=str(bundle / PG_MANIFEST),
            BACKUP_FILE=str(bundle / PG_DUMP),
            RESTORE_RECEIPT=str(target / "postgres-restore.json"),
            ALLOW_POSTGRES_MAJOR_UPGRADE="0",
        )
    except BaseException:
        # PostgreSQL 脚本负责回收它创建的失败目标。
        shutil.rmtree(target)
        raise
    write_json(
        target / "runtime-restore.json",
        {
            "schema_version": SCHEMA,
            "bundle_manifest_sha256": sha256_file(bundle / MANIFEST),
            "execution_environment_id": args.execution_environment_id,
            "database": args.database,
            "finished_at": utc_now(),
            "status": "restored_awaiting_application_checks",
        },
    )
    print(f"数据库和受管目录已恢复，待应用回读验真：{target}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("capture", "restore"):
        command = actions.add_parser(action)
        command.add_argument("--bundle", type=Path, required=True)
        command.add_argument("--execution-environment-id", required=True)
        command.add_argument("--postgres-container", required=True)
        command.add_argument("--database", required=True)
        command.add_argument("--user", default="wealth_os")
        if action == "capture":
            command.add_argument("--quiesced", action="store_true")
        else:
            command.add_argument("--target-root", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", args.execution_environment_id):
        parser.error("量化运行环境需使用已核验的 SHA-256 身份。")
    if any(
        not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", value)
        for value in (args.database, args.user)
    ):
        parser.error("数据库和用户须为 PostgreSQL identifier。")
    try:
        (capture if args.action == "capture" else restore)(args)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"错误：{error}\n")


if __name__ == "__main__":
    main()
