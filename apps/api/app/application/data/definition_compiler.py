"""AssetDefinition registry、依赖图和确定性编译产物。"""

from __future__ import annotations

import heapq
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from app.domain.data.asset_definitions import AssetDefinition
from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.identifiers import AssetKey

type AssetDefinitionProvider = Callable[[], AssetDefinition]


class DefinitionCompileError(ValueError):
    """代码侧定义不能形成可部署目录。"""


class DuplicateDefinitionKeyError(DefinitionCompileError):
    """registry 或目录中的稳定 key 重复。"""


class MissingDefinitionReferenceError(DefinitionCompileError):
    """定义引用了目录中不存在的上游对象。"""


class DefinitionDependencyCycleError(DefinitionCompileError):
    """资产依赖图存在环。"""


class IncompatibleDefinitionSchemaError(DefinitionCompileError):
    """消费者要求的上游 schema 与实际契约不兼容。"""


class NonDeterministicDefinitionError(DefinitionCompileError):
    """同一 provider 在同次编译中产生不同定义。"""


class DefinitionRegistry:
    """只接收显式 AssetKey 和代码内 provider 的受控 registry。"""

    def __init__(self) -> None:
        self._providers: dict[AssetKey, AssetDefinitionProvider] = {}
        self._revision = 0

    @property
    def revision(self) -> int:
        return self._revision

    def register(
        self,
        asset_key: AssetKey,
        provider: AssetDefinitionProvider,
    ) -> AssetDefinitionProvider:
        if not isinstance(asset_key, AssetKey):
            raise TypeError("definition_registry.asset_key 必须是 AssetKey。")
        if not callable(provider):
            raise TypeError("definition_registry.provider 必须可调用。")
        if asset_key in self._providers:
            raise DuplicateDefinitionKeyError(
                f"DefinitionRegistry 已登记重复 asset_key：{asset_key.value}。"
            )
        self._providers[asset_key] = provider
        self._revision += 1
        return provider

    def provider(
        self,
        asset_key: AssetKey,
    ) -> Callable[[AssetDefinitionProvider], AssetDefinitionProvider]:
        """以 decorator 方式登记一个 typed provider。"""

        def register_provider(provider: AssetDefinitionProvider) -> AssetDefinitionProvider:
            return self.register(asset_key, provider)

        return register_provider

    def providers(self) -> Mapping[AssetKey, AssetDefinitionProvider]:
        return MappingProxyType(dict(self._providers))


@dataclass(frozen=True, slots=True)
class CompiledAssetDefinition:
    """通过引用、schema 和 DAG 门禁的单资产编译结果。"""

    definition: AssetDefinition
    direct_dependencies: tuple[AssetKey, ...]
    definition_hash: ContentHash

    def __post_init__(self) -> None:
        if not isinstance(self.definition, AssetDefinition):
            raise TypeError("compiled_asset.definition 必须是 AssetDefinition。")
        dependencies = tuple(sorted(self.direct_dependencies))
        if dependencies != self.definition.upstream_asset_keys:
            raise ValueError("compiled_asset.direct_dependencies 与 AssetDefinition 不一致。")
        object.__setattr__(self, "direct_dependencies", dependencies)
        expected_hash = self.definition.definition_hash
        if expected_hash is None:
            raise ValueError("AssetDefinition 缺少 definition_hash。")
        if self.definition_hash != expected_hash:
            raise ValueError("definition_hash 与 compiled AssetDefinition 不一致。")

    @property
    def asset_key(self) -> AssetKey:
        return self.definition.asset.asset_key

    def compiled_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "asset_key": self.asset_key,
                "definition": self.definition,
                "direct_dependencies": self.direct_dependencies,
            }
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                **self.compiled_payload(),
                "definition_hash": self.definition_hash,
            }
        )


