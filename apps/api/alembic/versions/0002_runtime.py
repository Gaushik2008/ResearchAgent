"""Align the initial PostgreSQL schema with the running worker."""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.alter_column("research_runs", "user_id", new_column_name="owner_id")
    op.add_column("research_runs", sa.Column("source_metadata", sa.JSON(), nullable=False, server_default="{}"))
    op.alter_column("research_tasks", "name", server_default="")
    op.alter_column("research_tasks", "retry_count", server_default="0")
    op.add_column("research_tasks", sa.Column("query", sa.Text()))
    op.add_column("research_tasks", sa.Column("priority", sa.Integer(), nullable=False, server_default="2"))
    op.add_column("research_tasks", sa.Column("depends_on", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("research_tasks", sa.Column("result", sa.JSON()))
    op.add_column("research_tasks", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_table(
        "research_checkpoints",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("run_id", sa.UUID(), sa.ForeignKey("research_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("node_name", sa.String(100), nullable=False),
        sa.Column("state_data", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_checkpoints_run_time", "research_checkpoints", ["run_id", "created_at"])


def downgrade() -> None:
    op.drop_table("research_checkpoints")
    for column in ("updated_at", "result", "depends_on", "priority", "query"):
        op.drop_column("research_tasks", column)
    op.alter_column("research_tasks", "retry_count", server_default=None)
    op.alter_column("research_tasks", "name", server_default=None)
    op.drop_column("research_runs", "source_metadata")
    op.alter_column("research_runs", "owner_id", new_column_name="user_id")
