"""宿主输入选择与冻结规则；不计算股票池、特征、标签或 Dataset。"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta


@dataclass(frozen=True)
class InputConfigurationRequest:
    name: str
    reference_id: str
    symbols: tuple[str, ...]
    start: date
    end: date
    universe: str = "explicit"
    features: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()
    required_history_mode: str = "current_restated"
    revision_view: str = "latest_within_version"
    as_of: datetime | None = None
    dependency_references: dict[str, str] = field(default_factory=dict)
    readiness_profile: str = "standard"

    def __post_init__(self) -> None:
        if self.readiness_profile not in {"standard", "complete_history"}:
            raise ValueError("请选择已准入的就绪检查策略，不能提供忽略质量的参数。")
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", self.name):
            raise ValueError("配置名称须以小写字母开头，使用小写字母、数字、下划线或短横线。")
        if not re.fullmatch(r"[a-zA-Z0-9-]{1,36}", self.reference_id):
            raise ValueError("固定版本授权引用无效。")
        if (
            not 1 <= len(self.symbols) <= 2
            or len(set(self.symbols)) != len(self.symbols)
            or any(not re.fullmatch(r"\d{6}\.(SH|SZ)", s) for s in self.symbols)
        ):
            raise ValueError("请选择 1 至 2 个不同的沪深证券代码。")
        if (
            type(self.start) is not date
            or type(self.end) is not date
            or not 0 < (self.end - self.start).days <= 31
            or (self.start.year, self.start.month)
            != ((self.end - timedelta(days=1)).year, (self.end - timedelta(days=1)).month)
            or self.end > date.today()
        ):
            raise ValueError("输入范围须为已结束、左闭右开的单月区间，至多 31 天。")
        if self.universe not in {"explicit", "research", "deployable"}:
            raise ValueError("股票池不在本轮公开定义目录。")
        for names, maximum in ((self.features, 3), (self.labels, 1)):
            if (
                len(names) > maximum
                or len(set(names)) != len(names)
                or any(not re.fullmatch(r"[a-z][a-z0-9_]{0,99}", n) for n in names)
            ):
                raise ValueError("特征或标签选择重复、超限或名称无效。")
        if self.required_history_mode not in {"complete", "current_restated"}:
            raise ValueError("历史要求无效。")
        if self.revision_view not in {"latest_within_version", "point_in_time"}:
            raise ValueError("本轮输入配置不支持该修订视图。")
        if self.revision_view == "point_in_time":
            if (
                self.required_history_mode != "complete"
                or self.as_of is None
                or self.as_of.utcoffset() is None
            ):
                raise ValueError("时点输入须明确完整历史要求和含时区的可知时点。")
        elif self.as_of is not None:
            raise ValueError("版本内最新修订不能同时指定可知时点。")
        if len(self.dependency_references) > 3 or any(
            not re.fullmatch(r"[a-z][a-z0-9_]{0,99}", k)
            or not re.fullmatch(r"[a-zA-Z0-9-]{1,36}", v)
            for k, v in self.dependency_references.items()
        ):
            raise ValueError("依赖引用须为至多三个明确的资产与授权引用绑定。")


def dataset_blockers() -> list[dict[str, str]]:
    return [
        {
            "code": "INPUT-BINDINGS",
            "owner": "WealthOS",
            "message": "该配置没有冻结完整的公共输入组，请从准备完成的依赖组另冻新配置。",
        },
        {
            "code": "INPUT-G02",
            "owner": "WealthOS",
            "message": "该旧配置未冻结日历、复权等所选依赖；请另冻已准备依赖组的新配置。",
        },
        {
            "code": "INPUT-G03",
            "owner": "WealthQuant",
            "message": "因子自动评估尚未验收与固定 Dataset 的输入桥接，因子用途须单独验收。",
        },
    ]
