"""Add FetchJobResult table

Revision ID: fbd1a49a696d
Revises: 719e765db1f8
Create Date: 2025-07-17 08:59:35.410363

"""

import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fbd1a49a696d"
down_revision: Union[str, Sequence[str], None] = "719e765db1f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "fetch_job_results",
        sa.Column("id", sa.String(), primary_key=True, default=lambda: str(uuid.uuid4())),
        sa.Column("job_id", sa.String(), sa.ForeignKey("fetch_jobs.id"), nullable=False, unique=True),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("fetch_job_results")
