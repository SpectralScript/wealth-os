from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.source_control import SourceControlConnection


def seed_managed_source(
    db: Session,
    connector: str,
    *,
    enabled: bool = True,
) -> SourceControlConnection:
    row = SourceControlConnection(
        connector_code=connector,
        connector_revision=1,
        source_key=connector,
        name=connector,
        environment=get_settings().environment,
        credential_ref=f"public://{connector}",
        enabled=enabled,
        created_by="fixture",
        updated_by="fixture",
    )
    db.add(row)
    db.flush()
    return row
