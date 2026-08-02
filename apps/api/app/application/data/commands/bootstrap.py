"""代码内置定义的幂等登记命令。"""

from __future__ import annotations

from collections.abc import Sequence

from app.application.data.unit_of_work import DataPlatformUnitOfWorkFactory
from app.domain.data import (
    DefinitionStatus,
    QualityPolicyVersion,
    SourceConnector,
    SourceSelectionPolicy,
    StreamDefinition,
)


def install_source_definitions(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
    *,
    connectors: Sequence[SourceConnector],
    streams: Sequence[StreamDefinition],
) -> None:
    with unit_of_work_factory() as unit_of_work:
        changed = False
        for connector in connectors:
            current_connector = unit_of_work.source_connectors.get_revision(
                connector.code,
                connector.revision,
            )
            if current_connector is None:
                unit_of_work.source_connectors.add_revision(connector)
                changed = True
        for stream in streams:
            current_stream = unit_of_work.stream_definitions.get_revision(
                stream.connector_code,
                stream.connector_revision,
                stream.stream_key,
                stream.revision,
            )
            if current_stream is None:
                unit_of_work.stream_definitions.add_revision(stream)
                changed = True
        if changed:
            unit_of_work.commit()


def install_and_activate_definition_policies(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
    *,
    quality_policies: Sequence[QualityPolicyVersion],
    source_policies: Sequence[SourceSelectionPolicy],
) -> None:
    with unit_of_work_factory() as unit_of_work:
        for quality_policy in quality_policies:
            current_quality = unit_of_work.quality_policy_versions.get_revision(
                quality_policy.data_contract_id,
                quality_policy.version,
            )
            if current_quality is None:
                unit_of_work.quality_policy_versions.add_revision(quality_policy)
            elif current_quality.definition_hash != quality_policy.definition_hash:
                if current_quality.status is not DefinitionStatus.DRAFT:
                    raise RuntimeError("已发布的标准数据质量政策发生变化，请提升版本。")
                unit_of_work.quality_policy_versions.update_draft(quality_policy)
        for source_policy in source_policies:
            current_source = unit_of_work.source_selection_policies.get_revision(
                source_policy.data_contract_id,
                source_policy.version,
            )
            if current_source is None:
                unit_of_work.source_selection_policies.add_revision(source_policy)
            elif current_source.definition_hash != source_policy.definition_hash:
                if current_source.status is not DefinitionStatus.DRAFT:
                    continue
                unit_of_work.source_selection_policies.update_draft(source_policy)
        unit_of_work.commit()

    with unit_of_work_factory() as unit_of_work:
        for quality_policy in quality_policies:
            current_quality = unit_of_work.quality_policy_versions.get_revision(
                quality_policy.data_contract_id,
                quality_policy.version,
            )
            assert current_quality is not None
            if current_quality.status is DefinitionStatus.DRAFT:
                unit_of_work.quality_policy_versions.transition_status(
                    quality_policy.data_contract_id,
                    quality_policy.version,
                    expected=DefinitionStatus.DRAFT,
                    target=DefinitionStatus.VALIDATING,
                )
                current_quality = unit_of_work.quality_policy_versions.get_revision(
                    quality_policy.data_contract_id,
                    quality_policy.version,
                )
                assert current_quality is not None
            if current_quality.status is DefinitionStatus.VALIDATING:
                unit_of_work.quality_policy_versions.transition_status(
                    quality_policy.data_contract_id,
                    quality_policy.version,
                    expected=DefinitionStatus.VALIDATING,
                    target=DefinitionStatus.ACTIVE,
                )
        for source_policy in source_policies:
            current_source = unit_of_work.source_selection_policies.get_revision(
                source_policy.data_contract_id,
                source_policy.version,
            )
            if (
                current_source is None
                or current_source.definition_hash != source_policy.definition_hash
            ):
                continue
            active = unit_of_work.source_selection_policies.get_active(
                source_policy.data_contract_id
            )
            if active is not None and active.version != source_policy.version:
                unit_of_work.source_selection_policies.transition_status(
                    active.data_contract_id,
                    active.version,
                    expected=DefinitionStatus.ACTIVE,
                    target=DefinitionStatus.DEPRECATED,
                )
            if current_source.status is DefinitionStatus.DRAFT:
                unit_of_work.source_selection_policies.transition_status(
                    source_policy.data_contract_id,
                    source_policy.version,
                    expected=DefinitionStatus.DRAFT,
                    target=DefinitionStatus.VALIDATING,
                )
                current_source = unit_of_work.source_selection_policies.get_revision(
                    source_policy.data_contract_id,
                    source_policy.version,
                )
                assert current_source is not None
            if current_source.status is DefinitionStatus.VALIDATING:
                unit_of_work.source_selection_policies.transition_status(
                    source_policy.data_contract_id,
                    source_policy.version,
                    expected=DefinitionStatus.VALIDATING,
                    target=DefinitionStatus.ACTIVE,
                )
        unit_of_work.commit()


__all__ = (
    "install_and_activate_definition_policies",
    "install_source_definitions",
)
