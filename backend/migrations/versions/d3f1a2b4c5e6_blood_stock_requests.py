"""blood stock requests between hospitals

Revision ID: d3f1a2b4c5e6
Revises: f5444c95eb03
Create Date: 2026-12-18 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'd3f1a2b4c5e6'
down_revision = 'f5444c95eb03'
branch_labels = None
depends_on = None


def upgrade():
    postgresql.ENUM(
        'PENDING', 'APPROVED', 'REJECTED', name='blood_stock_request_status'
    ).create(op.get_bind(), checkfirst=True)
    stock_status = postgresql.ENUM(
        'PENDING', 'APPROVED', 'REJECTED',
        name='blood_stock_request_status',
        create_type=False,
    )
    op.create_table(
        'blood_stock_requests',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('requester_hospital_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('supplier_hospital_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('blood_group', sa.String(length=4), nullable=False),
        sa.Column('units', sa.Integer(), nullable=False),
        sa.Column(
            'status',
            stock_status,
            server_default='PENDING',
            nullable=False,
        ),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('units > 0', name='ck_blood_stock_request_units'),
        sa.ForeignKeyConstraint(['requester_hospital_id'], ['hospitals.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['supplier_hospital_id'], ['hospitals.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_stock_requests_supplier'),
        'blood_stock_requests',
        ['supplier_hospital_id', 'created_at'],
        unique=False,
    )
    op.create_index(
        op.f('ix_stock_requests_requester'),
        'blood_stock_requests',
        ['requester_hospital_id', 'created_at'],
        unique=False,
    )


def downgrade():
    op.drop_index(op.f('ix_stock_requests_requester'), table_name='blood_stock_requests')
    op.drop_index(op.f('ix_stock_requests_supplier'), table_name='blood_stock_requests')
    op.drop_table('blood_stock_requests')
    postgresql.ENUM(name='blood_stock_request_status').drop(op.get_bind(), checkfirst=True)
