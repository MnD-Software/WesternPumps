"""Personnel, employee services and Kenyan payroll.

Revision ID: 0010_hr_services
Revises: 0009_crm_pipeline
"""
from alembic import op
from app.erp_schema import upgrade_erp_schema

revision = "0010_hr_services"
down_revision = "0009_crm_pipeline"
branch_labels = None
depends_on = None


def upgrade():
    upgrade_erp_schema(op.get_bind())


def downgrade():
    raise RuntimeError("Personnel and approved payroll records must be preserved; restore an approved backup to roll back")
