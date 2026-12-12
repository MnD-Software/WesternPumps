"""Preserve unknown opening balances and source references."""
from alembic import op
from app.erp_schema import upgrade_inventory_quality
revision = "0008_inventory_quality"
down_revision = "0007_erp_operations"
branch_labels = None
depends_on = None

def upgrade():
    upgrade_inventory_quality(op.get_bind())

def downgrade():
    raise RuntimeError("Keep source-quality evidence until a reviewed data export is complete")
