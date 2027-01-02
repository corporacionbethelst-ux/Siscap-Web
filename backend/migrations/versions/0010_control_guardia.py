"""Plazos versionados, escalamiento y seguimiento exclusivos de Sala."""

import sqlalchemy as sa
from alembic import op

revision = "0010_control_guardia"
down_revision = "0009_relevos_ss"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("ss_suscripciones", sa.Column("guardias", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table(
        "ss_reglas_guardia",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("sala_id", sa.Integer(), sa.ForeignKey("departamentos.id"), nullable=False),
        sa.Column("territorio_id", sa.Uuid(), nullable=False),
        sa.Column("minutos", sa.Integer(), nullable=False),
        sa.Column("adicional", sa.Integer(), nullable=False),
        sa.Column("evento_id", sa.Integer(), sa.ForeignKey("eventos.id"), nullable=False, unique=True),
        sa.UniqueConstraint("sala_id", "id"),
        sa.ForeignKeyConstraint(["sala_id", "territorio_id"], ["ss_territorios.sala_id", "ss_territorios.id"]),
        sa.CheckConstraint("minutos BETWEEN 6 AND 1440 AND adicional BETWEEN 1 AND 1440"),
    )
    op.create_index("ix_ss_regla_vigente", "ss_reglas_guardia", ["territorio_id", "evento_id"])
    op.create_table(
        "ss_hitos_guardia",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("sala_id", sa.Integer(), sa.ForeignKey("departamentos.id"), nullable=False),
        sa.Column("relevo_id", sa.Uuid(), nullable=False),
        sa.Column("etapa", sa.String(16), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("usuarios.id")),
        sa.Column("evento_id", sa.Integer(), sa.ForeignKey("eventos.id"), unique=True),
        sa.Column("texto", sa.String(500)),
        sa.UniqueConstraint("sala_id", "id"),
        sa.ForeignKeyConstraint(["sala_id", "relevo_id"], ["ss_relevos.sala_id", "ss_relevos.id"]),
        sa.UniqueConstraint("relevo_id", "etapa"),
        sa.CheckConstraint(
            "(etapa IN ('supervision','central') AND actor_id IS NULL AND evento_id IS NULL AND texto IS NULL)"
            " OR (etapa IN ('accion','verificacion') AND actor_id IS NOT NULL AND evento_id IS NOT NULL "
            "AND texto IS NOT NULL)"
        ),
    )
    op.execute("""
        CREATE FUNCTION ss_guardia_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Historial de guardia protegido'; END $$;
    """)
    for tabla in ("ss_reglas_guardia", "ss_hitos_guardia"):
        op.execute(
            f"CREATE TRIGGER ss_proteger BEFORE UPDATE OR DELETE ON {tabla} "
            "FOR EACH ROW EXECUTE FUNCTION ss_guardia_inmutable()"
        )
        op.execute(
            f"CREATE TRIGGER ss_cambio AFTER INSERT ON {tabla} FOR EACH STATEMENT EXECUTE FUNCTION ss_notificar()"
        )


def downgrade():
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT FROM ss_reglas_guardia) OR EXISTS (SELECT FROM ss_hitos_guardia)"
            " OR EXISTS (SELECT FROM ss_suscripciones WHERE guardias OR frecuencia='mensual')"
            " OR EXISTS (SELECT FROM ss_relevos WHERE parte ? 'plazo')"
        )
    ):
        raise RuntimeError("Hay registros de SS-11. Conserve el historial de guardias.")
    op.drop_table("ss_hitos_guardia")
    op.drop_table("ss_reglas_guardia")
    op.execute("DROP FUNCTION ss_guardia_inmutable()")
    op.drop_column("ss_suscripciones", "guardias")
