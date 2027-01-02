"""Entrega y recepción de guardia por territorio de Sala."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0009_relevos_ss"
down_revision = "0008_envios_ss"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ss_relevos",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("sala_id", sa.Integer(), sa.ForeignKey("departamentos.id"), nullable=False),
        sa.Column("territorio_id", sa.Uuid(), nullable=False),
        sa.Column("saliente_id", sa.Integer(), sa.ForeignKey("usuarios.id"), nullable=False),
        sa.Column("entrega", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evento_entrega", sa.Integer(), sa.ForeignKey("eventos.id"), unique=True, nullable=False),
        sa.Column("nota", sa.String(500), nullable=False),
        sa.Column("parte", JSONB(), nullable=False),
        sa.Column("entrante_id", sa.Integer(), sa.ForeignKey("usuarios.id")),
        sa.Column("recepcion", sa.DateTime(timezone=True)),
        sa.Column("evento_recepcion", sa.Integer(), sa.ForeignKey("eventos.id"), unique=True),
        sa.Column("respuesta", sa.String(500)),
        sa.Column("al_recibir", JSONB()),
        sa.ForeignKeyConstraint(["sala_id", "territorio_id"], ["ss_territorios.sala_id", "ss_territorios.id"]),
        sa.UniqueConstraint("sala_id", "id"),
        sa.CheckConstraint(
            "(recepcion IS NULL AND entrante_id IS NULL AND evento_recepcion IS NULL AND respuesta IS NULL"
            " AND al_recibir IS NULL)"
            " OR (recepcion IS NOT NULL AND recepcion >= entrega AND entrante_id IS NOT NULL "
            "AND entrante_id <> saliente_id"
            " AND evento_recepcion IS NOT NULL AND al_recibir IS NOT NULL)"
        ),
    )
    op.create_index(
        "uq_ss_relevo_pendiente",
        "ss_relevos",
        ["territorio_id"],
        unique=True,
        postgresql_where=sa.text("recepcion IS NULL"),
    )
    op.create_index("ix_ss_relevo_historial", "ss_relevos", ["sala_id", "territorio_id", "entrega"])
    op.execute("""
        CREATE FUNCTION ss_proteger_relevo() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' OR OLD.recepcion IS NOT NULL OR NEW.recepcion IS NULL OR
               ROW(NEW.id,NEW.sala_id,NEW.territorio_id,NEW.saliente_id,NEW.entrega,NEW.evento_entrega,NEW.nota,NEW.parte)
               IS DISTINCT FROM
               ROW(OLD.id,OLD.sala_id,OLD.territorio_id,OLD.saliente_id,OLD.entrega,OLD.evento_entrega,OLD.nota,OLD.parte)
            THEN RAISE EXCEPTION 'Relevo protegido';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER ss_proteger BEFORE UPDATE OR DELETE ON ss_relevos
            FOR EACH ROW EXECUTE FUNCTION ss_proteger_relevo();
        CREATE TRIGGER ss_cambio AFTER INSERT OR UPDATE ON ss_relevos
            FOR EACH STATEMENT EXECUTE FUNCTION ss_notificar();
    """)


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM ss_relevos)")):
        raise RuntimeError("Reversión bloqueada. Hay partes de guardia en Sala.")
    op.drop_table("ss_relevos")
    op.execute("DROP FUNCTION ss_proteger_relevo()")
