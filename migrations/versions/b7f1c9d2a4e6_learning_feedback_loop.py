"""learning feedback loop

Revision ID: b7f1c9d2a4e6
Revises: e88d988ef590
Create Date: 2026-12-06 16:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7f1c9d2a4e6'
down_revision: Union[str, Sequence[str], None] = 'e88d988ef590'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'learning_feedback',
        sa.Column('id', sa.String(length=64), nullable=False),
        sa.Column('note_id', sa.String(length=64), nullable=True),
        sa.Column('source_id', sa.String(length=64), nullable=True),
        sa.Column('action', sa.String(length=30), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('note_title', sa.String(length=500), nullable=False),
        sa.Column('note_content', sa.Text(), nullable=False),
        sa.Column('content_form', sa.String(length=30), nullable=False),
        sa.Column('origin_type', sa.String(length=30), nullable=False),
        sa.Column('source_type', sa.String(length=30), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['note_id'], ['ai_notes.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['source_id'], ['sources.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_learning_feedback_action'), 'learning_feedback', ['action'], unique=False)
    op.create_index(op.f('ix_learning_feedback_note_id'), 'learning_feedback', ['note_id'], unique=False)
    op.create_index(op.f('ix_learning_feedback_source_id'), 'learning_feedback', ['source_id'], unique=False)

    op.create_table(
        'learning_profiles',
        sa.Column('id', sa.String(length=64), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('feedback_count', sa.Integer(), nullable=False),
        sa.Column('model_name', sa.String(length=100), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_learning_profiles_version'), 'learning_profiles', ['version'], unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_learning_profiles_version'), table_name='learning_profiles')
    op.drop_table('learning_profiles')
    op.drop_index(op.f('ix_learning_feedback_source_id'), table_name='learning_feedback')
    op.drop_index(op.f('ix_learning_feedback_note_id'), table_name='learning_feedback')
    op.drop_index(op.f('ix_learning_feedback_action'), table_name='learning_feedback')
    op.drop_table('learning_feedback')
