import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.db.base import Base
from app.infrastructure.data import DataPlatformBase, data_platform_execution_options
from app.models import AuditLog, LoginSession, Role, User, UserRole

config = context.config
TEST_SCHEMA_TRANSLATION_ENV = "DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = (Base.metadata, DataPlatformBase.metadata)
_MODELS = (AuditLog, LoginSession, Role, User, UserRole)


def get_url() -> str:
    assert _MODELS
    database_url = os.environ.get("DATABASE_URL") or config.get_main_option("sqlalchemy.url")
    if not database_url:
        raise RuntimeError("Alembic 迁移缺少 DATABASE_URL 或 sqlalchemy.url 配置。")
    return database_url


def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_url()
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as raw_connection:
        connection = raw_connection
        if (
            raw_connection.dialect.name == "sqlite"
            and os.environ.get(TEST_SCHEMA_TRANSLATION_ENV) == "1"
        ):
            connection = raw_connection.execution_options(
                **data_platform_execution_options("sqlite", test_mode=True)
            )
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
