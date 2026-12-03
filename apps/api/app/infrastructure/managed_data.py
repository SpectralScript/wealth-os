"""业务数据读取统一核对标准契约与数据源授权。"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.standard_data_catalog import (
    STANDARD_DATA_ITEMS_BY_CODE,
    STANDARD_DATA_SOURCE_REFERENCES_BY_API,
)
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.domain.data_preparation import RESEARCH_TUSHARE_ASSETS
from app.models.source_control import SourceControlConnection, StandardDataImportReceipt


class DataSourceNotAdmittedError(ValueError):
    """标准数据缺少可用的固定来源授权。"""


@dataclass(frozen=True, slots=True)
class DataReadAdmission:
    item_code: str
    converter_ref: str
    source_id: str
    source_revision: int

    @property
    def cache_key(self) -> str:
        return f"{self.item_code}:{self.converter_ref}:{self.source_id}:{self.source_revision}"


def current_data_source(db: Session, connector: str) -> SourceControlConnection | None:
    source = db.scalar(
        select(SourceControlConnection).filter_by(
            connector_code=connector,
            environment=get_settings().environment,
            enabled=True,
        )
    )
    if source is None or source.connector_revision != 1:
        return None
    # 已声明的限制必须有执行器，不能静默略过。
    if source.quota_policy or source.compliance_policy:
        return None
    return source


def standard_data_admission(
    item_code: str,
    *,
    db: Session | None = None,
) -> DataReadAdmission | None:
    item = STANDARD_DATA_ITEMS_BY_CODE.get(item_code)
    if item is None:
        raise DataSourceNotAdmittedError(f"标准数据未登记：{item_code}。")
    if item.update_policy.storage_mode == "persisted":
        raise DataSourceNotAdmittedError(f"{item_code} 须通过固定快照读取。")
    connectors = {binding.connector_code for binding in item.sources}
    if len(connectors) != 1:
        raise DataSourceNotAdmittedError(f"{item_code} 须通过固定快照读取组合来源。")
    if db is None:
        with SessionLocal() as session:
            return standard_data_admission(item_code, db=session)
    source = current_data_source(db, next(iter(connectors)))
    if source is None:
        return None
    return DataReadAdmission(item.code, item.converter_ref, source.id, source.lock_version)


def require_standard_data_admission(item_code: str, *, db: Session) -> DataReadAdmission:
    admission = standard_data_admission(item_code, db=db)
    if admission is None:
        name = STANDARD_DATA_ITEMS_BY_CODE[item_code].name
        raise DataSourceNotAdmittedError(f"请在「数据源」启用「{name}」的固定来源。")
    return admission


def require_registered_endpoint(connector: str, endpoint: str) -> None:
    if connector == "tushare" and endpoint in RESEARCH_TUSHARE_ASSETS.values():
        return
    if (connector, endpoint) not in STANDARD_DATA_SOURCE_REFERENCES_BY_API:
        raise DataSourceNotAdmittedError(f"来源接口 {connector}.{endpoint} 尚未绑定标准数据。")


def record_standard_data_import(
    db: Session,
    admission: DataReadAdmission,
    content_sha256: str,
) -> None:
    item = STANDARD_DATA_ITEMS_BY_CODE[admission.item_code]
    if item.update_policy.storage_mode != "registered_document":
        raise DataSourceNotAdmittedError("此标准数据未开放文件登记。")
    db.add(
        StandardDataImportReceipt(
            item_code=item.code,
            converter_ref=admission.converter_ref,
            source_id=admission.source_id,
            source_revision=admission.source_revision,
            content_sha256=content_sha256,
        )
    )
