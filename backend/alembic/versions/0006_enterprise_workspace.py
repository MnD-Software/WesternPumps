"""Enterprise workspace records, regional grants and session revocation."""
from alembic import op
from app.db import Base
from app import erp_advanced_models

revision = "0006_enterprise_workspace"
down_revision = "0005_crm_erp"
branch_labels = None
depends_on = None


def upgrade():
    tables = [model.__table__ for model in erp_advanced_models.ADVANCED_MODELS] + [erp_advanced_models.SessionRevocation.__table__]
    ordered = [table for table in Base.metadata.sorted_tables if table in tables]
    Base.metadata.create_all(op.get_bind(), tables=ordered, checkfirst=True)


def downgrade():
    raise RuntimeError("Export and review enterprise records before removing these tables")
