"""blood stock request cancelled status

Revision ID: e8a2b4c6d7f1
Revises: d3f1a2b4c5e6
Create Date: 2026-12-18 11:00:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = 'e8a2b4c6d7f1'
down_revision = 'd3f1a2b4c5e6'
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "ALTER TYPE blood_stock_request_status ADD VALUE IF NOT EXISTS 'CANCELLED'"
    )


def downgrade():
    op.execute(
        "UPDATE blood_stock_requests SET status = 'REJECTED'::blood_stock_request_status "
        "WHERE status::text = 'CANCELLED'"
    )
    op.execute(
        "ALTER TYPE blood_stock_request_status RENAME TO blood_stock_request_status_old"
    )
    op.execute(
        "CREATE TYPE blood_stock_request_status AS ENUM ('PENDING', 'APPROVED', 'REJECTED')"
    )
    op.execute("ALTER TABLE blood_stock_requests ALTER COLUMN status DROP DEFAULT")
    op.execute(
        "ALTER TABLE blood_stock_requests ALTER COLUMN status TYPE "
        "blood_stock_request_status USING status::text::blood_stock_request_status"
    )
    op.execute(
        "ALTER TABLE blood_stock_requests ALTER COLUMN status SET DEFAULT 'PENDING'"
    )
    op.execute("DROP TYPE blood_stock_request_status_old")
