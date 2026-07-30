"""建立 compiled catalog revision 登记与激活历史。

Revision ID: 20260729_0104
Revises: 20260729_0103
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0104"
down_revision: str | None = "20260729_0103"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_table(
        "catalog_revisions",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("catalog_hash", sa.String(71), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("artifact", sa.JSON(), nullable=False),
        sa.Column("assets", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'registered'"),
            nullable=False,
        ),
        sa.Column("previous_revision_id", sa.String(36)),
        sa.Column("created_by", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_by", sa.String(160)),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("superseded_by", sa.String(160)),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "revision >= 1",
            name="ck_catalog_revisions_revision_positive",
        ),
        sa.CheckConstraint(
            "schema_version >= 1",
            name="ck_catalog_revisions_schema_version_positive",
        ),
        sa.CheckConstraint(
            "catalog_hash LIKE 'sha256:%' AND length(catalog_hash) = 71",
            name="ck_catalog_revisions_catalog_hash_format",
        ),
        sa.CheckConstraint(
            "status IN ('registered', 'active', 'superseded')",
            name="ck_catalog_revisions_status",
        ),
        sa.CheckConstraint(
            "(status = 'registered' AND activated_by IS NULL AND activated_at IS NULL "
            "AND superseded_by IS NULL AND superseded_at IS NULL) "
            "OR (status = 'active' AND activated_by IS NOT NULL "
            "AND activated_at IS NOT NULL AND superseded_by IS NULL "
            "AND superseded_at IS NULL) "
            "OR (status = 'superseded' AND activated_by IS NOT NULL "
            "AND activated_at IS NOT NULL AND superseded_by IS NOT NULL "
            "AND superseded_at IS NOT NULL)",
            name="ck_catalog_revisions_lifecycle_audit",
        ),
        sa.CheckConstraint(
            "length(created_by) BETWEEN 1 AND 160 "
            "AND (activated_by IS NULL OR length(activated_by) BETWEEN 1 AND 160) "
            "AND (superseded_by IS NULL OR length(superseded_by) BETWEEN 1 AND 160)",
            name="ck_catalog_revisions_actor_refs",
        ),
        sa.CheckConstraint(
            "activated_at IS NULL OR activated_at >= created_at",
            name="ck_catalog_revisions_activation_time_order",
        ),
        sa.CheckConstraint(
            "superseded_at IS NULL OR superseded_at >= activated_at",
            name="ck_catalog_revisions_superseded_time_order",
        ),
        sa.CheckConstraint(
            "json_array_length(assets) > 0",
            name="ck_catalog_revisions_assets_non_empty",
        ),
        sa.ForeignKeyConstraint(
            ["previous_revision_id"],
            [f"{SCHEMA}.catalog_revisions.id"],
            name="fk_catalog_revisions_previous",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_catalog_revisions"),
        sa.UniqueConstraint(
            "revision",
            name="uq_catalog_revisions_revision",
        ),
        sa.UniqueConstraint(
            "catalog_hash",
            name="uq_catalog_revisions_catalog_hash",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "uq_catalog_revisions_active",
        "catalog_revisions",
        ["status"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "uq_catalog_revisions_registered",
        "catalog_revisions",
        ["status"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status = 'registered'"),
        sqlite_where=sa.text("status = 'registered'"),
    )
    _create_guards()


def downgrade() -> None:
    _drop_guards()
    op.drop_index(
        "uq_catalog_revisions_registered",
        table_name="catalog_revisions",
        schema=SCHEMA,
    )
    op.drop_index(
        "uq_catalog_revisions_active",
        table_name="catalog_revisions",
        schema=SCHEMA,
    )
    op.drop_table("catalog_revisions", schema=SCHEMA)


def _create_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.protect_catalog_revision()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION
                        'CatalogRevision 是不可变部署历史，不能删除';
                END IF;
                IF OLD.status = 'registered'
                   AND NEW.status = 'active'
                   AND NEW.activated_by IS NOT NULL
                   AND NEW.activated_at IS NOT NULL
                   AND (
                       to_jsonb(NEW) - ARRAY['status', 'activated_by', 'activated_at']
                   ) IS NOT DISTINCT FROM (
                       to_jsonb(OLD) - ARRAY['status', 'activated_by', 'activated_at']
                   ) THEN
                    RETURN NEW;
                END IF;
                IF OLD.status = 'active'
                   AND NEW.status = 'superseded'
                   AND NEW.superseded_by IS NOT NULL
                   AND NEW.superseded_at IS NOT NULL
                   AND (
                       to_jsonb(NEW) - ARRAY['status', 'superseded_by', 'superseded_at']
                   ) IS NOT DISTINCT FROM (
                       to_jsonb(OLD) - ARRAY['status', 'superseded_by', 'superseded_at']
                   ) THEN
                    RETURN NEW;
                END IF;
                RAISE EXCEPTION
                    'CatalogRevision compiled artifact 不可改写且状态转移必须单向';
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_catalog_revisions_protect
            BEFORE UPDATE OR DELETE ON {SCHEMA}.catalog_revisions
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.protect_catalog_revision()
            """
        )
    elif dialect == "sqlite":
        op.execute(
            """
            CREATE TRIGGER trg_catalog_revisions_no_delete
            BEFORE DELETE ON catalog_revisions
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'CatalogRevision 是不可变部署历史，不能删除'
                );
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_catalog_revisions_protect_update
            BEFORE UPDATE ON catalog_revisions
            WHEN NOT (
                (
                    OLD.status = 'registered'
                    AND NEW.status = 'active'
                    AND NEW.activated_by IS NOT NULL
                    AND NEW.activated_at IS NOT NULL
                    AND NEW.superseded_by IS OLD.superseded_by
                    AND NEW.superseded_at IS OLD.superseded_at
                )
                OR (
                    OLD.status = 'active'
                    AND NEW.status = 'superseded'
                    AND NEW.superseded_by IS NOT NULL
                    AND NEW.superseded_at IS NOT NULL
                    AND NEW.activated_by IS OLD.activated_by
                    AND NEW.activated_at IS OLD.activated_at
                )
            )
            OR NEW.id IS NOT OLD.id
            OR NEW.revision IS NOT OLD.revision
            OR NEW.catalog_hash IS NOT OLD.catalog_hash
            OR NEW.schema_version IS NOT OLD.schema_version
            OR NEW.artifact IS NOT OLD.artifact
            OR NEW.assets IS NOT OLD.assets
            OR NEW.previous_revision_id IS NOT OLD.previous_revision_id
            OR NEW.created_by IS NOT OLD.created_by
            OR NEW.created_at IS NOT OLD.created_at
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'CatalogRevision compiled artifact 不可改写且状态转移必须单向'
                );
            END
            """
        )


def _drop_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_catalog_revisions_protect ON {SCHEMA}.catalog_revisions"
        )
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_catalog_revision()")
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_catalog_revisions_protect_update")
        op.execute("DROP TRIGGER IF EXISTS trg_catalog_revisions_no_delete")
