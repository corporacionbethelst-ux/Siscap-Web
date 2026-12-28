"""Metadatos compartidos entre procesos durante las importaciones."""

import sqlalchemy as sa
from alembic import op

revision = "0004_pendientes"
down_revision = "0003_central"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "importaciones_pendientes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("departamento_id", sa.Integer(), sa.ForeignKey("departamentos.id"), nullable=False),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuarios.id"), nullable=False),
        sa.Column("nombre", sa.String(255), nullable=False),
        sa.Column("tamano_kb", sa.Integer(), nullable=False),
        sa.Column("creado", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM importaciones_pendientes)")):
        raise RuntimeError("Hay archivos pendientes. Procesarlos o respaldarlos y conciliarlos antes de revertir.")
    op.drop_table("importaciones_pendientes")
