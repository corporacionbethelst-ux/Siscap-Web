"""Esquema inicial SISCAP v6

Revision ID: 0001_siscap_v6
Revises: —
Create Date: 2026-12-28 16:19:13.947789

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001_siscap_v6"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "condiciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre"),
    )
    op.create_index(op.f("ix_condiciones_id"), "condiciones", ["id"], unique=False)
    op.create_table(
        "direcciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=150), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre"),
    )
    op.create_index(op.f("ix_direcciones_id"), "direcciones", ["id"], unique=False)
    op.create_table(
        "empresas_foraneas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=150), nullable=False),
        sa.Column("estatus", sa.String(length=20), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre"),
    )
    op.create_index(op.f("ix_empresas_foraneas_id"), "empresas_foraneas", ["id"], unique=False)
    op.create_table(
        "estatus_catalogo",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre"),
    )
    op.create_index(op.f("ix_estatus_catalogo_id"), "estatus_catalogo", ["id"], unique=False)
    op.create_table(
        "gerencias",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("estatus", sa.String(length=20), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre"),
    )
    op.create_index(op.f("ix_gerencias_id"), "gerencias", ["id"], unique=False)
    op.create_table(
        "personal",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cedula", sa.String(length=30), nullable=False),
        sa.Column("nombres", sa.String(length=255), nullable=False),
        sa.Column("empresa", sa.String(length=255), nullable=True),
        sa.Column("gerencia", sa.String(length=255), nullable=True),
        sa.Column("tipo", sa.String(length=50), nullable=True),
        sa.Column("estatus", sa.String(length=20), nullable=True),
        sa.Column("fecha_registro", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_personal_cedula"), "personal", ["cedula"], unique=True)
    op.create_index(op.f("ix_personal_id"), "personal", ["id"], unique=False)
    op.create_table(
        "turnos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=10), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("hora_inicio", sa.String(length=5), nullable=False),
        sa.Column("hora_fin", sa.String(length=5), nullable=False),
        sa.Column("duracion_horas", sa.Integer(), nullable=False),
        sa.Column("cruza_medianoche", sa.Boolean(), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=True),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_turnos_id"), "turnos", ["id"], unique=False)
    op.create_table(
        "usuarios",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("usuario", sa.String(length=50), nullable=False),
        sa.Column("password", sa.String(length=255), nullable=False),
        sa.Column("nombre_completo", sa.String(length=150), nullable=False),
        sa.Column("rol", sa.String(length=20), nullable=True),
        sa.Column("estatus", sa.String(length=20), nullable=True),
        sa.Column("fecha_creacion", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_usuarios_id"), "usuarios", ["id"], unique=False)
    op.create_index(op.f("ix_usuarios_usuario"), "usuarios", ["usuario"], unique=True)
    op.create_table(
        "vehiculos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("placa", sa.String(length=20), nullable=False),
        sa.Column("modelo", sa.String(length=50), nullable=True),
        sa.Column("marca", sa.String(length=50), nullable=True),
        sa.Column("color", sa.String(length=30), nullable=True),
        sa.Column("serial", sa.String(length=50), nullable=True),
        sa.Column("anio", sa.String(length=4), nullable=True),
        sa.Column("condicion", sa.String(length=50), nullable=True),
        sa.Column("estatus", sa.String(length=20), nullable=True),
        sa.Column("observacion", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_vehiculos_id"), "vehiculos", ["id"], unique=False)
    op.create_index(op.f("ix_vehiculos_placa"), "vehiculos", ["placa"], unique=True)
    op.create_table(
        "visitantes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cedula", sa.String(length=20), nullable=False),
        sa.Column("nombres", sa.String(length=200), nullable=False),
        sa.Column("empresa", sa.String(length=150), nullable=True),
        sa.Column("telefono", sa.String(length=20), nullable=True),
        sa.Column("tipo_visitante", sa.String(length=50), nullable=True),
        sa.Column("estatus", sa.String(length=20), nullable=True),
        sa.Column("fecha_registro", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_visitantes_cedula"), "visitantes", ["cedula"], unique=True)
    op.create_index(op.f("ix_visitantes_id"), "visitantes", ["id"], unique=False)
    op.create_table(
        "zonas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("descripcion", sa.String(length=255), nullable=True),
        sa.Column("estatus", sa.String(length=20), nullable=True),
        sa.Column("fecha_registro", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre"),
    )
    op.create_index(op.f("ix_zonas_id"), "zonas", ["id"], unique=False)
    op.create_table(
        "importacion_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre_archivo", sa.String(length=255), nullable=False),
        sa.Column("tipo_importacion", sa.String(length=50), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
        sa.Column("usuario_nombre", sa.String(length=150), nullable=True),
        sa.Column("fecha_importacion", sa.DateTime(), nullable=True),
        sa.Column("total_filas", sa.Integer(), nullable=True),
        sa.Column("insertados", sa.Integer(), nullable=True),
        sa.Column("actualizados", sa.Integer(), nullable=True),
        sa.Column("omitidos", sa.Integer(), nullable=True),
        sa.Column("errores", sa.Integer(), nullable=True),
        sa.Column("detalles_error", sa.Text(), nullable=True),
        sa.Column("estado", sa.String(length=20), nullable=True),
        sa.Column("ruta_archivo", sa.String(length=500), nullable=True),
        sa.Column("tamano_archivo_kb", sa.Integer(), nullable=True),
        sa.Column("tiempo_procesamiento_seg", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_importacion_logs_id"), "importacion_logs", ["id"], unique=False)
    op.create_table(
        "puntos_control",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("estatus", sa.String(length=20), nullable=True),
        sa.Column("zona_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["zona_id"],
            ["zonas.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre"),
    )
    op.create_index(op.f("ix_puntos_control_id"), "puntos_control", ["id"], unique=False)
    op.create_table(
        "sesiones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
        sa.Column("usuario_nombre", sa.String(length=150), nullable=True),
        sa.Column("zona", sa.String(length=100), nullable=True),
        sa.Column("punto_control", sa.String(length=100), nullable=True),
        sa.Column("grupo_trabajo", sa.String(length=10), nullable=True),
        sa.Column("turno_codigo", sa.String(length=10), nullable=True),
        sa.Column("turno_nombre", sa.String(length=100), nullable=True),
        sa.Column("dia_operativo", sa.Date(), nullable=True),
        sa.Column("rango_inicio", sa.DateTime(), nullable=True),
        sa.Column("rango_fin", sa.DateTime(), nullable=True),
        sa.Column("numero_semana", sa.Integer(), nullable=True),
        sa.Column("anio_semana", sa.Integer(), nullable=True),
        sa.Column("supervisor_cedula", sa.String(length=20), nullable=True),
        sa.Column("supervisor_nombre", sa.String(length=200), nullable=True),
        sa.Column("centralista_cedula", sa.String(length=20), nullable=True),
        sa.Column("centralista_nombre", sa.String(length=200), nullable=True),
        sa.Column("hora_inicio", sa.DateTime(), nullable=False),
        sa.Column("hora_fin", sa.DateTime(), nullable=True),
        sa.Column("estado", sa.String(length=20), nullable=True),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_sesion_dia_operativo", "sesiones", ["dia_operativo"], unique=False)
    op.create_index("idx_sesion_fecha_inicio", "sesiones", ["hora_inicio"], unique=False)
    op.create_index("idx_sesion_punto_estado", "sesiones", ["punto_control", "estado"], unique=False)
    op.create_index(op.f("ix_sesiones_id"), "sesiones", ["id"], unique=False)
    op.create_index(
        "uq_sesion_activa_por_punto",
        "sesiones",
        ["punto_control"],
        unique=True,
        postgresql_where=sa.text("estado = 'ACTIVA'"),
    )
    op.create_table(
        "eventos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sesion_id", sa.Integer(), nullable=True),
        sa.Column("usuario", sa.String(length=50), nullable=True),
        sa.Column("tipo_evento", sa.String(length=50), nullable=False),
        sa.Column("accion", sa.String(length=100), nullable=False),
        sa.Column("detalle", sa.Text(), nullable=True),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("hora", sa.String(length=8), nullable=False),
        sa.ForeignKeyConstraint(
            ["sesion_id"],
            ["sesiones.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_evento_sesion_fecha", "eventos", ["sesion_id", "fecha"], unique=False)
    op.create_index(op.f("ix_eventos_id"), "eventos", ["id"], unique=False)
    op.create_table(
        "movimientos_materiales",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sesion_id", sa.Integer(), nullable=True),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("hora", sa.String(length=8), nullable=False),
        sa.Column("cedula_conductor", sa.String(length=20), nullable=True),
        sa.Column("nombres_conductor", sa.String(length=200), nullable=True),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("placa_vehiculo", sa.String(length=20), nullable=True),
        sa.Column("condicion_vehiculo", sa.String(length=50), nullable=True),
        sa.Column("quien_autoriza", sa.String(length=150), nullable=True),
        sa.Column("destino", sa.String(length=150), nullable=True),
        sa.Column("tipo_movimiento", sa.String(length=20), nullable=False),
        sa.Column("punto_control", sa.String(length=100), nullable=True),
        sa.Column("grupo_trabajo", sa.String(length=10), nullable=True),
        sa.Column("turno_codigo", sa.String(length=10), nullable=True),
        sa.Column("numero_semana", sa.Integer(), nullable=True),
        sa.Column("observacion", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["sesion_id"],
            ["sesiones.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_mov_mat_punto_fecha", "movimientos_materiales", ["punto_control", "fecha"], unique=False)
    op.create_index("idx_mov_mat_turno_fecha", "movimientos_materiales", ["turno_codigo", "fecha"], unique=False)
    op.create_index(op.f("ix_movimientos_materiales_fecha"), "movimientos_materiales", ["fecha"], unique=False)
    op.create_index(op.f("ix_movimientos_materiales_id"), "movimientos_materiales", ["id"], unique=False)
    op.create_table(
        "movimientos_personal",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sesion_id", sa.Integer(), nullable=True),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("hora", sa.String(length=8), nullable=False),
        sa.Column("cedula", sa.String(length=20), nullable=False),
        sa.Column("nombres", sa.String(length=200), nullable=True),
        sa.Column("empresa", sa.String(length=150), nullable=True),
        sa.Column("tipo_movimiento", sa.String(length=20), nullable=False),
        sa.Column("punto_control", sa.String(length=100), nullable=True),
        sa.Column("grupo_trabajo", sa.String(length=10), nullable=True),
        sa.Column("turno_codigo", sa.String(length=10), nullable=True),
        sa.Column("numero_semana", sa.Integer(), nullable=True),
        sa.Column("observacion", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["sesion_id"],
            ["sesiones.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_mov_per_turno_fecha", "movimientos_personal", ["turno_codigo", "fecha"], unique=False)
    op.create_index(op.f("ix_movimientos_personal_cedula"), "movimientos_personal", ["cedula"], unique=False)
    op.create_index(op.f("ix_movimientos_personal_fecha"), "movimientos_personal", ["fecha"], unique=False)
    op.create_index(op.f("ix_movimientos_personal_id"), "movimientos_personal", ["id"], unique=False)
    op.create_table(
        "movimientos_visitantes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sesion_id", sa.Integer(), nullable=True),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("hora", sa.String(length=8), nullable=False),
        sa.Column("cedula", sa.String(length=20), nullable=False),
        sa.Column("nombres", sa.String(length=200), nullable=True),
        sa.Column("empresa", sa.String(length=150), nullable=True),
        sa.Column("tipo_visitante", sa.String(length=50), nullable=True),
        sa.Column("placa_vehiculo", sa.String(length=20), nullable=True),
        sa.Column("motivo", sa.Text(), nullable=True),
        sa.Column("a_quien_visita", sa.String(length=200), nullable=True),
        sa.Column("gerencia_destino", sa.String(length=100), nullable=True),
        sa.Column("acompanantes", sa.Integer(), nullable=True),
        sa.Column("tipo_movimiento", sa.String(length=20), nullable=False),
        sa.Column("punto_control", sa.String(length=100), nullable=True),
        sa.Column("grupo_trabajo", sa.String(length=10), nullable=True),
        sa.Column("turno_codigo", sa.String(length=10), nullable=True),
        sa.Column("numero_semana", sa.Integer(), nullable=True),
        sa.Column("observacion", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["sesion_id"],
            ["sesiones.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_mov_vis_punto_fecha", "movimientos_visitantes", ["punto_control", "fecha"], unique=False)
    op.create_index("idx_mov_vis_turno_fecha", "movimientos_visitantes", ["turno_codigo", "fecha"], unique=False)
    op.create_index(op.f("ix_movimientos_visitantes_cedula"), "movimientos_visitantes", ["cedula"], unique=False)
    op.create_index(op.f("ix_movimientos_visitantes_fecha"), "movimientos_visitantes", ["fecha"], unique=False)
    op.create_index(op.f("ix_movimientos_visitantes_id"), "movimientos_visitantes", ["id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_movimientos_visitantes_id"), table_name="movimientos_visitantes")
    op.drop_index(op.f("ix_movimientos_visitantes_fecha"), table_name="movimientos_visitantes")
    op.drop_index(op.f("ix_movimientos_visitantes_cedula"), table_name="movimientos_visitantes")
    op.drop_index("idx_mov_vis_turno_fecha", table_name="movimientos_visitantes")
    op.drop_index("idx_mov_vis_punto_fecha", table_name="movimientos_visitantes")
    op.drop_table("movimientos_visitantes")
    op.drop_index(op.f("ix_movimientos_personal_id"), table_name="movimientos_personal")
    op.drop_index(op.f("ix_movimientos_personal_fecha"), table_name="movimientos_personal")
    op.drop_index(op.f("ix_movimientos_personal_cedula"), table_name="movimientos_personal")
    op.drop_index("idx_mov_per_turno_fecha", table_name="movimientos_personal")
    op.drop_table("movimientos_personal")
    op.drop_index(op.f("ix_movimientos_materiales_id"), table_name="movimientos_materiales")
    op.drop_index(op.f("ix_movimientos_materiales_fecha"), table_name="movimientos_materiales")
    op.drop_index("idx_mov_mat_turno_fecha", table_name="movimientos_materiales")
    op.drop_index("idx_mov_mat_punto_fecha", table_name="movimientos_materiales")
    op.drop_table("movimientos_materiales")
    op.drop_index(op.f("ix_eventos_id"), table_name="eventos")
    op.drop_index("idx_evento_sesion_fecha", table_name="eventos")
    op.drop_table("eventos")
    op.drop_index("uq_sesion_activa_por_punto", table_name="sesiones", postgresql_where=sa.text("estado = 'ACTIVA'"))
    op.drop_index(op.f("ix_sesiones_id"), table_name="sesiones")
    op.drop_index("idx_sesion_punto_estado", table_name="sesiones")
    op.drop_index("idx_sesion_fecha_inicio", table_name="sesiones")
    op.drop_index("idx_sesion_dia_operativo", table_name="sesiones")
    op.drop_table("sesiones")
    op.drop_index(op.f("ix_puntos_control_id"), table_name="puntos_control")
    op.drop_table("puntos_control")
    op.drop_index(op.f("ix_importacion_logs_id"), table_name="importacion_logs")
    op.drop_table("importacion_logs")
    op.drop_index(op.f("ix_zonas_id"), table_name="zonas")
    op.drop_table("zonas")
    op.drop_index(op.f("ix_visitantes_id"), table_name="visitantes")
    op.drop_index(op.f("ix_visitantes_cedula"), table_name="visitantes")
    op.drop_table("visitantes")
    op.drop_index(op.f("ix_vehiculos_placa"), table_name="vehiculos")
    op.drop_index(op.f("ix_vehiculos_id"), table_name="vehiculos")
    op.drop_table("vehiculos")
    op.drop_index(op.f("ix_usuarios_usuario"), table_name="usuarios")
    op.drop_index(op.f("ix_usuarios_id"), table_name="usuarios")
    op.drop_table("usuarios")
    op.drop_index(op.f("ix_turnos_id"), table_name="turnos")
    op.drop_table("turnos")
    op.drop_index(op.f("ix_personal_id"), table_name="personal")
    op.drop_index(op.f("ix_personal_cedula"), table_name="personal")
    op.drop_table("personal")
    op.drop_index(op.f("ix_gerencias_id"), table_name="gerencias")
    op.drop_table("gerencias")
    op.drop_index(op.f("ix_estatus_catalogo_id"), table_name="estatus_catalogo")
    op.drop_table("estatus_catalogo")
    op.drop_index(op.f("ix_empresas_foraneas_id"), table_name="empresas_foraneas")
    op.drop_table("empresas_foraneas")
    op.drop_index(op.f("ix_direcciones_id"), table_name="direcciones")
    op.drop_table("direcciones")
    op.drop_index(op.f("ix_condiciones_id"), table_name="condiciones")
    op.drop_table("condiciones")
