"""冻结用户指定的沪深年包，按月份及证券代码段分片，避免落地百 GB 的 CSV。"""

import json
import re
import shutil
import traceback
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import import_cn_minute as src
import polars as pl
import pyarrow.parquet as pq

BINDINGS = {
    2021: "a9053c820e312b08d7bcf53f082d17aae7c54902a5e14b8ecad0912caee04084",
    2022: "b4a6c4d9952cfc25c8acccace17debdbba7a70a0343839da57f822068ef07aa3",
    2023: "9339ecef3252b4fe063e67054672b8fb0e3a9dc0929e042baae2008682efb89d",
    2024: "7c89452beb13e26f38edf719fc10d965e8572ae81dbdd4fbf4de915483d698a1",
    2025: "74433a679822dd3de56c6e9a437c3e00a1a5dd70fb7c70086a0ca30876c0e038",
}
ROOT = src.BASE.parent
CALENDAR = (
    Path(__file__).resolve().parents[1]
    / "apps/api/.cache/volume-backtest/calendar.parquet"
)


def archive(y, purpose, enabled=True):
    if not enabled or purpose != src.PURPOSE or y not in BINDINGS:
        raise PermissionError("未授权的年包用途或范围")
    root = ROOT / str(y)
    meta = root / "archives.json"
    if src.sha(meta) != BINDINGS[y]:
        raise ValueError("年包登记指纹不符")
    (r,) = json.loads(meta.read_bytes())
    return root / "raw" / r["archive"], r["sha256"]


def dataset(y):
    return ROOT / str(y) / src.MINUTE_BARS / "v1"


def parse(raw, code, y):
    header, _, _ = raw.removeprefix(b"\xef\xbb\xbf").partition(b"\n")
    if header.strip() != src.HEADER:
        raise ValueError((code, header))
    fields = ["open", "high", "low", "close", "volume", "amount"]
    x = pl.read_csv(
        raw,
        columns=["datetime", "code", *fields],
        schema_overrides={n: pl.Float64 for n in fields},
        infer_schema_length=0,
    )
    if x.is_empty() or x["code"].null_count() or not (x["code"] == code).all():
        raise ValueError((y, code, "代码或文件内容异常"))
    c = pl.col
    x = x.select(
        c("datetime").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S").alias("t"),
        *[c(k).cast(pl.Float64) for k in fields],
    )
    if not x["t"].is_sorted():
        x = x.sort("t")
    if x["t"].n_unique() != x.height:
        x = x.unique(maintain_order=True)
        if x["t"].n_unique() != x.height:
            raise ValueError(
                (
                    code,
                    "同分钟存在冲突",
                    x.filter(x["t"].is_duplicated()).head(4).rows(),
                )
            )
    if x["t"].null_count():
        raise ValueError((code, "重复时间或空时间"))
    return x.with_columns(pl.lit(code[2:] + "." + code[:2].upper()).alias("symbol"))


def normalize(x, calendar):
    c = pl.col
    t = c("t")
    valid = (t.dt.second() == 0) & (
        t.dt.hour().cast(pl.Int32) * 60 + t.dt.minute()
    ).is_in(sorted(src.SESSION_MINUTES))
    if (
        not x.select(valid.all()).item()
        or not set(x["t"].dt.date().unique().to_list()) <= calendar
    ):
        raise ValueError("分钟不属于对应交易日或时段")
    o, h, l, k, v, a = map(c, ["open", "high", "low", "close", "volume", "amount"])
    ok = (
        (l > 0)
        & (h >= l)
        & o.is_between(l, h)
        & k.is_between(l, h)
        & pl.all_horizontal([e.is_finite() for e in (o, h, l, k)])
    ).fill_null(False)
    vk = (
        (v >= 0) & (a >= 0) & v.is_finite() & a.is_finite() & ((v == 0) == (a == 0))
    ).fill_null(False)
    return x.select(
        "symbol",
        t.dt.date().alias("trade_date"),
        t.dt.replace_time_zone("Asia/Shanghai")
        .dt.convert_time_zone("UTC")
        .alias("minute_end_at"),
        *[pl.when(ok).then(c(n)).alias(n) for n in ("open", "high", "low", "close")],
        pl.when(vk).then(v * 100).alias("volume"),
        pl.when(vk).then(a).alias("turnover"),
        (t.dt.truncate("1d") + pl.duration(days=1, microseconds=-1))
        .dt.replace_time_zone("Asia/Shanghai")
        .dt.convert_time_zone("UTC")
        .alias("known_at"),
    )