@dataclass(frozen=True, slots=True)
class CompiledCatalog:
    """按确定性拓扑顺序排列的完整目录编译产物。"""

    assets: tuple[CompiledAssetDefinition, ...]
    catalog_hash: ContentHash
    schema_version: int = field(default=1, init=False)

    def __post_init__(self) -> None:
        assets = tuple(self.assets)
        if not assets:
            raise ValueError("compiled_catalog.assets 不能为空。")
        keys = tuple(item.asset_key for item in assets)
        if len(keys) != len(set(keys)):
            raise ValueError("compiled_catalog.assets 不能包含重复 asset_key。")
        positions = {asset_key: index for index, asset_key in enumerate(keys)}
        for index, asset in enumerate(assets):
            for dependency in asset.direct_dependencies:
                dependency_position = positions.get(dependency)
                if dependency_position is None:
                    raise ValueError("compiled_catalog 存在目录外依赖。")
                if dependency_position >= index:
                    raise ValueError("compiled_catalog.assets 必须按依赖拓扑顺序排列。")
        object.__setattr__(self, "assets", assets)
        expected_hash = stable_hash(self.catalog_payload())
        if self.catalog_hash != expected_hash:
            raise ValueError("catalog_hash 与 canonical CompiledCatalog 不一致。")

    def catalog_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "schema_version": self.schema_version,
                "assets": self.assets,
            }
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                **self.catalog_payload(),
                "catalog_hash": self.catalog_hash,
            }
        )

    def get(self, asset_key: AssetKey) -> CompiledAssetDefinition | None:
        return next((item for item in self.assets if item.asset_key == asset_key), None)


