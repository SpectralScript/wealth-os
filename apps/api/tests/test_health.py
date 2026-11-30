import pytest
from fastapi.testclient import TestClient

from app.api.v1 import health as health_api
from app.artifacts import ObjectStorageError
from app.core.config import Settings, get_settings
from app.main import app, create_app
from app.schemas.health import ComponentHealth, HealthStatus
from app.services.health import run_probe, safe_probe_error

client = TestClient(app)


def healthy_runtime_components() -> list[ComponentHealth]:
    return [
        ComponentHealth(
            name="database",
            display_name="数据库",
            status=HealthStatus.OK,
            status_text="正常",
            message="PostgreSQL 连接正常。",
        ),
        ComponentHealth(
            name="cache",
            display_name="缓存与任务队列",
            status=HealthStatus.OK,
            status_text="正常",
            message="Redis 连接正常。",
        ),
        ComponentHealth(
            name="object_storage",
            display_name="对象存储",
            status=HealthStatus.OK,
            status_text="正常",
            message="本地制品目录可用。",
        ),
    ]


@pytest.fixture(autouse=True)
def stub_runtime_health(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        health_api,
        "probe_runtime_components",
        lambda settings: healthy_runtime_components(),
    )


def test_root_identifies_service() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "service": "WealthOS API",
        "version": "0.1.0",
        "status": "ok",
        "status_text": "正常",
    }


def test_health_returns_stable_shape() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "WealthOS API"
    assert payload["environment"] == get_settings().environment
    assert payload["status"] == "OK"
    assert payload["status_text"] == "正常"
    assert payload["version"] == "0.1.0"
    assert "checked_at" in payload
    assert {component["name"] for component in payload["components"]} == {
        "api",
        "database",
        "cache",
        "object_storage",
    }
    assert payload["components"][0]["display_name"] == "API 服务"
    assert payload["components"][0]["status_text"] == "正常"
    assert payload["components"][0]["message"] == "FastAPI 应用正在处理请求。"


def test_health_checked_at_uses_china_timezone() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["checked_at"].endswith("+08:00")


def test_versioned_health_matches_unversioned_health() -> None:
    unversioned = client.get("/health").json()
    versioned = client.get("/api/v1/health").json()

    assert versioned["service"] == unversioned["service"]
    assert versioned["status"] == unversioned["status"]
    assert versioned["version"] == unversioned["version"]


@pytest.mark.parametrize(
    "origin",
    ("http://localhost:3001", "http://127.0.0.1:3100", "http://[::1]:3200"),
)
def test_development_cors_allows_loopback_web_ports(
    origin: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: Settings(APP_ENV="development", _env_file=None),
    )
    with TestClient(create_app()) as development_client:
        response = development_client.options(
            "/api/v1/data/standard-items",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == origin


def test_development_cors_rejects_non_loopback_origins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: Settings(APP_ENV="development", _env_file=None),
    )
    with TestClient(create_app()) as development_client:
        response = development_client.options(
            "/api/v1/data/standard-items",
            headers={
                "Origin": "https://untrusted.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert response.status_code == 400
    assert "Access-Control-Allow-Origin" not in response.headers


def test_health_status_is_degraded_for_optional_component_failure() -> None:
    components = healthy_runtime_components()
    components[1] = components[1].model_copy(
        update={
            "status": HealthStatus.DEGRADED,
            "status_text": "降级",
            "message": "Redis 连接失败：ConnectionError",
        }
    )

    response = health_api.build_health_response(
        get_settings(),
        runtime_components=components,
    )

    assert response.status == HealthStatus.DEGRADED
    assert response.status_text == "降级"


def test_health_status_is_failed_for_database_failure() -> None:
    components = healthy_runtime_components()
    components[0] = components[0].model_copy(
        update={
            "status": HealthStatus.FAILED,
            "status_text": "失败",
            "message": "PostgreSQL 连接失败：OperationalError",
        }
    )

    response = health_api.build_health_response(
        get_settings(),
        runtime_components=components,
    )

    assert response.status == HealthStatus.FAILED
    assert response.status_text == "失败"


def test_health_endpoint_returns_503_only_for_failed_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failed_components = healthy_runtime_components()
    failed_components[0] = failed_components[0].model_copy(
        update={
            "status": HealthStatus.FAILED,
            "status_text": "失败",
            "message": "PostgreSQL 连接失败：OperationalError",
        }
    )
    monkeypatch.setattr(
        health_api,
        "probe_runtime_components",
        lambda settings: failed_components,
    )

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["status"] == "FAILED"


def test_health_endpoint_keeps_200_for_degraded_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    degraded_components = healthy_runtime_components()
    degraded_components[1] = degraded_components[1].model_copy(
        update={
            "status": HealthStatus.DEGRADED,
            "status_text": "降级",
            "message": "Redis 连接失败：ConnectionError",
        }
    )
    monkeypatch.setattr(
        health_api,
        "probe_runtime_components",
        lambda settings: degraded_components,
    )

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "DEGRADED"


def test_runtime_probe_uses_requested_failure_level() -> None:
    def fail() -> None:
        raise ConnectionError("redis://user:secret@example.invalid")

    component = run_probe(
        name="cache",
        display_name="缓存与任务队列",
        ok_message="Redis 连接正常。",
        failure_status=HealthStatus.DEGRADED,
        failure_prefix="Redis 连接失败",
        operation=fail,
    )

    assert component.status == HealthStatus.DEGRADED
    assert component.message == "Redis 连接失败：ConnectionError"


def test_probe_error_hides_generic_details_but_keeps_storage_diagnostics() -> None:
    assert safe_probe_error(ValueError("不应暴露的连接信息")) == "ValueError"
    assert (
        safe_probe_error(ObjectStorageError("本地制品根目录不存在。")) == "本地制品根目录不存在。"
    )


def test_openapi_uses_chinese_developer_metadata() -> None:
    payload = client.get("/openapi.json").json()

    assert payload["info"]["title"] == "WealthOS API"
    assert "WealthAtlas 的核心数字运行平台" in payload["info"]["description"]
    assert payload["paths"]["/api/v1/auth/register"]["post"]["summary"] == "注册用户"


def test_数据库可连接但迁移过期时健康检查返回失败(monkeypatch, tmp_path) -> None:
    from sqlalchemy import create_engine, text

    from app.services import health as health_service

    engine = create_engine(f"sqlite:///{tmp_path / 'readiness.sqlite'}")
    monkeypatch.setattr(health_service, "engine", engine)
    monkeypatch.setattr(
        health_api, "probe_runtime_components", lambda _: [health_service.probe_database()]
    )
    try:
        assert client.get("/health").status_code == 503
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE alembic_version (version_num varchar(32))"))
            connection.execute(text("INSERT INTO alembic_version VALUES ('20261128_0173')"))
        stale = client.get("/health")
        assert stale.status_code == 503
        assert "迁移版本与当前应用不一致" in stale.json()["components"][1]["message"]

        expected = health_service._migration_heads(health_service._VERSIONS.stat().st_mtime_ns)
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM alembic_version"))
            connection.execute(
                text("INSERT INTO alembic_version VALUES (:revision)"),
                [{"revision": revision} for revision in expected],
            )
        ready = client.get("/health")
        assert ready.status_code == 200
        assert ready.json()["components"][1]["status"] == "OK"
    finally:
        engine.dispose()
