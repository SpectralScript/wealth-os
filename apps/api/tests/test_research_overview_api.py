import re
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app

REPO_ROOT = Path(__file__).resolve().parents[3]


@contextmanager
def build_api_client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    def override_get_db() -> Generator[Session, None, None]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def register_user(client: TestClient) -> dict[str, object]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "research-overview@example.com",
            "password": "SecurePass123!",
            "display_name": "研究概览用户",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict[str, object]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_research_overview_requires_authentication() -> None:
    with build_api_client() as client:
        response = client.get("/api/v1/research/overview")

    assert response.status_code == 401


def test_research_data_context_requires_authentication() -> None:
    with build_api_client() as client:
        response = client.get("/api/v1/research/data-context")

    assert response.status_code == 401


def test_research_data_context_returns_bounded_empty_evidence() -> None:
    with build_api_client() as client:
        tokens = register_user(client)
        response = client.get(
            "/api/v1/research/data-context",
            headers=auth_headers(tokens),
            params={
                "symbol": "600000.SH",
                "as_of": "2026-06-15T12:00:00+08:00",
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["symbol"] == "600000.SH"
    assert payload["macro_records"] == []
    assert payload["money_flow_records"] == []
    assert payload["open_quality_issue_count"] == 0
    assert payload["findings"] == [
        "宏观指标与资金流尚未注册为目标数据平台的正式 DataAsset；"
        "为避免读取旧通用记录，本接口不会返回兼容数据。",
    ]


def test_research_overview_returns_one_bounded_initial_projection() -> None:
    with build_api_client() as client:
        tokens = register_user(client)
        response = client.get(
            "/api/v1/research/overview",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {
        "projection_version",
        "cache_key",
        "as_of",
        "markets",
        "instruments",
        "watchlists",
        "news_articles",
        "strategies",
        "signals",
        "strategy_runs",
        "backtests",
        "findings",
    }
    assert payload["projection_version"] == "v1"
    assert payload["cache_key"].startswith("research-overview:v1:")
    assert payload["instruments"] == {
        "items": [],
        "total": 0,
        "limit": 8,
        "offset": 0,
        "has_next": False,
    }
    assert payload["findings"] == []


def test_research_overview_types_match_openapi_response_fields() -> None:
    schema = app.openapi()
    schemas = schema["components"]["schemas"]
    type_source = (
        REPO_ROOT / "apps" / "web" / "src" / "types" / "research.ts"
    ).read_text(encoding="utf-8")
    for type_name in (
        "ResearchOverviewRead",
        "ResearchEvidenceRecordRead",
        "ResearchDataContextRead",
    ):
        match = re.search(
            rf"export type {type_name} = \{{(?P<body>.*?)^\}};",
            type_source,
            flags=re.MULTILINE | re.DOTALL,
        )
        assert match is not None, f"前端缺少 {type_name}"
        frontend_fields = {
            field.group("name")
            for field in re.finditer(
                r"^\s+(?P<name>[a-z][a-z0-9_]*)\??:",
                match.group("body"),
                flags=re.MULTILINE,
            )
        }
        openapi_fields = set(schemas[type_name]["properties"])
        assert frontend_fields == openapi_fields
