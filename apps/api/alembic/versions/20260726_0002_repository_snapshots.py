"""Persist immutable repository snapshots.

Revision ID: 20260726_0002
Revises: 20260726_0001
Create Date: 2026-07-26
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260726_0002"
down_revision: str | None = "20260726_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "repository_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("canonical_url", sa.String(length=2000), nullable=False),
        sa.Column("base_commit", sa.String(length=40), nullable=False),
        sa.Column("default_branch", sa.String(length=255), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("local_snapshot_sha256", sa.String(length=64), nullable=False),
        sa.Column("source_provenance_json", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_repository_snapshots_base_commit", "repository_snapshots", ["base_commit"], unique=True)
    op.create_index("ix_repository_snapshots_name", "repository_snapshots", ["name"])
    op.create_index("ix_repository_snapshots_owner", "repository_snapshots", ["owner"])


def downgrade() -> None:
    op.drop_index("ix_repository_snapshots_owner", table_name="repository_snapshots")
    op.drop_index("ix_repository_snapshots_name", table_name="repository_snapshots")
    op.drop_index("ix_repository_snapshots_base_commit", table_name="repository_snapshots")
    op.drop_table("repository_snapshots")
