"""source chapters and note anchors

Revision ID: c91d4a7e2b10
Revises: b7f1c9d2a4e6
Create Date: 2026-12-07 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c91d4a7e2b10'
down_revision: Union[str, Sequence[str], None] = 'b7f1c9d2a4e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'source_sections',
        sa.Column('id', sa.String(length=64), nullable=False),
        sa.Column('source_id', sa.String(length=64), nullable=False),
        sa.Column('ordinal', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=500), nullable=False),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('start_offset', sa.Integer(), nullable=False),
        sa.Column('end_offset', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['source_id'], ['sources.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_source_sections_source_id'), 'source_sections', ['source_id'], unique=False)

    with op.batch_alter_table('ai_notes') as batch_op:
        batch_op.add_column(sa.Column('section_id', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('anchor_quote', sa.Text(), nullable=False, server_default=sa.text("''")))
        batch_op.add_column(sa.Column('anchor_prefix', sa.Text(), nullable=False, server_default=sa.text("''")))
        batch_op.add_column(sa.Column('anchor_suffix', sa.Text(), nullable=False, server_default=sa.text("''")))
        batch_op.add_column(sa.Column('anchor_start', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('anchor_end', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_ai_notes_section_id'), ['section_id'], unique=False)
        batch_op.create_foreign_key('fk_ai_notes_section_id', 'source_sections', ['section_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('ai_notes') as batch_op:
        batch_op.drop_constraint('fk_ai_notes_section_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_ai_notes_section_id'))
        batch_op.drop_column('anchor_end')
        batch_op.drop_column('anchor_start')
        batch_op.drop_column('anchor_suffix')
        batch_op.drop_column('anchor_prefix')
        batch_op.drop_column('anchor_quote')
        batch_op.drop_column('section_id')

    op.drop_index(op.f('ix_source_sections_source_id'), table_name='source_sections')
    op.drop_table('source_sections')
