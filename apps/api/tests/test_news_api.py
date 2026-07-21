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
from app.services.news import import_news_csv

REPO_ROOT = Path(__file__).resolve().parents[3]


@contextmanager
def build_api_client() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    def override_get_db() -> Generator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app), testing_session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def fixture_path() -> Path:
    return Path(__file__).resolve().parent / "fixtures" / "news_csv" / "news.csv"


def seed_news(session_local: sessionmaker[Session]) -> None:
    with session_local() as db:
        import_news_csv(db, fixture_path())
        db.commit()


def register_user(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "长期投资者",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_news_articles_require_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/news/articles")

    assert response.status_code in {401, 403}


def test_news_articles_support_filters_limit_and_offset() -> None:
    with build_api_client() as (client, session_local):
        seed_news(session_local)
        tokens = register_user(client, "news-list@example.com")

        response = client.get(
            "/api/v1/news/articles",
            headers=auth_headers(tokens),
            params={
                "market": "CN",
                "symbol": "600000.SS",
                "event_type": "earnings",
                "importance_min": 4,
                "limit": 1,
                "offset": 0,
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["title"] == "浦发银行发布年度报告"
    assert payload[0]["source"]["code"] == "exchange_notice"
    assert payload[0]["instrument_links"] == [{"market": "CN", "symbol": "600000.SS"}]
    assert payload[0]["event_type"] == "earnings"
    assert payload[0]["importance"] == 4


def test_news_article_detail_returns_source_document_and_links() -> None:
    with build_api_client() as (client, session_local):
        seed_news(session_local)
        tokens = register_user(client, "news-detail@example.com")
        listed = client.get("/api/v1/news/articles", headers=auth_headers(tokens))
        article_id = listed.json()[0]["id"]

        response = client.get(
            f"/api/v1/news/articles/{article_id}",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["id"] == article_id
    assert payload["source"]["name"] == "exchange_notice"
    assert payload["source_document"]["external_id"] in {"notice-001", "notice-002"}
    assert payload["source_document"]["document_url"].endswith(".pdf")
    assert payload["source_document"]["evidence_record_id"] is None
    assert payload["source_document"]["evidence_data_item_code"] is None
    assert payload["source_document"]["evidence_known_at"] is None
    assert payload["source_document"]["evidence_ingested_at"] is None
    assert payload["source_document"]["content_excerpt"] is None
    assert payload["source_document"]["archive_status"] is None
    assert payload["source_document"]["archive_sha256"] is None
    assert payload["source_document"]["archive_media_type"] is None
    assert payload["source_document"]["archive_size_bytes"] is None
    assert payload["source_document"]["archive_fetched_at"] is None
    assert payload["source_document"]["extraction_status"] is None
    assert payload["source_document"]["extraction_excerpt"] is None
    assert payload["source_document"]["extraction_page_count"] is None
    assert payload["source_document"]["extraction_char_count"] is None
    assert payload["source_document"]["extraction_text_sha256"] is None
    assert payload["source_document"]["extraction_requires_ocr"] is None
    assert payload["source_document"]["extraction_truncated"] is None
    assert payload["source_document"]["extraction_parser"] is None
    assert payload["instrument_links"]


def test_news_articles_validate_full_text_query_length() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "news-query@example.com")
        response = client.get(
            "/api/v1/news/articles",
            headers=auth_headers(tokens),
            params={"q": "a"},
        )

    assert response.status_code == 422


def test_news_types_match_openapi_response_fields() -> None:
    schema = app.openapi()
    schemas = schema["components"]["schemas"]
    type_source = (
        REPO_ROOT / "apps" / "web" / "src" / "types" / "news.ts"
    ).read_text(encoding="utf-8")

    for type_name in (
        "NewsSourceRead",
        "SourceDocumentRead",
        "NewsInstrumentLinkRead",
        "NewsArticleRead",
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
        assert frontend_fields == openapi_fields, (
            f"{type_name} 字段与 OpenAPI 不一致："
            f"前端独有 {sorted(frontend_fields - openapi_fields)}，"
            f"后端独有 {sorted(openapi_fields - frontend_fields)}"
        )
