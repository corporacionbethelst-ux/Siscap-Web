"""Estructura departamental

Revision ID: 0002_departamentos
Revises: 0001_siscap_v6
Create Date: 2026-12-28 17:51:22.374993

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_departamentos"
down_revision: str | None = "0001_siscap_v6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


MOVIMIENTOS = ("movimientos_personal", "movimientos_materiales", "movimientos_visitantes")
MAESTROS = ("personal", "visitantes", "vehiculos")
OPERACION = ("usuarios", "zonas", "puntos_control", "sesiones", *MOVIMIENTOS, "importacion_logs")


def _crear_catalogo():
    op.create_table(
        "departamentos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=30), nullable=False),
        sa.Column("nombre", sa.String(length=150), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("color", sa.String(length=30), nullable=True),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.CheckConstraint("estado IN ('activo','proximamente','inactivo')", name="ck_departamento_estado"),
        sa.CheckConstraint("tipo IN ('operativo','observacion','central')", name="ck_departamento_tipo"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_table(
        "alcances_sala",
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.Column("departamento_visible_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["departamento_visible_id"],
            ["departamentos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sala_id"],
            ["departamentos.id"],
        ),
        sa.PrimaryKeyConstraint("sala_id", "departamento_visible_id"),
    )
    op.create_table(
        "eventos_departamentos",
        sa.Column("evento_id", sa.Integer(), nullable=False),
        sa.Column("departamento_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["departamento_id"],
            ["departamentos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["evento_id"],
            ["eventos.id"],
        ),
        sa.PrimaryKeyConstraint("evento_id", "departamento_id"),
    )
    op.add_column("eventos", sa.Column("actor_id", sa.Integer(), nullable=True))
    op.add_column("eventos", sa.Column("razon", sa.Text(), nullable=True))
    op.add_column("eventos", sa.Column("instante", sa.DateTime(), nullable=True))
    op.create_foreign_key("fk_evento_actor", "eventos", "usuarios", ["actor_id"], ["id"])
    for tabla in MAESTROS:
        op.create_table(
            f"permisos_{tabla}",
            sa.Column("departamento_id", sa.Integer(), sa.ForeignKey("departamentos.id"), primary_key=True),
            sa.Column("identidad_id", sa.Integer(), sa.ForeignKey(f"{tabla}.id"), primary_key=True),
            sa.Column("puede_editar", sa.Boolean(), nullable=False),
        )


def _comprobar(condicion, mensaje):
    if op.get_bind().scalar(sa.text(f"SELECT EXISTS ({condicion})")):
        raise RuntimeError(mensaje)


def _completar():
    # La revisión es autocontenida. No importar el seed mutable de la aplicación.
    op.execute("""
        INSERT INTO departamentos (codigo, nombre, estado, tipo, orden, color) VALUES
          ('DPP','Departamento de Protección y Prevención','activo','operativo',1,'#2563EB'),
          ('SS','Departamento de Sala Situacional','activo','observacion',2,'#059669'),
          ('CENTRAL','Departamento Central','proximamente','central',3,'#075985')
        ON CONFLICT (codigo) DO NOTHING
    """)
    op.execute("""
        INSERT INTO alcances_sala SELECT s.id, d.id FROM departamentos s, departamentos d
        WHERE s.codigo='SS' AND d.codigo='DPP' ON CONFLICT DO NOTHING
    """)
    for tabla in OPERACION:
        codigo = "CASE WHEN rol='OBSERVADOR_SALA' THEN 'SS' ELSE 'DPP' END" if tabla == "usuarios" else "'DPP'"
        op.execute(f"""
            UPDATE {tabla} SET departamento_id = (SELECT id FROM departamentos WHERE codigo={codigo})
            WHERE departamento_id IS NULL
        """)
    op.execute("""
        UPDATE sesiones s SET punto_control_id = p.id FROM puntos_control p
        WHERE s.punto_control_id IS NULL AND s.departamento_id = p.departamento_id
          AND upper(trim(s.punto_control)) = upper(trim(p.nombre))
    """)
    _comprobar(
        "SELECT 1 FROM sesiones WHERE punto_control_id IS NULL",
        "Hay sesiones sin punto de control identificable. Conciliar los nombres antes de migrar.",
    )
    _comprobar(
        """SELECT 1 FROM sesiones WHERE estado='ACTIVA'
                   GROUP BY punto_control_id HAVING count(*) > 1""",
        "Existen dos sesiones activas para el mismo punto normalizado.",
    )
    for tabla in MAESTROS:
        op.execute(f"""
            INSERT INTO permisos_{tabla} (departamento_id, identidad_id, puede_editar)
            SELECT d.id, m.id, true FROM departamentos d CROSS JOIN {tabla} m
            WHERE d.codigo='DPP' ON CONFLICT DO NOTHING
        """)
    op.execute("""
        INSERT INTO eventos_departamentos (evento_id, departamento_id)
        SELECT e.id, d.id FROM eventos e CROSS JOIN departamentos d
        WHERE d.codigo='DPP' ON CONFLICT DO NOTHING
    """)
    # El texto histórico de las aperturas forzadas incluye nombres completos, no logins.
    op.execute("""
        UPDATE eventos e SET actor_id=u.id FROM usuarios u
        WHERE e.usuario=u.usuario AND e.accion <> 'APERTURA_FORZADA' AND e.actor_id IS NULL
    """)
    op.execute("""
        UPDATE eventos SET instante=fecha + hora::time
        WHERE instante IS NULL AND hora ~ '^([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]$'
    """)


def _indice_punto(columna):
    op.drop_index("uq_sesion_activa_por_punto", table_name="sesiones")
    op.create_index(
        "uq_sesion_activa_por_punto", "sesiones", [columna], unique=True, postgresql_where=sa.text("estado = 'ACTIVA'")
    )


def upgrade() -> None:
    _comprobar(
        "SELECT 1 FROM puntos_control GROUP BY upper(trim(nombre)) HAVING count(*) > 1",
        "Hay puntos ambiguos al normalizar nombres. Conciliar antes de migrar.",
    )
    for tabla in MOVIMIENTOS:
        _comprobar(
            f"SELECT 1 FROM {tabla} WHERE sesion_id IS NULL",
            f"Hay filas sin sesión en {tabla}. Conciliar antes de migrar.",
        )
    _crear_catalogo()
    for tabla in OPERACION:
        op.add_column(tabla, sa.Column("departamento_id", sa.Integer()))
    op.add_column("sesiones", sa.Column("punto_control_id", sa.Integer()))
    _completar()

    for tabla in OPERACION:
        op.alter_column(tabla, "departamento_id", nullable=False)
        op.create_foreign_key(f"fk_{tabla}_departamento", tabla, "departamentos", ["departamento_id"], ["id"])
    for tabla in ("zonas", "puntos_control", "sesiones"):
        op.create_unique_constraint(f"uq_{tabla}_departamento_id", tabla, ["departamento_id", "id"])
    for tabla in ("zonas", "puntos_control"):
        op.create_unique_constraint(f"uq_{tabla}_departamento_nombre", tabla, ["departamento_id", "nombre"])
        op.drop_constraint(f"{tabla}_nombre_key", tabla, type_="unique")
    op.drop_constraint("puntos_control_zona_id_fkey", "puntos_control", type_="foreignkey")
    op.create_foreign_key(
        "fk_punto_zona", "puntos_control", "zonas", ["departamento_id", "zona_id"], ["departamento_id", "id"]
    )
    op.alter_column("sesiones", "punto_control_id", nullable=False)
    op.create_foreign_key(
        "fk_sesion_punto",
        "sesiones",
        "puntos_control",
        ["departamento_id", "punto_control_id"],
        ["departamento_id", "id"],
    )
    _indice_punto("punto_control_id")
    op.create_index("idx_sesiones_departamento_fecha", "sesiones", ["departamento_id", "hora_inicio"])
    for tabla in MOVIMIENTOS:
        op.alter_column(tabla, "sesion_id", nullable=False)
        op.drop_constraint(f"{tabla}_sesion_id_fkey", tabla, type_="foreignkey")
        op.create_foreign_key(
            f"fk_{tabla}_sesion", tabla, "sesiones", ["departamento_id", "sesion_id"], ["departamento_id", "id"]
        )
        op.create_index(f"idx_{tabla}_departamento_fecha", tabla, ["departamento_id", "fecha"])


def downgrade() -> None:
    # v6 no puede representar operaciones separadas ni permisos compartidos.
    _comprobar(
        "SELECT 1 FROM departamentos WHERE codigo NOT IN ('DPP','SS','CENTRAL')",
        "Hay departamentos adicionales. Se requiere conciliación antes de regresar a v6.",
    )
    _comprobar(
        """SELECT 1 WHERE (SELECT count(*) FROM alcances_sala) <> 1 OR NOT EXISTS (
               SELECT 1 FROM alcances_sala a JOIN departamentos s ON a.sala_id=s.id
               JOIN departamentos d ON a.departamento_visible_id=d.id
               WHERE s.codigo='SS' AND d.codigo='DPP')""",
        "La configuración de Sala difiere del alcance global de v6.",
    )
    for tabla in (*OPERACION, "eventos_departamentos", *(f"permisos_{m}" for m in MAESTROS)):
        codigo = "CASE WHEN rol='OBSERVADOR_SALA' THEN 'SS' ELSE 'DPP' END" if tabla == "usuarios" else "'DPP'"
        _comprobar(
            f"SELECT 1 FROM {tabla} t JOIN departamentos d ON t.departamento_id=d.id WHERE d.codigo <> {codigo}",
            f"El alcance de {tabla} no se puede representar en v6.",
        )
    for tabla in MAESTROS:
        _comprobar(
            f"""SELECT 1 FROM {tabla} m LEFT JOIN permisos_{tabla} p ON m.id=p.identidad_id
                       WHERE p.puede_editar IS NOT TRUE""",
            "v6 perdería restricciones sobre identidades.",
        )
    for tabla in MOVIMIENTOS:
        op.drop_index(f"idx_{tabla}_departamento_fecha", table_name=tabla)
        op.drop_constraint(f"fk_{tabla}_sesion", tabla, type_="foreignkey")
        op.alter_column(tabla, "sesion_id", nullable=True)
        op.create_foreign_key(f"{tabla}_sesion_id_fkey", tabla, "sesiones", ["sesion_id"], ["id"])
    op.drop_index("idx_sesiones_departamento_fecha", table_name="sesiones")
    _indice_punto("punto_control")
    op.drop_constraint("fk_sesion_punto", "sesiones", type_="foreignkey")
    op.drop_column("sesiones", "punto_control_id")
    op.drop_constraint("fk_punto_zona", "puntos_control", type_="foreignkey")
    op.create_foreign_key("puntos_control_zona_id_fkey", "puntos_control", "zonas", ["zona_id"], ["id"])
    for tabla in ("zonas", "puntos_control"):
        op.create_unique_constraint(f"{tabla}_nombre_key", tabla, ["nombre"])
    for tabla in OPERACION:
        op.drop_column(tabla, "departamento_id")
    for campo in ("actor_id", "razon", "instante"):
        op.drop_column("eventos", campo)
    for tabla in MAESTROS:
        op.drop_table(f"permisos_{tabla}")
    op.drop_table("eventos_departamentos")
    op.drop_table("alcances_sala")
    op.drop_table("departamentos")
