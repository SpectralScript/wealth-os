"""数据平台独立数据库 schema 与 SQLAlchemy metadata 约定。"""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

DATA_PLATFORM_SCHEMA: Final = "data_platform"

DATA_PLATFORM_NAMING_CONVENTION = MappingProxyType(
    {
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)


class DataPlatformDatabaseConfigurationError(ValueError):
    """数据平台数据库方言或 schema 映射不符合部署约束。"""


class DataPlatformBase(DeclarativeBase):
    """所有目标 ORM 的唯一 declarative base。"""

    metadata = MetaData(
        schema=DATA_PLATFORM_SCHEMA,
        naming_convention=dict(DATA_PLATFORM_NAMING_CONVENTION),
    )


def data_platform_execution_options(
    dialect_name: str,
    *,
    test_mode: bool = False,
) -> dict[str, object]:
    """返回连接级 schema 选项；生产只接受 PostgreSQL。"""

    normalized = dialect_name.strip().lower()
    if normalized == "postgresql":
        return {}
    if normalized == "sqlite":
        if not test_mode:
            raise DataPlatformDatabaseConfigurationError(
                "SQLite 只能用于测试，生产不得把 data_platform 降级到默认 schema。"
            )
        return {
            "schema_translate_map": {
                DATA_PLATFORM_SCHEMA: None,
            }
        }
    raise DataPlatformDatabaseConfigurationError(
        f"数据平台不支持数据库方言：{dialect_name or '<empty>'}。"
    )
