"""按来源和交易日保存市场股票聚类结果及其固定输入。"""

from datetime import date, datetime

from sqlalchemy import DateTime, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StockClusterSnapshot(Base):
    __tablename__ = "stock_cluster_snapshots"

    source_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    trade_date: Mapped[date] = mapped_column(primary_key=True)
    algorithm_version: Mapped[int] = mapped_column(primary_key=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    input_hash: Mapped[str] = mapped_column(String(71))
    inputs: Mapped[bytes] = mapped_column(LargeBinary)
    results: Mapped[bytes] = mapped_column(LargeBinary)
