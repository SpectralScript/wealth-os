import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import User


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return session_local()


def create_user(db: Session, email: str) -> User:
    user = User(
        email=email,
        display_name="长期投资者",
        password_hash="hashed-password",
    )
    db.add(user)
    db.flush()
    return user


def test_watchlist_name_is_unique_per_user() -> None:
    from app.models import Watchlist

    with build_session() as db:
        first_user = create_user(db, "first@example.com")
        second_user = create_user(db, "second@example.com")
        db.add_all(
            [
                Watchlist(user=first_user, name="核心持仓"),
                Watchlist(user=second_user, name="核心持仓"),
            ]
        )
        db.commit()

        db.add(Watchlist(user=first_user, name="核心持仓"))
        with pytest.raises(IntegrityError):
            db.commit()


def test_watchlist_item_is_unique_by_market_symbol_in_list() -> None:
    from app.models import Watchlist, WatchlistItem

    with build_session() as db:
        user = create_user(db, "owner@example.com")
        watchlist = Watchlist(user=user, name="核心持仓")
        db.add(watchlist)
        db.flush()

        db.add(
            WatchlistItem(
                watchlist=watchlist,
                market="CN",
                symbol="600000.SS",
                note="银行观察样本",
            )
        )
        db.commit()

        db.add(
            WatchlistItem(
                watchlist=watchlist,
                market="CN",
                symbol="600000.SS",
                note="重复条目",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
