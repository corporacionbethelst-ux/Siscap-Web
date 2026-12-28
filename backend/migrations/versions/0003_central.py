"""Habilitar Central y notificar cambios confirmados sin enviar datos personales."""
from alembic import op

revision = "0003_central"
down_revision = "0002_departamentos"
branch_labels = None
depends_on = None

TABLAS = (
    "departamentos", "zonas", "puntos_control", "sesiones",
    "movimientos_personal", "movimientos_materiales", "movimientos_visitantes",
)


def upgrade():
    op.execute("UPDATE departamentos SET estado='activo' WHERE codigo='CENTRAL' AND estado='proximamente'")
    op.create_index("ix_eventos_tipo_fecha", "eventos", ["tipo_evento", "fecha"])
    op.create_index("ix_eventos_area", "eventos_departamentos", ["departamento_id", "evento_id"])
    op.execute("""
        CREATE FUNCTION siscap_notificar() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM pg_notify('siscap_central', '');
            RETURN NULL;
        END $$;
    """)
    for tabla in TABLAS:
        op.execute(f"""
            CREATE TRIGGER central_cambio AFTER INSERT OR UPDATE OR DELETE ON {tabla}
            FOR EACH STATEMENT EXECUTE FUNCTION siscap_notificar()
        """)
    # Las lecturas se auditan, pero nunca deben provocar otro refresco del panel.
    op.execute("""
        CREATE TRIGGER central_evento AFTER INSERT ON eventos FOR EACH ROW
        WHEN (NEW.tipo_evento = 'SEGURIDAD') EXECUTE FUNCTION siscap_notificar()
    """)


def downgrade():
    op.execute("DROP TRIGGER central_evento ON eventos")
    for tabla in TABLAS:
        op.execute(f"DROP TRIGGER central_cambio ON {tabla}")
    op.execute("DROP FUNCTION siscap_notificar()")
    op.drop_index("ix_eventos_area", table_name="eventos_departamentos")
    op.drop_index("ix_eventos_tipo_fecha", table_name="eventos")
    op.execute("UPDATE departamentos SET estado='proximamente' WHERE codigo='CENTRAL' AND estado='activo'")
