"""保存宿主输入配置，并补齐既有准备引用的宿主运行来源。"""

import sqlalchemy as sa

from alembic import op

revision = "20261024_0135"
down_revision = "20261024_0134"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("fixed_data_access_references", sa.Column("preparation_run_id", sa.String(36)))
    refs = sa.table(
        "fixed_data_access_references",
        sa.column("id"),
        sa.column("workspace_key"),
        sa.column("version_id"),
        sa.column("owner_subject"),
        sa.column("preparation_run_id"),
    )
    runs = sa.table(
        "program_runs",
        sa.column("id"),
        sa.column("status"),
        sa.column("owner_user_id"),
        sa.column("result_projection", sa.JSON),
    )
    op.get_bind().execute(
        refs.update()
        .where(refs.c.workspace_key != "")
        .values(
            preparation_run_id=sa.select(runs.c.id)
            .where(
                runs.c.status == "SUCCEEDED",
                runs.c.result_projection["reference_id"].as_string() == refs.c.id,
                runs.c.result_projection["workspace_key"].as_string() == refs.c.workspace_key,
                runs.c.result_projection["version_id"].as_string() == refs.c.version_id,
                refs.c.owner_subject == sa.literal("user:") + runs.c.owner_user_id,
            )
            .order_by(runs.c.id)
            .limit(1)
            .scalar_subquery()
        )
    )
    op.create_table(
        "input_configurations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_subject", sa.String(100), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("configuration_hash", sa.String(71), nullable=False),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "owner_subject", "configuration_hash", name="uq_input_config_owner_hash"
        ),
    )
    op.create_index("ix_input_config_owner_id", "input_configurations", ["owner_subject", "id"])


def downgrade() -> None:
    op.drop_index("ix_input_config_owner_id", table_name="input_configurations")
    op.drop_table("input_configurations")
    op.drop_column("fixed_data_access_references", "preparation_run_id")
