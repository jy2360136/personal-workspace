"""grilling note context

Revision ID: 28ffa848c6e5
Revises: 35701d1b37c0
Create Date: 2026-12-05 12:09:25.756071

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '28ffa848c6e5'
down_revision: Union[str, Sequence[str], None] = '35701d1b37c0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('grilling_sessions') as batch_op:
        batch_op.add_column(sa.Column('note_id', sa.String(length=64), nullable=True))
        batch_op.create_index(batch_op.f('ix_grilling_sessions_note_id'), ['note_id'], unique=False)
        batch_op.create_foreign_key('fk_grilling_sessions_note_id', 'ai_notes', ['note_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('grilling_sessions') as batch_op:
        batch_op.drop_constraint('fk_grilling_sessions_note_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_grilling_sessions_note_id'))
        batch_op.drop_column('note_id')
