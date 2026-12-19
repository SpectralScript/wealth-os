"""本地研究专用的沪深一分钟压缩文件准入与冻结。"""

import hashlib
import json
import re
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq
from wealth_quant._core import china_day_end
from wealth_quant.data.definitions.microstructure import (
    MICROSTRUCTURE_SPECS,
    MINUTE_BARS,
    SESSION_MINUTES,
)

BASE = (
    Path(__file__).resolve().parents[2]
    / "wealth-quant/var/data/external/user-provided/cn-equity-1min/2026"
)
BINDING = "9d3be8e4db36d85729b5d4e53f999e1d115597b4afa107159f1cf51fe258d14a"
SOURCE = "local-user-cn-equity-1min-2026"
PURPOSE = "volume-leader-minute-replay"
HEADER = b"datetime,code,name,open,close,high,low,volume,amount,pct_chg,amplitude"
SCHEMA = MICROSTRUCTURE_SPECS[MINUTE_BARS].schema
DEST = BASE / MINUTE_BARS / "v1"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def admitted(purpose, enabled=True):
    if not enabled or purpose != PURPOSE:
        raise PermissionError("仅允许本地成交量策略历史检验")
    path = BASE / "archives.json"
    if sha(path) != BINDING:
        raise ValueError("原始文件登记摘要不符")
    return json.loads(path.read_bytes())


def write(path, obj):
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2))
    tmp.replace(path)


