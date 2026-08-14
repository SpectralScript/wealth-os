from __future__ import annotations

import importlib
import inspect

from app.application.data import ConnectorCredentials
from app.application.data.standard_data_catalog import StandardDataCatalog
from app.domain.data import (
    ConnectorCode,
    ConnectorImplementationRef,
    SourceConnector,
)
from app.infrastructure.data import (
    NativeSourceConnectorSpec,
    build_builtin_native_source_connector_spec_registry,
    build_native_source_connector_spec_registry,
)
from app.infrastructure.data.akshare_api_catalog import akshare_supported_api_names
from app.infrastructure.data.tushare_api_catalog import tushare_supported_api_names

EMPTY_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}


def test_akshare_registration_returns_package_module_without_platform_proxy() -> None:
    registry = build_builtin_native_source_connector_spec_registry().package_registry()

    client = registry.open_client(ConnectorCode("akshare"), ConnectorCredentials({}))

    assert client is importlib.import_module("akshare")
    assert callable(client.stock_zh_a_hist)
    assert registry.describe(ConnectorCode("akshare")).package_name == "AKShare"


def test_tushare_registration_returns_package_native_pro_client() -> None:
    registry = build_builtin_native_source_connector_spec_registry().package_registry()

    client = registry.open_client(
        ConnectorCode("tushare"),
        ConnectorCredentials({"access_token": "test-token"}),
    )

    assert client.__class__.__module__.startswith("tushare")
    assert callable(client.daily)
    assert registry.describe(ConnectorCode("tushare")).package_name == "TuShare"


def test_every_standard_data_binding_exists_in_the_local_native_package() -> None:
    registry = build_builtin_native_source_connector_spec_registry().package_registry()
    clients = {
        ConnectorCode("akshare"): registry.open_client(
            ConnectorCode("akshare"), ConnectorCredentials({})
        ),
        ConnectorCode("tushare"): registry.open_client(
            ConnectorCode("tushare"),
            ConnectorCredentials({"access_token": "test-token"}),
        ),
    }

    for item in StandardDataCatalog().list_items():
        for binding in item.sources:
            client = clients[ConnectorCode(binding.connector_code)]
            assert callable(getattr(client, binding.api_name, None)), (
                item.code,
                binding.connector_code,
                binding.api_name,
            )


def test_every_standard_data_binding_exists_in_the_full_api_catalog() -> None:
    api_names = {
        "akshare": akshare_supported_api_names(),
        "tushare": tushare_supported_api_names(),
    }

    for item in StandardDataCatalog().list_items():
        for binding in item.sources:
            assert binding.api_name in api_names[binding.connector_code], (
                item.code,
                binding.connector_code,
                binding.api_name,
            )


def test_native_api_catalogs_cover_every_installed_package_function() -> None:
    akshare = importlib.import_module("akshare")
    tushare = importlib.import_module("tushare")

    akshare_functions = {
        name
        for name in dir(akshare)
        if not name.startswith("_")
        and (
            inspect.isfunction(value := getattr(akshare, name))
            or inspect.isbuiltin(value)
            or (callable(value) and type(value).__name__ == "_lru_cache_wrapper")
        )
    }
    tushare_functions = {
        name
        for name in dir(tushare)
        if not name.startswith("_")
        and (inspect.isfunction(value := getattr(tushare, name)) or inspect.isbuiltin(value))
    }

    assert len(akshare_supported_api_names()) == 1094
    assert akshare_functions <= akshare_supported_api_names()
    assert "stock_zh_a_tick_tx" in akshare_supported_api_names()
    assert len(tushare_supported_api_names()) == 355
    assert tushare_functions <= tushare_supported_api_names()


def test_akshare_and_tushare_use_the_same_native_connector_spec() -> None:
    registry = build_builtin_native_source_connector_spec_registry()

    specs = {spec.connector_code.value: spec for spec in registry.specs}

    assert specs.keys() == {"akshare", "tushare"}
    assert all(spec.presentation().access_mode == "native_package" for spec in specs.values())
    assert all(spec.api_groups_factory() for spec in specs.values())
    assert {item.code.value for item in registry.connector_definitions()} == {
        "akshare",
        "tushare",
    }
    assert len(registry.runtime_connector_registrations()) == 2


def test_future_connector_can_join_the_same_spec_registry_without_api_proxy() -> None:
    native_client = object()

    def open_client(_credentials: ConnectorCredentials) -> object:
        return native_client

    def connector_definition() -> SourceConnector:
        return SourceConnector(
            code=ConnectorCode("future_source"),
            revision=1,
            implementation_ref=ConnectorImplementationRef("future_source_native"),
            connector_version="2026.07.31",
            capability_schema=EMPTY_SCHEMA,
            config_schema=EMPTY_SCHEMA,
            credential_schema=EMPTY_SCHEMA,
        )

    registry = build_native_source_connector_spec_registry(
        (
            NativeSourceConnectorSpec(
                connector_code=ConnectorCode("future_source"),
                package_name="FutureSource",
                distribution_name="future-source-package",
                documentation_url="https://example.com/future-source/docs",
                client_factory=open_client,
                api_groups_factory=tuple,
                connector_definition_factory=connector_definition,
            ),
        )
    )

    assert registry.presentations()["future_source"].access_mode == "native_package"
    assert (
        registry.package_registry().open_client(
            ConnectorCode("future_source"),
            ConnectorCredentials({}),
        )
        is native_client
    )