class AssetDefinitionCompiler:
    """把受控 registry 编译为可复现、可部署的目录产物。"""

    def compile(self, registry: DefinitionRegistry) -> CompiledCatalog:
        if not isinstance(registry, DefinitionRegistry):
            raise TypeError("registry 必须是 DefinitionRegistry。")
        providers = registry.providers()
        if not providers:
            raise DefinitionCompileError("DefinitionRegistry 不能为空。")
        registry_revision = registry.revision

        first_pass = self._evaluate(providers)
        second_pass = self._evaluate(providers)
        if registry.revision != registry_revision:
            raise NonDeterministicDefinitionError("DefinitionRegistry 在编译期间发生了变更。")
        for asset_key in sorted(first_pass):
            if first_pass[asset_key] != second_pass[asset_key]:
                raise NonDeterministicDefinitionError(
                    f"AssetDefinition provider 产生非确定性结果：{asset_key.value}。"
                )

        definitions = first_pass
        self._validate_global_keys(definitions)
        self._validate_references_and_schemas(definitions)
        ordered_keys = self._topological_order(definitions)

        compiled_assets = tuple(
            self._compile_asset(definitions[asset_key]) for asset_key in ordered_keys
        )
        payload: Mapping[str, object] = MappingProxyType(
            {
                "schema_version": 1,
                "assets": compiled_assets,
            }
        )
        return CompiledCatalog(
            assets=compiled_assets,
            catalog_hash=stable_hash(payload),
        )

    @staticmethod
    def _evaluate(
        providers: Mapping[AssetKey, AssetDefinitionProvider],
    ) -> dict[AssetKey, AssetDefinition]:
        definitions: dict[AssetKey, AssetDefinition] = {}
        for expected_key in sorted(providers):
            definition = providers[expected_key]()
            if not isinstance(definition, AssetDefinition):
                raise DefinitionCompileError(
                    f"provider 必须返回 AssetDefinition：{expected_key.value}。"
                )
            actual_key = definition.asset.asset_key
            if actual_key != expected_key:
                raise DefinitionCompileError(
                    "provider 返回的 asset_key 与 registry key 不一致："
                    f"{expected_key.value} != {actual_key.value}。"
                )
            definitions[expected_key] = definition
        return definitions

    @staticmethod
    def _validate_global_keys(definitions: Mapping[AssetKey, AssetDefinition]) -> None:
        seen: dict[tuple[str, object], AssetKey] = {}
        for asset_key in sorted(definitions):
            definition = definitions[asset_key]
            keys: tuple[tuple[str, object], ...] = (
                ("data_asset.id", definition.asset.id),
                ("data_contract.id", definition.contract.id),
                *(
                    ("materialization_definition.id", item.id)
                    for item in definition.materializations
                ),
                *(
                    (
                        "materialization_definition.code/version",
                        (item.code, item.version),
                    )
                    for item in definition.materializations
                ),
                *(("asset_check_definition.id", item.id) for item in definition.checks),
                *(
                    ("asset_check_definition.code/version", (item.code, item.version))
                    for item in definition.checks
                ),
            )
            for key in keys:
                previous_owner = seen.get(key)
                if previous_owner is not None:
                    raise DuplicateDefinitionKeyError(
                        f"{key[0]} 在 {previous_owner.value} 与 {asset_key.value} 中重复。"
                    )
                seen[key] = asset_key

    @staticmethod
    def _validate_references_and_schemas(
        definitions: Mapping[AssetKey, AssetDefinition],
    ) -> None:
        for asset_key in sorted(definitions):
            definition = definitions[asset_key]
            for dependency in definition.dependencies:
                upstream = definitions.get(dependency.upstream_asset_key)
                if upstream is None:
                    raise MissingDefinitionReferenceError(
                        f"{asset_key.value} 引用了不存在的上游资产 "
                        f"{dependency.upstream_asset_key.value}。"
                    )
                actual_hash = upstream.contract.schema_hash
                if actual_hash != dependency.required_schema_hash:
                    raise IncompatibleDefinitionSchemaError(
                        f"{asset_key.value}.{dependency.materialization_code.value} "
                        f"输入 {dependency.input_name} 要求 "
                        f"{dependency.required_schema_hash.value}，但上游 "
                        f"{dependency.upstream_asset_key.value} 提供 "
                        f"{actual_hash.value if actual_hash is not None else 'none'}。"
                    )

    @staticmethod
    def _topological_order(
        definitions: Mapping[AssetKey, AssetDefinition],
    ) -> tuple[AssetKey, ...]:
        indegree = {
            asset_key: len(definition.upstream_asset_keys)
            for asset_key, definition in definitions.items()
        }
        downstream: dict[AssetKey, set[AssetKey]] = {asset_key: set() for asset_key in definitions}
        for asset_key, definition in definitions.items():
            for upstream_key in definition.upstream_asset_keys:
                downstream[upstream_key].add(asset_key)

        ready = [asset_key for asset_key, degree in indegree.items() if degree == 0]
        heapq.heapify(ready)
        result: list[AssetKey] = []
        while ready:
            asset_key = heapq.heappop(ready)
            result.append(asset_key)
            for dependent_key in sorted(downstream[asset_key]):
                indegree[dependent_key] -= 1
                if indegree[dependent_key] == 0:
                    heapq.heappush(ready, dependent_key)

        if len(result) != len(definitions):
            cycle = _find_cycle(definitions)
            rendered = " -> ".join(item.value for item in cycle)
            raise DefinitionDependencyCycleError(f"AssetDefinition 依赖图存在环：{rendered}。")
        return tuple(result)

    @staticmethod
    def _compile_asset(definition: AssetDefinition) -> CompiledAssetDefinition:
        dependencies = definition.upstream_asset_keys
        definition_hash = definition.definition_hash
        if definition_hash is None:
            raise DefinitionCompileError(
                f"AssetDefinition 缺少 definition_hash：{definition.asset.asset_key.value}。"
            )
        return CompiledAssetDefinition(
            definition=definition,
            direct_dependencies=dependencies,
            definition_hash=definition_hash,
        )


def _find_cycle(
    definitions: Mapping[AssetKey, AssetDefinition],
) -> tuple[AssetKey, ...]:
    visiting: set[AssetKey] = set()
    visited: set[AssetKey] = set()
    stack: list[AssetKey] = []

    def visit(asset_key: AssetKey) -> tuple[AssetKey, ...] | None:
        if asset_key in visiting:
            start = stack.index(asset_key)
            return (*stack[start:], asset_key)
        if asset_key in visited:
            return None
        visiting.add(asset_key)
        stack.append(asset_key)
        for upstream_key in definitions[asset_key].upstream_asset_keys:
            cycle = visit(upstream_key)
            if cycle is not None:
                return cycle
        stack.pop()
        visiting.remove(asset_key)
        visited.add(asset_key)
        return None

    for asset_key in sorted(definitions):
        cycle = visit(asset_key)
        if cycle is not None:
            return cycle
    raise RuntimeError("拓扑排序失败，但未找到依赖环。")
