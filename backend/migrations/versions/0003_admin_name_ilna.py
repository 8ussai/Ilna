"""rename the hidden admin account from "Ilna Admin" to "ILNA Admin"

Revision ID: 0003_admin_name_ilna
Revises: 0002_notes_downloadable
Create Date: 2026-12-09
"""
from alembic import op


revision = '0003_admin_name_ilna'
down_revision = '0002_notes_downloadable'
branch_labels = None
depends_on = None


def upgrade():
    # the brand is now written ILNA; new databases get this name from get_admin_account
    op.execute("UPDATE users SET first_name = 'ILNA' WHERE is_system = 1 AND first_name = 'Ilna'")


def downgrade():
    op.execute("UPDATE users SET first_name = 'Ilna' WHERE is_system = 1 AND first_name = 'ILNA'")
