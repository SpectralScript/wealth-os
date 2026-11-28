"""研究项目和引用的宿主契约。"""

import re
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints

from app.domain.research_validation import ResearchBacktestTrace
from app.domain.strategy_applications import FixedFields
from app.domain.strategy_versions import Hash
from app.domain.strategy_watch import StrategyWatchSelection

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
ProjectText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
Operation = Literal["factor.evaluate", "strategy.run", "backtest.fixed"]
ReferenceKind = Literal["zotero", "obsidian", "quant"]
ReferenceState = Literal["unverified", "available", "unavailable", "withdrawn"]
QUANT_OPERATIONS = ("factor.evaluate", "strategy.run", "backtest.fixed")


def material_uri(value: str) -> str:
    """仅接受本地 Zotero 条目或附件定位和 Obsidian 库内笔记定位。"""
    try:
        if any(ord(character) < 32 for character in value):
            raise ValueError
        parsed = urlsplit(value)
        query = parse_qs(
            parsed.query, strict_parsing=True, keep_blank_values=True, max_num_fields=2
        )
        if parsed.fragment or any(len(values) != 1 for values in query.values()):
            raise ValueError
        if parsed.scheme == "zotero":
            if not re.fullmatch(r"/library/items/[A-Za-z0-9]{1,32}", parsed.path):
                raise ValueError
            if parsed.netloc == "select" and not query:
                return f"zotero://select{parsed.path}"
            if parsed.netloc == "open-pdf" and set(query) <= {"page"}:
                page = query.get("page", [""])[0]
                if "page" not in query or re.fullmatch(r"[1-9][0-9]{0,4}", page):
                    suffix = f"?page={page}" if page else ""
                    return f"zotero://open-pdf{parsed.path}{suffix}"
        if (
            parsed.scheme == "obsidian"
            and parsed.netloc == "open"
            and not parsed.path
            and set(query) == {"vault", "file"}
        ):
            vault, note = query["vault"][0], query["file"][0]
            if (
                0 < len(vault.strip()) <= 100
                and len(note) <= 400
                and not any(c in vault + note for c in ("\\", ":", "%"))
                and not any(ord(c) < 32 for c in vault + note)
                and "/" not in vault
                and all(part not in {"", ".", ".."} for part in note.split("/"))
            ):
                uri = "obsidian://open?" + urlencode(
                    {"vault": vault, "file": note}, quote_via=quote
                )
                if len(uri) <= 1600:
                    return uri
    except ValueError:
        pass
    raise ValueError("请填写 Zotero 条目或 PDF 定位链接，或 Obsidian 库内笔记链接。")


class ResearchProjectCreate(FixedFields):
    title: ShortText
    focus: ShortText
    question: Annotated[ProjectText, StringConstraints(min_length=1)]
    scope: ProjectText = ""
    strategy_origin: StrategyWatchSelection | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class ResearchProjectRead(ResearchProjectCreate):
    id: UUID
    created_at: datetime
    can_manage: bool


class ResearchProjectPage(FixedFields):
    items: list[ResearchProjectRead]
    next_cursor: UUID | None


class ResearchMaterialCreate(FixedFields):
    kind: Literal["zotero", "obsidian"]
    title: ShortText
    uri: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1600)]
    known_at: AwareDatetime


class ResearchQuantCreate(FixedFields):
    kind: Literal["quant"]
    title: ShortText
    run_id: UUID


ResearchReferenceCreate = Annotated[
    ResearchMaterialCreate | ResearchQuantCreate, Field(discriminator="kind")
]


class ResearchMaterialAvailability(FixedFields):
    available: bool


class ResearchResultIdentity(FixedFields):
    operation: Operation
    artifact_hash: Hash
    known_at: datetime
    backtest: ResearchBacktestTrace | None = Field(default=None, exclude=True)


class ResearchReferenceRead(FixedFields):
    id: UUID
    kind: ReferenceKind
    title: ShortText
    known_at: datetime
    created_at: datetime
    state: ReferenceState
    state_updated_at: datetime | None = None
    uri: str | None = None
    run_id: UUID | None = None
    operation: Operation | None = None
    artifact_hash: Hash | None = None
    backtest: ResearchBacktestTrace | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class ResearchReferencePage(FixedFields):
    items: list[ResearchReferenceRead]
    next_cursor: UUID | None
