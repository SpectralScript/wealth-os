import os
import sys
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import make_url

API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))

@pytest.fixture(autouse=True)
def _isolate_postgresql_contract_test(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
):
    """每个显式 PostgreSQL 契约测试使用独立数据库，避免不可逆迁移和 fixture 串扰。"""

    database_url = os.environ.get("DATABASE_URL", "")
    if (
        not request.node.name.startswith("test_postgresql_")
        or os.environ.get("APP_ENV") != "test"
        or not database_url.startswith("postgresql")
    ):
        yield
        return

    base_url = make_url(database_url)
    database_name = f"wq_contract_{uuid4().hex}"
    admin_engine = sa.create_engine(
        base_url.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
    )
    with admin_engine.connect() as connection:
        connection.execute(sa.text(f'CREATE DATABASE "{database_name}"'))
    isolated_url = base_url.set(database=database_name).render_as_string(
        hide_password=False
    )
    monkeypatch.setenv("DATABASE_URL", isolated_url)
    try:
        yield
    finally:
        with admin_engine.connect() as connection:
            connection.execute(
                sa.text(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
            )
        admin_engine.dispose()
