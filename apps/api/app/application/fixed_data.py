"""固定数据浏览：平台授权引用、签名分页与响应预算。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from collections.abc import Callable
from dataclasses import asdict, replace
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.application.quant_gateway import (
    QuantFixedDataQuery,
    QuantGateway,
    QuantGatewayArtifactError,
    QuantGatewayError,
    QuantGatewayInputError,
)
from app.application.source_control_contracts import (
    CatalogCursorError,
    CatalogNotFoundError,
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogServiceUnavailableError,
    CatalogValidationError,
)
from app.application.standard_data_catalog import StandardDataCatalog
from app.models.fixed_data import FixedDataAccessReference

_READ_ROLES = frozenset({"viewer", "researcher", "operator", "trader", "admin"})


class FixedDataCorruptionError(RuntimeError):
    """平台授权仍有效，但固定技术引用无法完整回读。"""


def visible_fixed_data_reference(
    session: Session, owner: str, reference_id: str
) -> FixedDataAccessReference | None:
    reference = session.get(FixedDataAccessReference, reference_id)
    return (
        reference if reference and (reference.shared or reference.owner_subject == owner) else None
    )


class FixedDataBrowser:
    def __init__(self, sessions: Callable[[], Session], gateway: QuantGateway, secret: str) -> None:
        self._sessions = sessions
        self._gateway = gateway
        self._secret = secret.encode()

    def register(
        self,
        principal: CatalogPrincipal,
        *,
        item_code: str,
        version_id: str,
        label: str,
        shared: bool = False,
    ) -> str:
        """仅供受信任宿主调用；本轮不开放浏览器注册/采集入口。"""
        if not principal.roles & {"admin", "operator"}:
            raise CatalogPermissionDeniedError("当前主体无权登记固定数据引用。")
        StandardDataCatalog().get_item(item_code)
        if not label.strip() or len(label) > 200:
            raise CatalogValidationError("版本标签须为 1 至 200 个字符。")
        detail = self._call(lambda: self._gateway.describe_data_version(version_id))
        if detail.kind != "standard":
            raise CatalogValidationError("标准数据产品只能绑定标准层固定版本。")
        versions = self._call(lambda: self._gateway.catalog_data_versions(detail.data_name))
        if version_id not in versions:
            raise FixedDataCorruptionError("固定版本未出现在公共技术目录中。")
        with self._sessions() as session, session.begin():
            existing = session.scalar(
                select(FixedDataAccessReference).where(
                    FixedDataAccessReference.item_code == item_code,
                    FixedDataAccessReference.version_id == version_id,
                    FixedDataAccessReference.owner_subject == principal.subject,
                    FixedDataAccessReference.workspace_key == "",
                )
            )
            if existing:
                if existing.shared != shared or existing.label != label:
                    raise CatalogValidationError("已登记引用的标签与共享范围不能隐式改变。")
                return existing.id
            reference = FixedDataAccessReference(
                item_code=item_code,
                version_id=version_id,
                label=label,
                owner_subject=principal.subject,
                shared=shared,
            )
            session.add(reference)
            session.flush()
            return reference.id

    def list_versions(
        self,
        principal: CatalogPrincipal,
        item_code: str,
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        self._require(principal)
        StandardDataCatalog().get_item(item_code)
        self._limit(limit)
        scope = self._scope(principal, {"operation": "list", "item": item_code, "limit": limit})
        after = self._decode(cursor, scope) if cursor else ""
        with self._sessions() as session:
            refs = session.scalars(
                select(FixedDataAccessReference)
                .where(
                    FixedDataAccessReference.item_code == item_code,
                    or_(
                        FixedDataAccessReference.shared.is_(True),
                        FixedDataAccessReference.owner_subject == principal.subject,
                    ),
                    FixedDataAccessReference.id > after,
                )
                .order_by(FixedDataAccessReference.id)
                .limit(limit + 1)
            ).all()
            return {
                "items": [self._reference(r) for r in refs[:limit]],
                "next_cursor": self._encode(scope, refs[limit - 1].id)
                if len(refs) > limit
                else None,
            }

    def describe(self, principal: CatalogPrincipal, reference_id: str) -> dict[str, Any]:
        ref = self._authorized(principal, reference_id)
        if ref.input_versions_json is not None:
            detail = self._call(
                lambda: self._gateway.describe_data_version(
                    ref.version_id, workspace_key=ref.workspace_key, expanded=True
                )
            )
        elif ref.workspace_key:
            detail = self._call(
                lambda: self._gateway.describe_data_version(
                    ref.version_id, workspace_key=ref.workspace_key
                )
            )
        else:
            detail = self._call(lambda: self._gateway.describe_data_version(ref.version_id))
        return {"reference": self._reference(ref), **asdict(detail)}

    def preview(
        self,
        principal: CatalogPrincipal,
        reference_id: str,
        request: QuantFixedDataQuery | Callable[[str], QuantFixedDataQuery],
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        ref = self._authorized(principal, reference_id)
        self._limit(limit)
        if callable(request):
            request = request(ref.version_id)
        if request.version_id != ref.version_id:
            raise CatalogValidationError("查询必须绑定已授权引用的精确版本。")
        scope = self._scope(
            principal,
            {
                "operation": "preview",
                "reference": reference_id,
                "query": asdict(request),
                "limit": limit,
            },
        )
        position = self._decode(cursor, scope) if cursor else "0"
        if not position.isdecimal() or not 0 <= int(position) < 2000:
            raise CatalogCursorError("分页游标无效，请重新查询。")
        offset = int(position)
        result = self._call(
            lambda: self._gateway.query_data_version(
                replace(
                    request,
                    workspace_key=ref.workspace_key,
                    expanded=ref.input_versions_json is not None,
                )
            )
        )
        if offset and offset >= len(result.rows):
            raise CatalogCursorError("分页位置超出固定查询结果。")
        end = offset + limit
        return {
            "version_id": result.version_id,
            "query_hash": result.query_hash,
            "columns": result.columns,
            "rows": [dict(r) for r in result.rows[offset:end]],
            "total_rows": len(result.rows),
            "offset": offset,
            "next_cursor": self._encode(scope, str(end)) if end < len(result.rows) else None,
            "scanned_rows": result.scanned_rows,
            "scanned_partitions": result.scanned_partitions,
            "source_identity": result.source_identity,
        }

    def _authorized(
        self, principal: CatalogPrincipal, reference_id: str
    ) -> FixedDataAccessReference:
        self._require(principal)
        with self._sessions() as session:
            reference = visible_fixed_data_reference(session, principal.subject, reference_id)
            if reference is None:
                raise CatalogNotFoundError("固定数据引用不存在或不可见。")
            session.expunge(reference)
            return reference

    @staticmethod
    def _reference(ref: FixedDataAccessReference) -> dict[str, Any]:
        return {
            "id": ref.id,
            "item_code": ref.item_code,
            "version_id": ref.version_id,
            "label": ref.label,
            "shared": ref.shared,
            "registered_at": ref.registered_at,
            "prepared_assets": sorted(json.loads(ref.input_versions_json))
            if ref.input_versions_json is not None
            else None,
        }

    @staticmethod
    def _require(principal: CatalogPrincipal) -> None:
        if not principal.roles & _READ_ROLES:
            raise CatalogPermissionDeniedError("当前主体无权浏览固定数据。")

    @staticmethod
    def _limit(limit: int) -> None:
        if isinstance(limit, bool) or not 1 <= limit <= 50:
            raise CatalogValidationError("每页行数须在 1 至 50 之间。")

    @staticmethod
    def _call[T](operation: Callable[[], T]) -> T:
        try:
            return operation()
        except QuantGatewayInputError as error:
            raise CatalogValidationError(str(error)) from error
        except QuantGatewayArtifactError as error:
            raise FixedDataCorruptionError(str(error)) from error
        except QuantGatewayError as error:
            raise CatalogServiceUnavailableError(
                "固定数据读取暂不可用，请核对受管目录与源码环境。"
            ) from error

    def _scope(self, principal: CatalogPrincipal, values: dict[str, Any]) -> str:
        payload = json.dumps(
            {"subject": principal.subject, "roles": sorted(principal.roles), **values},
            sort_keys=True,
            default=str,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def _encode(self, scope: str, position: str) -> str:
        payload = f"v1:{scope}:{position}".encode()
        signature = hmac.digest(self._secret, payload, "sha256")
        return base64.urlsafe_b64encode(payload + b"." + signature).decode()

    def _decode(self, cursor: str, scope: str) -> str:
        try:
            if len(cursor) > 2048:
                raise ValueError
            raw = base64.b64decode(cursor, altchars=b"-_", validate=True)
            payload, signature = raw[:-33], raw[-32:]
            if raw[-33:-32] != b"." or not hmac.compare_digest(
                signature,
                hmac.digest(self._secret, payload, "sha256"),
            ):
                raise ValueError
            version, actual_scope, position = payload.decode().split(":")
            if version != "v1" or actual_scope != scope or not position:
                raise ValueError
            return position
        except (ValueError, UnicodeError) as error:
            raise CatalogCursorError(
                "分页游标失效或不属于当前账号、版本和查询，请重新查询。"
            ) from error
