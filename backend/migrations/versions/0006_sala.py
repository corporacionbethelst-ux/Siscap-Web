"""Expedientes de Sala y canal independiente de actualización de Central."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0006_sala"
down_revision: str | None = "0005_cuentas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ss_territorios",
        sa.Column("codigo", sa.String(length=30), nullable=False),
        sa.Column("nombre", sa.String(length=150), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sala_id", "codigo"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_table(
        "ss_tipos",
        sa.Column("codigo", sa.String(length=30), nullable=False),
        sa.Column("nombre", sa.String(length=150), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sala_id", "codigo"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_table(
        "ss_accesos",
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("territorio_id", sa.Uuid(), nullable=False),
        sa.Column("capacidad", sa.String(length=25), nullable=False),
        sa.Column("desde", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hasta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("otorgante_id", sa.Integer(), nullable=False),
        sa.Column("motivo", sa.String(length=500), nullable=False),
        sa.Column("revocado", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocador_id", sa.Integer(), nullable=True),
        sa.Column("motivo_revocacion", sa.String(length=500), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.CheckConstraint("hasta IS NULL OR hasta > desde"),
        sa.CheckConstraint("otorgante_id <> usuario_id"),
        sa.ForeignKeyConstraint(
            ["otorgante_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["revocador_id"],
            ["usuarios.id"],
        ),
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
    op.create_index("ix_ss_acceso", "ss_accesos", ["usuario_id", "sala_id", "territorio_id", "capacidad"], unique=False)
    op.create_table(
        "ss_casos",
        sa.Column("codigo", sa.String(length=40), nullable=False),
        sa.Column("territorio_id", sa.Uuid(), nullable=False),
        sa.Column("tipo_id", sa.Uuid(), nullable=False),
        sa.Column("titulo", sa.String(length=150), nullable=False),
        sa.Column("prioridad", sa.String(length=10), nullable=False),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("creado", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.CheckConstraint("estado IN ('reportado','en_verificacion','en_atencion','resuelto','cerrado')"),
        sa.CheckConstraint("prioridad IN ('critica','alta','media','baja')"),
        sa.ForeignKeyConstraint(
            ["sala_id", "territorio_id"],
            ["ss_territorios.sala_id", "ss_territorios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "tipo_id"],
            ["ss_tipos.sala_id", "ss_tipos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sala_id", "codigo"),
        sa.UniqueConstraint("sala_id", "id"),
        sa.UniqueConstraint("sala_id", "territorio_id", "id"),
    )
    op.create_index("ix_ss_bandeja", "ss_casos", ["sala_id", "territorio_id", "estado", "creado"], unique=False)
    op.create_table(
        "ss_formatos",
        sa.Column("tipo_id", sa.Uuid(), nullable=False),
        sa.Column("nombre", sa.String(length=150), nullable=False),
        sa.Column("creador_id", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["creador_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "tipo_id"],
            ["ss_tipos.sala_id", "ss_tipos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sala_id", "id"),
        sa.UniqueConstraint("sala_id", "tipo_id"),
    )
    op.create_table(
        "ss_solicitudes",
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("clave", sa.Uuid(), nullable=False),
        sa.Column("huella", sa.String(length=64), nullable=False),
        sa.Column(
            "resultado", sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"), nullable=False
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sala_id", "actor_id", "clave"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_table(
        "ss_ciclos",
        sa.Column("caso_id", sa.Uuid(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("inicio", sa.DateTime(timezone=True), nullable=False),
        sa.Column("limite_atencion", sa.DateTime(timezone=True), nullable=False),
        sa.Column("limite_resolucion", sa.DateTime(timezone=True), nullable=False),
        sa.Column("primera_atencion", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolucion", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cierre", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["sala_id", "caso_id"],
            ["ss_casos.sala_id", "ss_casos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("caso_id", "numero"),
        sa.UniqueConstraint("sala_id", "caso_id", "id"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_index(
        "ix_ss_limites", "ss_ciclos", ["sala_id", "cierre", "limite_atencion", "limite_resolucion"], unique=False
    )
    op.create_index(
        "uq_ss_ciclo",
        "ss_ciclos",
        ["caso_id"],
        unique=True,
        postgresql_where=sa.text("cierre IS NULL"),
        sqlite_where=sa.text("cierre IS NULL"),
    )
    op.create_table(
        "ss_hallazgos",
        sa.Column("territorio_id", sa.Uuid(), nullable=False),
        sa.Column("autor_id", sa.Integer(), nullable=False),
        sa.Column("caso_id", sa.Uuid(), nullable=True),
        sa.Column("tipo_id", sa.Uuid(), nullable=False),
        sa.Column("relato", sa.Text(), nullable=False),
        sa.Column("ubicacion", sa.String(length=250), nullable=False),
        sa.Column("latitud", sa.Float(), nullable=True),
        sa.Column("longitud", sa.Float(), nullable=True),
        sa.Column("prioridad", sa.String(length=10), nullable=False),
        sa.Column("observado", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recibido", sa.DateTime(timezone=True), nullable=False),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(estado='vinculado' AND caso_id IS NOT NULL) OR (estado IN ('pendiente','descartado') AND caso_id IS NULL)"
        ),
        sa.CheckConstraint("prioridad IN ('critica','alta','media','baja')"),
        sa.ForeignKeyConstraint(
            ["autor_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "territorio_id", "caso_id"],
            ["ss_casos.sala_id", "ss_casos.territorio_id", "ss_casos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "territorio_id"],
            ["ss_territorios.sala_id", "ss_territorios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "tipo_id"],
            ["ss_tipos.sala_id", "ss_tipos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_index("ix_ss_recepcion", "ss_hallazgos", ["sala_id", "territorio_id", "estado", "recibido"], unique=False)
    op.create_index("ix_ss_vinculo", "ss_hallazgos", ["caso_id"], unique=False)
    op.create_table(
        "ss_versiones",
        sa.Column("formato_id", sa.Uuid(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column(
            "esquema", sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"), nullable=False
        ),
        sa.Column("publicada", sa.DateTime(timezone=True), nullable=False),
        sa.Column("autor_id", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["autor_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "formato_id"],
            ["ss_formatos.sala_id", "ss_formatos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("formato_id", "numero"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_table(
        "ss_asignaciones",
        sa.Column("ciclo_id", sa.Uuid(), nullable=False),
        sa.Column("responsable_id", sa.Integer(), nullable=False),
        sa.Column("asignador_id", sa.Integer(), nullable=False),
        sa.Column("asignada", sa.DateTime(timezone=True), nullable=False),
        sa.Column("aceptada", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fin", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["asignador_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["responsable_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "ciclo_id"],
            ["ss_ciclos.sala_id", "ss_ciclos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_index(
        "uq_ss_asignacion",
        "ss_asignaciones",
        ["ciclo_id"],
        unique=True,
        postgresql_where=sa.text("fin IS NULL"),
        sqlite_where=sa.text("fin IS NULL"),
    )
    op.create_table(
        "ss_respuestas",
        sa.Column("ciclo_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("autor_id", sa.Integer(), nullable=False),
        sa.Column(
            "contenido", sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"), nullable=False
        ),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["autor_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "ciclo_id"],
            ["ss_ciclos.sala_id", "ss_ciclos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "version_id"],
            ["ss_versiones.sala_id", "ss_versiones.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_table(
        "ss_evidencias",
        sa.Column("hallazgo_id", sa.Uuid(), nullable=True),
        sa.Column("respuesta_id", sa.Uuid(), nullable=True),
        sa.Column("autor_id", sa.Integer(), nullable=False),
        sa.Column("clave_privada", sa.String(length=255), nullable=False),
        sa.Column("huella", sa.String(length=64), nullable=False),
        sa.Column("tipo", sa.String(length=80), nullable=False),
        sa.Column("bytes", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
        sa.Column("conservar_hasta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.CheckConstraint("(hallazgo_id IS NULL) <> (respuesta_id IS NULL)"),
        sa.CheckConstraint("bytes > 0"),
        sa.ForeignKeyConstraint(
            ["autor_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "hallazgo_id"],
            ["ss_hallazgos.sala_id", "ss_hallazgos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "respuesta_id"],
            ["ss_respuestas.sala_id", "ss_respuestas.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("clave_privada"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_table(
        "ss_historial",
        sa.Column("evento_id", sa.Integer(), nullable=False),
        sa.Column("hallazgo_id", sa.Uuid(), nullable=True),
        sa.Column("caso_id", sa.Uuid(), nullable=True),
        sa.Column("ciclo_id", sa.Uuid(), nullable=True),
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("accion", sa.String(length=30), nullable=False),
        sa.Column(
            "cambio", sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"), nullable=False
        ),
        sa.Column("motivo", sa.String(length=500), nullable=True),
        sa.Column("instante", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.CheckConstraint("caso_id IS NOT NULL OR (hallazgo_id IS NOT NULL AND ciclo_id IS NULL)"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["evento_id"],
            ["eventos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "caso_id", "ciclo_id"],
            ["ss_ciclos.sala_id", "ss_ciclos.caso_id", "ss_ciclos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "caso_id"],
            ["ss_casos.sala_id", "ss_casos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "hallazgo_id"],
            ["ss_hallazgos.sala_id", "ss_hallazgos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("evento_id"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_index("ix_ss_historia", "ss_historial", ["caso_id", "instante"], unique=False)
    op.create_table(
        "ss_avisos",
        sa.Column("historial_id", sa.Uuid(), nullable=False),
        sa.Column("destinatario_id", sa.Integer(), nullable=False),
        sa.Column("canal", sa.String(length=16), nullable=False),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("acuse", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["destinatario_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id", "historial_id"],
            ["ss_historial.sala_id", "ss_historial.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("historial_id", "destinatario_id", "canal"),
        sa.UniqueConstraint("sala_id", "id"),
    )
    op.create_table(
        "ss_intentos",
        sa.Column("aviso_id", sa.Uuid(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resultado", sa.String(length=50), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["sala_id", "aviso_id"],
            ["ss_avisos.sala_id", "ss_avisos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("aviso_id", "numero"),
        sa.UniqueConstraint("sala_id", "id"),
    )

    op.execute("""
        CREATE FUNCTION ss_notificar() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM pg_notify('siscap_ss', '');
            RETURN NULL;
        END $$;
    """)
    for tabla in ("ss_historial", "ss_accesos", "ss_territorios"):
        op.execute(f"""
            CREATE TRIGGER ss_cambio AFTER INSERT OR UPDATE OR DELETE ON {tabla}
            FOR EACH STATEMENT EXECUTE FUNCTION ss_notificar()
        """)


def downgrade() -> None:
    # Incluso con tablas vacías una versión anterior no reconocería los perfiles nuevos.
    if op.get_bind().scalar(
        sa.text("""
        SELECT EXISTS (SELECT 1 FROM ss_territorios)
            OR EXISTS (SELECT 1 FROM ss_tipos)
            OR EXISTS (SELECT 1 FROM ss_solicitudes)
            OR EXISTS (SELECT 1 FROM usuarios WHERE rol IN ('REPORTANTE_SS','OPERADOR_SS','SUPERVISOR_SS'))
    """)
    ):
        raise RuntimeError("Reversión bloqueada. Hay datos o perfiles de Sala Situacional.")
    for tabla in ("ss_historial", "ss_accesos", "ss_territorios"):
        op.execute(f"DROP TRIGGER ss_cambio ON {tabla}")
    op.execute("DROP FUNCTION ss_notificar()")

    op.drop_table("ss_intentos")
    op.drop_table("ss_avisos")
    op.drop_index("ix_ss_historia", table_name="ss_historial")
    op.drop_table("ss_historial")
    op.drop_table("ss_evidencias")
    op.drop_table("ss_respuestas")
    op.drop_index(
        "uq_ss_asignacion",
        table_name="ss_asignaciones",
        postgresql_where=sa.text("fin IS NULL"),
        sqlite_where=sa.text("fin IS NULL"),
    )
    op.drop_table("ss_asignaciones")
    op.drop_table("ss_versiones")
    op.drop_index("ix_ss_vinculo", table_name="ss_hallazgos")
    op.drop_index("ix_ss_recepcion", table_name="ss_hallazgos")
    op.drop_table("ss_hallazgos")
    op.drop_index(
        "uq_ss_ciclo",
        table_name="ss_ciclos",
        postgresql_where=sa.text("cierre IS NULL"),
        sqlite_where=sa.text("cierre IS NULL"),
    )
    op.drop_index("ix_ss_limites", table_name="ss_ciclos")
    op.drop_table("ss_ciclos")
    op.drop_table("ss_solicitudes")
    op.drop_table("ss_formatos")
    op.drop_index("ix_ss_bandeja", table_name="ss_casos")
    op.drop_table("ss_casos")
    op.drop_index("ix_ss_acceso", table_name="ss_accesos")
    op.drop_table("ss_accesos")
    op.drop_table("ss_tipos")
    op.drop_table("ss_territorios")