def process(row):
    path = BASE / "raw" / row["archive"]
    if row not in admitted(PURPOSE) or sha(path) != row["sha256"]:
        raise ValueError("压缩包指纹不符")
    month = path.stem[-7:]
    folder = DEST / ("month=" + month)
    folder.mkdir(parents=True, exist_ok=True)
    done = folder / "verified.json"
    if done.exists():
        rec = json.loads(done.read_bytes())
        if all(sha(folder / r["file"]) == r["sha256"] for r in rec):
            return rec
        raise ValueError("固定分区指纹变化")
    with zipfile.ZipFile(path) as z:
        by = defaultdict(dict)
        for ent in z.infolist():
            n = ent.filename
            if n.startswith("__MACOSX/") or not n.endswith(".csv"):
                continue
            m = re.fullmatch(r"[^/]+/(\d{8})_1min */((?:sh|sz)\d{6})\.csv", n)
            if not m or ent.file_size > 1000000:
                raise ValueError(n)
            d, code = m.groups()
            if code in by[d] or not d.startswith(month.replace("-", "")):
                raise ValueError(n)
            by[d][code] = ent
        results = []
        for ds, entries in sorted(by.items()):
            dt = date.fromisoformat(ds)
            file = folder / f"cn-equity-1min-{dt}.parquet"
            meta = file.with_suffix(".json")
            if meta.exists():
                rec = json.loads(meta.read_bytes())
                if file.exists() and sha(file) == rec["sha256"]:
                    results.append(rec)
                    continue
                raise ValueError(str(file))
            tmp = file.with_suffix(".part")
            codes = sorted(entries)
            total = bad = empty = missing = 0
            with pq.ParquetWriter(
                tmp, SCHEMA, compression="zstd", compression_level=3
            ) as writer:
                for i in range(0, len(codes), 650):
                    buf = bytearray(HEADER + b"\n")
                    idx = []
                    for code in codes[i : i + 650]:
                        raw = z.read(entries[code]).removeprefix(b"\xef\xbb\xbf")
                        h, _, body = raw.partition(b"\n")
                        if h.strip() != HEADER:
                            raise ValueError((ds, code, h))
                        body = body.rstrip(b"\r\n") + b"\n"
                        if not body.strip():
                            empty += 1
                            continue
                        buf.extend(body)
                        idx.extend([code] * body.count(b"\n"))
                    if not idx:
                        continue
                    c = pl.col
                    x = pl.read_csv(
                        bytes(buf),
                        columns=[
                            "datetime",
                            "code",
                            "open",
                            "high",
                            "low",
                            "close",
                            "volume",
                            "amount",
                        ],
                        schema_overrides={
                            k: pl.Float64
                            for k in (
                                "open",
                                "high",
                                "low",
                                "close",
                                "volume",
                                "amount",
                            )
                        },
                    )
                    if not x["code"].equals(pl.Series(idx)):
                        raise ValueError(("代码不匹配", ds, code))
                    time = (
                        c("datetime")
                        .str.replace_all("/", "-")
                        .str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S", strict=False)
                    )
                    x = x.with_columns(
                        pl.coalesce(
                            time,
                            c("datetime")
                            .str.replace_all("/", "-")
                            .str.strptime(pl.Datetime, "%Y-%m-%d %H:%M", strict=False),
                        ).alias("local")
                    )
                    t = c("local")
                    valid = (
                        (t.dt.date() == dt)
                        & (t.dt.second() == 0)
                        & (t.dt.hour().cast(pl.Int32) * 60 + t.dt.minute()).is_in(
                            sorted(SESSION_MINUTES)
                        )
                    )
                    if not x.select(valid.fill_null(False).all()).item():
                        raise ValueError(
                            (
                                "时段异常",
                                ds,
                                x.filter(~valid.fill_null(False)).head(2).rows(),
                            )
                        )
                    x = x.sort("code", "local")
                    if x.select(
                        ((t == t.shift()) & (c("code") == c("code").shift())).any()
                    ).item():
                        raise ValueError(("重复分钟", ds))
                    o, h, l, k, v, a = map(
                        c, ["open", "high", "low", "close", "volume", "amount"]
                    )
                    ok = (
                        (l > 0)
                        & (h >= l)
                        & o.is_between(l, h)
                        & k.is_between(l, h)
                        & pl.all_horizontal([e.is_finite() for e in (o, h, l, k)])
                    ).fill_null(False)
                    vol_ok = (
                        (v >= 0)
                        & (a >= 0)
                        & v.is_finite()
                        & a.is_finite()
                        & ((v == 0) == (a == 0))
                    ).fill_null(False)
                    bad += x.select((~ok).sum()).item()
                    missing += x.select((~vol_ok).sum()).item()
                    y = x.select(
                        (
                            c("code").str.slice(2)
                            + "."
                            + c("code").str.slice(0, 2).str.to_uppercase()
                        ).alias("symbol"),
                        pl.lit(dt).alias("trade_date"),
                        t.dt.replace_time_zone("Asia/Shanghai")
                        .dt.convert_time_zone("UTC")
                        .alias("minute_end_at"),
                        *[
                            pl.when(ok).then(c(n)).alias(n)
                            for n in ("open", "high", "low", "close")
                        ],
                        pl.when(vol_ok).then(v * 100).alias("volume"),
                        pl.when(vol_ok).then(a).alias("turnover"),
                        pl.lit(china_day_end(dt)).alias("known_at"),
                    )
                    total += len(y)
                    writer.write_table(y.to_arrow().cast(SCHEMA))
            if not total:
                raise ValueError(ds)
            tmp.replace(file)
            rec = {
                "date": str(dt),
                "file": file.name,
                "sha256": sha(file),
                "source": row["sha256"],
                "symbols": len(codes),
                "rows": total,
                "invalid_price": bad,
                "invalid_volume": missing,
                "empty": empty,
            }
            write(meta, rec)
            results.append(rec)
            print(ds, total, bad, missing, empty, flush=True)
        write(done, results)
        return results


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        days = [r for batch in pool.map(process, admitted(PURPOSE)) for r in batch]
    if len(days) != 228 or len({r["date"] for r in days}) != 228:
        raise ValueError("交易日覆盖异常")
    write(
        DEST / "snapshot.json",
        {
            "source": SOURCE,
            "contract": MINUTE_BARS,
            "binding": BINDING,
            "purpose": PURPOSE,
            "adapter": sha(Path(__file__)),
            "timezone": "Asia/Shanghai",
            "volume": "原始手数乘100，源精度为手",
            "price": "元，原始价格",
            "turnover": "元",
            "known_at": "历史日终快照，分钟结束时间仅用于历史成交重放",
            "days": days,
        },
    )
    print("总行数", sum(x["rows"] for x in days))
