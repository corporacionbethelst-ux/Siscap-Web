"""envios_ss

Revision ID: 0008_envios_ss
Revises: 0007_fotos_ss

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0008_envios_ss"
down_revision: str | None = "0007_fotos_ss"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ss_suscripciones",
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("territorio_id", sa.Uuid(), nullable=False),
        sa.Column("canal", sa.String(length=10), nullable=False),
        sa.Column("modo", sa.String(length=10), nullable=False),
        sa.Column("destino", sa.String(length=64), nullable=False),
        sa.Column("avisos", sa.String(length=10), nullable=False),
        sa.Column("frecuencia", sa.String(length=10), nullable=False),
        sa.Column("hora", sa.String(length=5), nullable=False),
        sa.Column("dia", sa.Integer(), nullable=False),
        sa.Column("formato", sa.String(length=4), nullable=False),
        sa.Column("creada", sa.DateTime(timezone=True), nullable=False),
        sa.Column("baja", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["sala_id", "territorio_id"],
            ["ss_territorios.sala_id", "ss_territorios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_index(
        "uq_ss_suscripcion_activa",
        "ss_suscripciones",
        ["sala_id", "usuario_id", "territorio_id", "canal"],
        unique=True,
        postgresql_where=sa.text("baja IS NULL"),
        sqlite_where=sa.text("baja IS NULL"),
    )
    op.create_table(
        "ss_salidas",
        sa.Column("suscripcion_id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("canal", sa.String(length=10), nullable=False),
        sa.Column("clave", sa.String(length=120), nullable=False),
        sa.Column("resumen", sa.String(length=200), nullable=False),
        sa.Column("desde", sa.String(length=10), nullable=True),
        sa.Column("hasta", sa.String(length=10), nullable=True),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("creada", sa.DateTime(timezone=True), nullable=False),
        sa.Column("proxima", sa.DateTime(timezone=True), nullable=False),
        sa.Column("proveedor", sa.String(length=255), nullable=True),
        sa.Column(
            "registro", sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"), nullable=False
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["sala_id", "suscripcion_id"],
            ["ss_suscripciones.sala_id", "ss_suscripciones.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("proveedor"),
        sa.UniqueConstraint("sala_id", "id"),
        sa.UniqueConstraint("sala_id", "usuario_id", "canal", "clave"),
    )
    op.create_index("ix_ss_salidas_turno", "ss_salidas", ["estado", "proxima"], unique=False)


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM ss_suscripciones) "
            "OR EXISTS (SELECT 1 FROM ss_accesos WHERE capacidad='comunicar')"
        )
    ):
        raise RuntimeError("Conserve las suscripciones y permisos de Sala antes de revertir SS-5")
    op.drop_index("ix_ss_salidas_turno", table_name="ss_salidas")
    op.drop_table("ss_salidas")
    op.drop_index(
        "uq_ss_suscripcion_activa",
        table_name="ss_suscripciones",
        postgresql_where=sa.text("baja IS NULL"),
        sqlite_where=sa.text("baja IS NULL"),
    )
    op.drop_table("ss_suscripciones")
