"""Contenido privado de evidencias de Sala, sin cambios a datos operativos."""

import sqlalchemy as sa
from alembic import op

revision = "0007_fotos_ss"
down_revision = "0006_sala"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("ss_hallazgos", sa.Column("precision_m", sa.Float(), nullable=True))
    op.create_table(
        "ss_archivos",
        sa.Column("evidencia_id", sa.Uuid(), sa.ForeignKey("ss_evidencias.id"), primary_key=True),
        sa.Column("contenido", sa.LargeBinary(), nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM ss_archivos)")):
        raise RuntimeError("Hay evidencias privadas de Sala. Reversión bloqueada.")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM ss_hallazgos WHERE precision_m IS NOT NULL)")):
        raise RuntimeError("Hay medidas de precisión GPS. Reversión bloqueada.")
    op.drop_table("ss_archivos")
    op.drop_column("ss_hallazgos", "precision_m")
