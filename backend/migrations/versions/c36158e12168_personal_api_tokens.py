"""personal_api_tokens

Revision ID: c36158e12168
Revises: 6311a0b0fbd1
Create Date: 2026-12-29 17:33:00.387033

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c36158e12168"
down_revision: Union[str, Sequence[str], None] = "6311a0b0fbd1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    columns = sa.inspect(op.get_bind()).get_columns("accounts")
    if "api_key" not in {c["name"] for c in columns}:
        op.add_column("accounts", sa.Column("api_key", sa.String(), nullable=True))
    op.create_index("ix_accounts_api_key", "accounts", ["api_key"], unique=True)


def downgrade():
    op.drop_index("ix_accounts_api_key", table_name="accounts")
    op.drop_column("accounts", "api_key")
