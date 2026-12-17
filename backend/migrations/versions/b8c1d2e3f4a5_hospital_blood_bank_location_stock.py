"""hospital blood bank location and stock

Revision ID: b8c1d2e3f4a5
Revises: e7b2c9d4f1a3
Create Date: 2026-12-15 14:30:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'b8c1d2e3f4a5'
down_revision = 'e7b2c9d4f1a3'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('hospitals', sa.Column('blood_bank_floor', sa.String(length=40), nullable=True))
    op.add_column('hospitals', sa.Column('blood_bank_room', sa.String(length=40), nullable=True))
    op.create_table(
        'hospital_blood_stock',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('hospital_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('blood_group', sa.String(length=4), nullable=False),
        sa.Column('units', sa.Integer(), server_default='0', nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['hospital_id'], ['hospitals.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('hospital_id', 'blood_group', name='uq_hospital_blood_stock_group'),
        sa.CheckConstraint('units >= 0', name='ck_hospital_blood_stock_units'),
    )
    op.create_index(
        op.f('ix_hospital_blood_stock_hospital_id'),
        'hospital_blood_stock',
        ['hospital_id'],
        unique=False,
    )


def downgrade():
    op.drop_index(op.f('ix_hospital_blood_stock_hospital_id'), table_name='hospital_blood_stock')
    op.drop_table('hospital_blood_stock')
    op.drop_column('hospitals', 'blood_bank_room')
    op.drop_column('hospitals', 'blood_bank_floor')
