import argparse
import json
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.session import engine_kwargs
from app.models import ResearchRun, User
from app.research.qlib_factor_converter import (
    ExternalCategoricalControlDefinition,
    ExternalFactorDefinition,
    QlibFactorConversionError,
    convert_qlib_factor_frame,
    read_qlib_factor_frame,
)
from app.services.external_factor_artifacts import (
    ExternalFactorArtifactError,
    attach_external_factor_artifact,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "把 Qlib DataFrame 导出的 CSV/Parquet 转为正式因子制品，并附加到批准前的研究运行。"
        )
    )
    parser.add_argument("--input-file", required=True, help="Qlib CSV 或 Parquet 文件。")
    parser.add_argument(
        "--factor-config",
        required=True,
        help="因子列配置 JSON；每项包含 code、source_column、name、formula。",
    )
    parser.add_argument("--research-run-id", required=True, help="待复核研究运行 ID。")
    parser.add_argument("--owner-email", required=True, help="研究运行所有者邮箱。")
    parser.add_argument("--market", required=True, help="市场代码，例如 CN、HK、US。")
    parser.add_argument("--date-column", default="datetime")
    parser.add_argument("--symbol-column", default="instrument")
    parser.add_argument("--forward-return-column", default="label")
    parser.add_argument(
        "--weight-column",
        default=None,
        help="可选的正数截面回归权重列；不提供时使用等权。",
    )
    parser.add_argument(
        "--industry-column",
        default=None,
        help="可选的行业分类列；导入后必须在研究复核中确认。",
    )
    parser.add_argument(
        "--industry-scheme",
        default="QLIB_EXTERNAL_INDUSTRY",
        help="外部行业分类体系标识。",
    )
    parser.add_argument(
        "--control-config",
        default=None,
        help=(
            "可选分类控制 JSON；每项包含 code、source_column、scheme，"
            "可用于国家/地区和 point-in-time 基本面分组。"
        ),
    )
    parser.add_argument(
        "--already-zscore",
        action="store_true",
        help="不执行 MAD 去极值和横截面 zscore，仅验证输入。",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="覆盖数据库 URL；默认使用应用 DATABASE_URL。",
    )
    return parser


def load_factor_definitions(path: Path) -> list[ExternalFactorDefinition]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise QlibFactorConversionError(f"读取因子配置失败：{exc}") from exc
    if not isinstance(value, list) or not value:
        raise QlibFactorConversionError("因子配置必须是非空数组。")
    definitions: list[ExternalFactorDefinition] = []
    for item in value:
        if not isinstance(item, dict):
            raise QlibFactorConversionError("因子配置项必须是对象。")
        try:
            definitions.append(
                ExternalFactorDefinition(
                    code=str(item["code"]).strip().lower(),
                    source_column=str(item["source_column"]).strip(),
                    name=str(item["name"]).strip(),
                    formula=str(item["formula"]).strip(),
                )
            )
        except KeyError as exc:
            raise QlibFactorConversionError(f"因子配置缺少字段：{exc.args[0]}。") from None
    return definitions


def load_control_definitions(
    path: Path | None,
) -> list[ExternalCategoricalControlDefinition]:
    if path is None:
        return []
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise QlibFactorConversionError(f"读取分类控制配置失败：{exc}") from exc
    if not isinstance(value, list):
        raise QlibFactorConversionError("分类控制配置必须是数组。")
    definitions: list[ExternalCategoricalControlDefinition] = []
    for item in value:
        if not isinstance(item, dict):
            raise QlibFactorConversionError("分类控制配置项必须是对象。")
        try:
            definitions.append(
                ExternalCategoricalControlDefinition(
                    code=str(item["code"]).strip().lower(),
                    source_column=str(item["source_column"]).strip(),
                    scheme=str(item["scheme"]).strip().upper(),
                )
            )
        except KeyError as exc:
            raise QlibFactorConversionError(f"分类控制配置缺少字段：{exc.args[0]}。") from None
    return definitions


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    settings = get_settings()
    database_url = args.database_url or settings.database_url
    engine = create_engine(database_url, **engine_kwargs(database_url))
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    try:
        frame = read_qlib_factor_frame(Path(args.input_file))
        definitions = load_factor_definitions(Path(args.factor_config))
        control_definitions = load_control_definitions(
            Path(args.control_config) if args.control_config else None
        )
        with session_local() as db:
            user = db.scalar(select(User).where(User.email == args.owner_email))
            if user is None:
                raise ExternalFactorArtifactError("未找到所有者账号。")
            research_run = db.scalar(
                select(ResearchRun).where(
                    ResearchRun.id == args.research_run_id,
                    ResearchRun.owner_user_id == user.id,
                )
            )
            if research_run is None:
                raise ExternalFactorArtifactError("未找到该用户的研究运行。")
            identity_map = research_run.universe.get("instrument_ids_by_symbol")
            if not isinstance(identity_map, dict):
                raise ExternalFactorArtifactError("研究运行没有永久证券身份快照。")
            instrument_ids_by_symbol = {
                str(symbol): str(instrument_id)
                for symbol, instrument_id in identity_map.items()
                if instrument_id
            }
            payload = convert_qlib_factor_frame(
                frame,
                factors=definitions,
                instrument_ids_by_symbol=instrument_ids_by_symbol,
                market=args.market,
                date_column=args.date_column,
                symbol_column=args.symbol_column,
                forward_return_column=(
                    args.forward_return_column if args.forward_return_column else None
                ),
                regression_weight_column=args.weight_column,
                industry_column=args.industry_column,
                industry_scheme=args.industry_scheme,
                categorical_controls=control_definitions,
                cross_section_zscore=not args.already_zscore,
            )
            artifact = attach_external_factor_artifact(
                db,
                research_run=research_run,
                owner_user_id=user.id,
                payload=payload,
                settings=settings,
            )
            db.commit()
    except (ExternalFactorArtifactError, QlibFactorConversionError) as exc:
        parser.exit(status=1, message=f"导入失败：{exc}\n")
    print(
        "导入完成："
        f"research_run_id={args.research_run_id} "
        f"artifact_id={artifact.id} "
        f"rows={artifact.row_count} "
        f"sha256={artifact.sha256}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
