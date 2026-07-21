from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import NewsArticle, User
from app.schemas.news import NewsArticleRead
from app.services.news import get_news_article, list_news_articles

router = APIRouter(prefix="/news", tags=["news"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
ImportanceMin = Annotated[int | None, Query(ge=0, le=10)]
SearchQuery = Annotated[str | None, Query(min_length=2, max_length=100)]


@router.get(
    "/articles",
    response_model=list[NewsArticleRead],
    summary="列出新闻公告",
    description="返回认证用户可查看的新闻公告，可按证券和事件条件筛选。",
)
def get_news_articles(
    current_user: CurrentUser,
    db: DbSession,
    market: str | None = None,
    symbol: str | None = None,
    event_type: str | None = None,
    importance_min: ImportanceMin = None,
    q: SearchQuery = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[NewsArticle]:
    _ = current_user
    return list_news_articles(
        db,
        market=market,
        symbol=symbol,
        event_type=event_type,
        importance_min=importance_min,
        query=q,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/articles/{article_id}",
    response_model=NewsArticleRead,
    summary="查看新闻公告详情",
    description="返回单篇新闻公告、来源、原文档和关联证券。",
)
def get_news_article_detail(
    article_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> NewsArticle:
    _ = current_user
    article = get_news_article(db, article_id)
    if article is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该新闻公告。")
    return article
