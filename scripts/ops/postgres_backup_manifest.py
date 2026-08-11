#!/usr/bin/env python3
"""创建并校验 WealthOS PostgreSQL 备份 manifest 与恢复 receipt。"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
KIND = "wealth-os-postgres-backup"
FORMAT = "postgres-custom-v1"
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}")
SHA256 = re.compile(r"[0-9a-f]{64}")
RETENTION_CLASSES = {"migration-baseline", "daily", "weekly", "monthly", "legal-hold"}


def _load(path: Path) -> dict[str, Any]:
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"必须是普通、非符号链接文件：{path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("manifest 顶层必须是对象")
    return value


def _mapping(value: object, name: str) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{name} 必须是对象")
    return value


def _identifier(value: object, name: str) -> str:
    text = str(value)
    if not IDENTIFIER.fullmatch(text):
        raise ValueError(f"{name} 不是安全 PostgreSQL identifier：{text}")
    return text


def _positive_int(value: object, name: str, *, allow_zero: bool = False) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{name} 必须是整数")
    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f"{name} 必须为{'非负' if allow_zero else '正'}整数")
    return value


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_manifest(document: Mapping[str, object]) -> dict[str, object]:
    expected_top = {
        "schema_version",
        "kind",
        "created_at",
        "format",
        "backup_file",
        "sha256",
        "size_bytes",
        "source",
        "dump",
        "retention",
    }
    if set(document) != expected_top:
        raise ValueError("manifest 顶层字段集合不符合 v1 契约")
    if document.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("manifest schema_version 不受支持")
    if document.get("kind") != KIND or document.get("format") != FORMAT:
        raise ValueError("manifest kind/format 不受支持")
    created_at = str(document.get("created_at", ""))
    try:
        dt.datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise ValueError("manifest created_at 必须是 UTC 秒级时间") from exc
    backup_file = str(document.get("backup_file", ""))
    if Path(backup_file).name != backup_file or not backup_file.endswith(".dump"):
        raise ValueError("manifest backup_file 必须是当前目录内的 .dump 文件名")
    digest = str(document.get("sha256", ""))
    if not SHA256.fullmatch(digest):
        raise ValueError("manifest sha256 无效")
    size_bytes = _positive_int(document.get("size_bytes"), "size_bytes")

    source = _mapping(document.get("source"), "source")
    if set(source) != {
        "database",
        "user",
        "server_version_num",
        "server_major",
        "alembic_revision",
        "database_size_bytes",
        "table_count",
    }:
        raise ValueError("manifest source 字段集合不符合 v1 契约")
    database = _identifier(source.get("database"), "source.database")
    user = _identifier(source.get("user"), "source.user")
    server_version_num = _positive_int(
        source.get("server_version_num"), "source.server_version_num"
    )
    server_major = _positive_int(source.get("server_major"), "source.server_major")
    if server_major != server_version_num // 10000:
        raise ValueError("server_major 与 server_version_num 不一致")
    alembic_revision_raw = source.get("alembic_revision")
    if alembic_revision_raw is not None and (
        not isinstance(alembic_revision_raw, str)
        or not re.fullmatch(r"[A-Za-z0-9_]{1,128}", alembic_revision_raw)
    ):
        raise ValueError("source.alembic_revision 无效")
    database_size_bytes = _positive_int(
        source.get("database_size_bytes"), "source.database_size_bytes"
    )
    table_count = _positive_int(source.get("table_count"), "source.table_count", allow_zero=True)

    dump = _mapping(document.get("dump"), "dump")
    if set(dump) != {"toc_entry_count", "toc_sha256"}:
        raise ValueError("manifest dump 字段集合不符合 v1 契约")
    toc_entry_count = _positive_int(dump.get("toc_entry_count"), "dump.toc_entry_count")
    toc_sha256 = str(dump.get("toc_sha256", ""))
    if not SHA256.fullmatch(toc_sha256):
        raise ValueError("dump.toc_sha256 无效")

    retention = _mapping(document.get("retention"), "retention")
    if set(retention) != {"class", "deletion"}:
        raise ValueError("manifest retention 字段集合不符合 v1 契约")
    retention_class = str(retention.get("class", ""))
    if retention_class not in RETENTION_CLASSES:
        raise ValueError("retention.class 不受支持")
    if retention.get("deletion") != "external-explicit-only":
        raise ValueError("retention.deletion 必须为 external-explicit-only")

    return {
        "created_at": created_at,
        "backup_file": backup_file,
        "sha256": digest,
        "size_bytes": size_bytes,
        "source_database": database,
        "source_user": user,
        "source_server_version_num": server_version_num,
        "source_server_major": server_major,
        "source_alembic_revision": alembic_revision_raw or "",
        "source_database_size_bytes": database_size_bytes,
        "source_table_count": table_count,
        "toc_entry_count": toc_entry_count,
        "toc_sha256": toc_sha256,
        "retention_class": retention_class,
    }


def verify_files(manifest_path: Path, backup_override: Path | None) -> dict[str, object]:
    document = _load(manifest_path)
    normalized = validate_manifest(document)
    backup_path = backup_override or manifest_path.parent / str(normalized["backup_file"])
    if not backup_path.is_file() or backup_path.is_symlink():
        raise ValueError(f"备份必须是普通、非符号链接文件：{backup_path}")
    if backup_path.resolve().parent != manifest_path.resolve().parent:
        raise ValueError("备份文件必须与 manifest 位于同一目录")
    actual_size = backup_path.stat().st_size
    if actual_size != normalized["size_bytes"]:
        raise ValueError(
            f"备份大小不一致：manifest={normalized['size_bytes']} actual={actual_size}"
        )
    actual_digest = sha256_file(backup_path)
    if actual_digest != normalized["sha256"]:
        raise ValueError("备份 SHA-256 与 manifest 不一致")
    normalized["backup_path"] = str(backup_path.resolve())
    normalized["manifest_path"] = str(manifest_path.resolve())
    return normalized


def _write_exclusive(path: Path, document: Mapping[str, object]) -> None:
    if path.exists() or path.is_symlink():
        raise ValueError(f"拒绝覆盖已有文件：{path}")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def create_manifest(args: argparse.Namespace) -> None:
    backup_file: Path = args.backup_file
    if not backup_file.is_file() or backup_file.is_symlink() or backup_file.stat().st_size <= 0:
        raise ValueError("备份文件必须存在、非空且不是符号链接")
    toc_file: Path = args.toc_file
    if not toc_file.is_file() or toc_file.is_symlink() or toc_file.stat().st_size <= 0:
        raise ValueError("TOC 文件必须存在、非空且不是符号链接")
    backup_name = args.backup_name or backup_file.name
    document: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "kind": KIND,
        "created_at": args.created_at,
        "format": FORMAT,
        "backup_file": backup_name,
        "sha256": sha256_file(backup_file),
        "size_bytes": backup_file.stat().st_size,
        "source": {
            "database": args.database,
            "user": args.user,
            "server_version_num": args.server_version_num,
            "server_major": args.server_version_num // 10000,
            "alembic_revision": args.alembic_revision or None,
            "database_size_bytes": args.database_size_bytes,
            "table_count": args.table_count,
        },
        "dump": {
            "toc_entry_count": args.toc_entry_count,
            "toc_sha256": sha256_file(toc_file),
        },
        "retention": {
            "class": args.retention_class,
            "deletion": "external-explicit-only",
        },
    }
    validate_manifest(document)
    _write_exclusive(args.output, document)


def create_receipt(args: argparse.Namespace) -> None:
    manifest = verify_files(args.manifest, args.backup_file)
    document: dict[str, object] = {
        "schema_version": 1,
        "kind": "wealth-os-postgres-restore-receipt",
        "completed_at": args.completed_at,
        "manifest_file": args.manifest.name,
        "manifest_sha256": sha256_file(args.manifest),
        "backup_sha256": manifest["sha256"],
        "source_database": manifest["source_database"],
        "target_database": _identifier(args.target_database, "target_database"),
        "target_server_version_num": args.target_server_version_num,
        "verified_alembic_revision": args.alembic_revision or None,
        "verified_table_count": args.table_count,
        "status": "verified",
    }
    _write_exclusive(args.output, document)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    checksum = subparsers.add_parser("checksum")
    checksum.add_argument("path", type=Path)

    create = subparsers.add_parser("create")
    create.add_argument("--output", type=Path, required=True)
    create.add_argument("--backup-file", type=Path, required=True)
    create.add_argument("--backup-name")
    create.add_argument("--toc-file", type=Path, required=True)
    create.add_argument("--created-at", required=True)
    create.add_argument("--database", required=True)
    create.add_argument("--user", required=True)
    create.add_argument("--server-version-num", type=int, required=True)
    create.add_argument("--alembic-revision", default="")
    create.add_argument("--database-size-bytes", type=int, required=True)
    create.add_argument("--table-count", type=int, required=True)
    create.add_argument("--toc-entry-count", type=int, required=True)
    create.add_argument(
        "--retention-class", choices=sorted(RETENTION_CLASSES), required=True
    )

    verify = subparsers.add_parser("verify")
    verify.add_argument("--manifest", type=Path, required=True)
    verify.add_argument("--backup-file", type=Path)

    field = subparsers.add_parser("field")
    field.add_argument("--manifest", type=Path, required=True)
    field.add_argument("--backup-file", type=Path)
    field.add_argument("name")

    receipt = subparsers.add_parser("receipt")
    receipt.add_argument("--output", type=Path, required=True)
    receipt.add_argument("--manifest", type=Path, required=True)
    receipt.add_argument("--backup-file", type=Path)
    receipt.add_argument("--completed-at", required=True)
    receipt.add_argument("--target-database", required=True)
    receipt.add_argument("--target-server-version-num", type=int, required=True)
    receipt.add_argument("--alembic-revision", default="")
    receipt.add_argument("--table-count", type=int, required=True)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        if args.command == "checksum":
            print(sha256_file(args.path))
        elif args.command == "create":
            create_manifest(args)
            print(args.output)
        elif args.command == "verify":
            print(json.dumps(verify_files(args.manifest, args.backup_file), sort_keys=True))
        elif args.command == "field":
            document = verify_files(args.manifest, args.backup_file)
            if args.name not in document:
                raise ValueError(f"未知 manifest 字段：{args.name}")
            print(document[args.name])
        elif args.command == "receipt":
            create_receipt(args)
            print(args.output)
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
