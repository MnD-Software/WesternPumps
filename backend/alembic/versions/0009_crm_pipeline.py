"""Retain the reason an opportunity was lost."""
from alembic import op
from app.erp_schema import upgrade_erp_schema
revision = "0009_crm_pipeline"
down_revision = "0008_inventory_quality"
branch_labels = None
depends_on = None

def upgrade():
    upgrade_erp_schema(op.get_bind())

def downgrade():
    raise RuntimeError("Preserve commercial history before removing the lost-reason field")
