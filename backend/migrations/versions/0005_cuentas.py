"""Revocación individual de sesiones y caducidad de claves temporales."""

import sqlalchemy as sa
from alembic import op

revision = "0005_cuentas"
down_revision = "0004_pendientes"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("usuarios", sa.Column("version_acceso", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("usuarios", sa.Column("temporal_hasta", sa.DateTime(timezone=True)))


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM usuarios WHERE temporal_hasta IS NOT NULL)")):
        raise RuntimeError("No se puede convertir una contraseña temporal en permanente.")
    op.drop_column("usuarios", "temporal_hasta")
    op.drop_column("usuarios", "version_acceso")
