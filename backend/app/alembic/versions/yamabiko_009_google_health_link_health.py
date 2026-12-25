"""Remember when the Google Health link broke and when it last synced

A rejected token used to unlink the account with only a log line, so nothing
told the user that new tours had stopped coming in.

Revision ID: e9c3b7f5a264
Revises: d4e8b2a6f153
Create Date: 2026-12-25 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "e9c3b7f5a264"
down_revision: str | None = "d4e8b2a6f153"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users_integrations",
        sa.Column(
            "googlehealth_broken_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When Google rejected the Google Health tokens; null when the link is fine or removed by the user",
        ),
    )
    op.add_column(
        "users_integrations",
        sa.Column(
            "googlehealth_last_sync_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Last Google Health sync that got through",
        ),
    )


def downgrade() -> None:
    op.drop_column("users_integrations", "googlehealth_last_sync_at")
    op.drop_column("users_integrations", "googlehealth_broken_at")
