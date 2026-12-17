"""donation visits

Revision ID: c4f8a1b2d3e5
Revises: aee2c11214ce
Create Date: 2026-12-14 10:40:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'c4f8a1b2d3e5'
down_revision = 'aee2c11214ce'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'donation_visits',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('donor_id', sa.UUID(), nullable=False),
        sa.Column('hospital_id', sa.UUID(), nullable=False),
        sa.Column(
            'status',
            sa.Enum('REQUESTED', 'SCHEDULED', 'COMPLETED', 'CANCELLED', name='visit_status'),
            server_default='REQUESTED',
            nullable=False,
        ),
        sa.Column('requested_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('place', sa.String(length=200), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('cancelled_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['donor_id'], ['donor_profiles.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['hospital_id'], ['hospitals.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_visits_donor', 'donation_visits', ['donor_id', 'created_at'], unique=False)
    op.create_index('ix_visits_hospital', 'donation_visits', ['hospital_id', 'created_at'], unique=False)
    op.create_index(
        'uq_visits_open',
        'donation_visits',
        ['donor_id', 'hospital_id'],
        unique=True,
        postgresql_where=sa.text("status IN ('REQUESTED', 'SCHEDULED')"),
    )


def downgrade():
    op.drop_index('uq_visits_open', table_name='donation_visits')
    op.drop_index('ix_visits_hospital', table_name='donation_visits')
    op.drop_index('ix_visits_donor', table_name='donation_visits')
    op.drop_table('donation_visits')
    sa.Enum(name='visit_status').drop(op.get_bind(), checkfirst=True)