def run(y):
    path, digest = archive(y, src.PURPOSE)
    dest = dataset(y)
    dest.mkdir(exist_ok=True, parents=True)
    if src.sha(path) != digest:
        raise ValueError("年包内容变化")
    cal = {d for d in pl.read_parquet(CALENDAR)["date"] if d.year == y}
    parts = []
    stats = []
    with zipfile.ZipFile(path) as z:
        names = sorted(
            n
            for n in z.namelist()
            if n.endswith(".csv") and not n.startswith("__MACOSX/")
        )
        if len(set(names)) != len(names) or not all(
            re.fullmatch(str(y) + r"_1min/(sh|sz)\d{6}_" + str(y) + r"\.csv", n)
            and z.getinfo(n).file_size < 10000000
            for n in names
        ):
            raise ValueError("年包成员异常")
        for i in range(0, len(names), 16):
            if shutil.disk_usage(dest).free < 4_000_000_000:
                raise OSError("剩余空间不足")
            check = dest / f"batch-{i:05}.json"
            if check.exists() and json.loads(check.read_bytes()).get("schema") == 2:
                r = json.loads(check.read_bytes())
                if r["source"] != digest or not all(
                    src.sha(dest / p["file"]) == p["sha256"] for p in r["parts"]
                ):
                    raise ValueError("分片校验失败")
                parts.extend(r["parts"])
                stats.extend(r["stats"])
                continue
            frames = [parse(z.read(n), Path(n).name[:8], y) for n in names[i : i + 16]]
            frame = normalize(pl.concat(frames, rechunk=True), cal)
            if frame["open"].null_count() > frame.height * 0.2:
                raise ValueError((y, i, "无效价格占比异常"))
            del frames
            sub = []
            counts = (
                frame.group_by("trade_date", "symbol")
                .agg(
                    pl.len().alias("rows"),
                    pl.col("open").null_count().alias("bad"),
                    pl.col("volume").null_count().alias("unknown"),
                )
                .group_by("trade_date")
                .agg(
                    pl.len().alias("symbols"),
                    pl.col("rows").sum(),
                    pl.col("bad").sum(),
                    pl.col("unknown").sum(),
                    (pl.col("rows") != 241).sum().alias("short"),
                )
                .with_columns(pl.col("trade_date").cast(pl.String))
                .to_dicts()
            )
            for m, g in (
                frame.with_columns(pl.col("trade_date").dt.month().alias("month"))
                .partition_by("month", as_dict=True, include_key=False)
                .items()
            ):
                month = f"{y}-{m[0]:02}"
                file = (
                    dest / ("month=" + month) / f"cn-equity-1min-{month}-{i:05}.parquet"
                )
                file.parent.mkdir(exist_ok=True)
                tmp = file.with_suffix(".part")
                pq.write_table(
                    g.to_arrow().cast(src.SCHEMA),
                    tmp,
                    compression="zstd",
                    compression_level=2,
                )
                tmp.replace(file)
                sub.append(
                    {
                        "file": str(file.relative_to(dest)),
                        "sha256": src.sha(file),
                        "rows": g.height,
                        "first": names[i].split("/")[1][:8],
                        "last": names[min(i + 15, len(names) - 1)].split("/")[1][:8],
                    }
                )
            del g, frame
            src.write(
                check, {"schema": 2, "source": digest, "parts": sub, "stats": counts}
            )
            parts.extend(sub)
            stats.extend(counts)
            if i % 160 == 0:
                print(y, i, len(names), flush=True)
    days = pl.DataFrame(stats).group_by("trade_date").sum().sort("trade_date")
    if set(days["trade_date"]) != {str(d) for d in cal}:
        raise ValueError("年包交易日覆盖异常")
    src.write(
        dest / "snapshot.json",
        {
            "source": "local-user-cn-equity-1min-" + str(y),
            "binding": BINDINGS[y],
            "contract": src.MINUTE_BARS,
            "purpose": src.PURPOSE,
            "raw": digest,
            "adapter": src.sha(Path(__file__)),
            "timezone": "Asia/Shanghai",
            "volume": "原始手数乘100，源精度为手",
            "turnover": "元",
            "price": "原始价，元",
            "known_at": "历史日终，分钟结束时间限历史回放",
            "symbols": len(names),
            "days": days.to_dicts(),
            "parts": parts,
        },
    )
    print(y, "完成", days.sum().rows(), flush=True)


def process(y):
    try:
        run(y)
    except Exception:
        print(y, traceback.format_exc(), flush=True)
        raise


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool:
        list(pool.map(process, BINDINGS))
