"""Expedientes de Sala. Ninguna tabla hereda el departamento predeterminado de DPP."""

from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.db.session import Base

FECHA = DateTime(timezone=True)
DATOS = JSON().with_variant(JSONB(), "postgresql")


def cuenta(opcional=False):
    return Column(Integer, ForeignKey("usuarios.id"), nullable=opcional)


def ref(nombre, tabla):
    return ForeignKeyConstraint(["sala_id", nombre], [f"{tabla}.sala_id", f"{tabla}.id"])


def claves(*otras):
    return (UniqueConstraint("sala_id", "id"), *otras)


def unico(nombre, campo, condicion):
    return Index(nombre, campo, unique=True, postgresql_where=text(condicion), sqlite_where=text(condicion))


class Registro:
    id = Column(Uuid, primary_key=True, default=uuid4)
    sala_id = Column(Integer, ForeignKey("departamentos.id"), nullable=False)


class Territorio(Registro, Base):
    __tablename__ = "ss_territorios"
    codigo = Column(String(30), nullable=False)
    nombre = Column(String(150), nullable=False)
    activo = Column(Boolean, nullable=False, default=True)
    __table_args__ = claves(UniqueConstraint("sala_id", "codigo"))


class Tipo(Registro, Base):
    __tablename__ = "ss_tipos"
    codigo = Column(String(30), nullable=False)
    nombre = Column(String(150), nullable=False)
    activo = Column(Boolean, nullable=False, default=True)
    __table_args__ = claves(UniqueConstraint("sala_id", "codigo"))


class Acceso(Registro, Base):
    __tablename__ = "ss_accesos"
    usuario_id = cuenta()
    territorio_id = Column(Uuid, nullable=False)
    capacidad = Column(String(25), nullable=False)
    desde = Column(FECHA, nullable=False)
    hasta = Column(FECHA)
    otorgante_id = cuenta()
    motivo = Column(String(500), nullable=False)
    revocado = Column(FECHA)
    revocador_id = cuenta(True)
    motivo_revocacion = Column(String(500))
    __table_args__ = claves(
        ref("territorio_id", "ss_territorios"),
        CheckConstraint("hasta IS NULL OR hasta > desde"),
        CheckConstraint("otorgante_id <> usuario_id"),
        Index("ix_ss_acceso", "usuario_id", "sala_id", "territorio_id", "capacidad"),
    )


class Caso(Registro, Base):
    __tablename__ = "ss_casos"
    codigo = Column(String(40), nullable=False)
    territorio_id = Column(Uuid, nullable=False)
    tipo_id = Column(Uuid, nullable=False)
    titulo = Column(String(150), nullable=False)
    prioridad = Column(String(10), nullable=False)
    estado = Column(String(20), nullable=False)
    revision = Column(Integer, nullable=False, default=1)
    creado = Column(FECHA, nullable=False)
    __table_args__ = claves(
        UniqueConstraint("sala_id", "territorio_id", "id"),
        UniqueConstraint("sala_id", "codigo"),
        ref("territorio_id", "ss_territorios"),
        ref("tipo_id", "ss_tipos"),
        CheckConstraint("estado IN ('reportado','en_verificacion','en_atencion','resuelto','cerrado')"),
        CheckConstraint("prioridad IN ('critica','alta','media','baja')"),
        Index("ix_ss_bandeja", "sala_id", "territorio_id", "estado", "creado"),
    )


class Hallazgo(Registro, Base):
    __tablename__ = "ss_hallazgos"
    territorio_id = Column(Uuid, nullable=False)
    autor_id = cuenta()
    caso_id = Column(Uuid)
    tipo_id = Column(Uuid, nullable=False)
    relato = Column(Text, nullable=False)
    ubicacion = Column(String(250), nullable=False)
    latitud = Column(Float)
    longitud = Column(Float)
    precision_m = Column(Float)
    prioridad = Column(String(10), nullable=False)
    observado = Column(FECHA, nullable=False)
    recibido = Column(FECHA, nullable=False)
    estado = Column(String(12), nullable=False, default="pendiente")
    __table_args__ = claves(
        ref("territorio_id", "ss_territorios"),
        ref("tipo_id", "ss_tipos"),
        ForeignKeyConstraint(
            ["sala_id", "territorio_id", "caso_id"], ["ss_casos.sala_id", "ss_casos.territorio_id", "ss_casos.id"]
        ),
        CheckConstraint(
            "(estado='vinculado' AND caso_id IS NOT NULL) OR (estado IN ('pendiente','descartado') AND caso_id IS NULL)"
        ),
        CheckConstraint("prioridad IN ('critica','alta','media','baja')"),
        Index("ix_ss_recepcion", "sala_id", "territorio_id", "estado", "recibido"),
        Index("ix_ss_vinculo", "caso_id"),
    )


class Ciclo(Registro, Base):
    __tablename__ = "ss_ciclos"
    caso_id = Column(Uuid, nullable=False)
    numero = Column(Integer, nullable=False)
    inicio = Column(FECHA, nullable=False)
    limite_atencion = Column(FECHA, nullable=False)
    limite_resolucion = Column(FECHA, nullable=False)
    primera_atencion = Column(FECHA)
    resolucion = Column(FECHA)
    cierre = Column(FECHA)
    __table_args__ = claves(
        ref("caso_id", "ss_casos"),
        UniqueConstraint("caso_id", "numero"),
        UniqueConstraint("sala_id", "caso_id", "id"),
        unico("uq_ss_ciclo", "caso_id", "cierre IS NULL"),
        Index("ix_ss_limites", "sala_id", "cierre", "limite_atencion", "limite_resolucion"),
    )


class Asignacion(Registro, Base):
    __tablename__ = "ss_asignaciones"
    ciclo_id = Column(Uuid, nullable=False)
    responsable_id = cuenta()
    asignador_id = cuenta()
    asignada = Column(FECHA, nullable=False)
    aceptada = Column(FECHA)
    fin = Column(FECHA)
    __table_args__ = claves(ref("ciclo_id", "ss_ciclos"), unico("uq_ss_asignacion", "ciclo_id", "fin IS NULL"))


class Formato(Registro, Base):
    __tablename__ = "ss_formatos"
    tipo_id = Column(Uuid, nullable=False)
    nombre = Column(String(150), nullable=False)
    creador_id = cuenta()
    __table_args__ = claves(ref("tipo_id", "ss_tipos"), UniqueConstraint("sala_id", "tipo_id"))


class Version(Registro, Base):
    __tablename__ = "ss_versiones"
    formato_id = Column(Uuid, nullable=False)
    numero = Column(Integer, nullable=False)
    esquema = Column(DATOS, nullable=False)
    publicada = Column(FECHA, nullable=False)
    autor_id = cuenta()
    __table_args__ = claves(ref("formato_id", "ss_formatos"), UniqueConstraint("formato_id", "numero"))


class Respuesta(Registro, Base):
    __tablename__ = "ss_respuestas"
    ciclo_id = Column(Uuid, nullable=False)
    version_id = Column(Uuid, nullable=False)
    autor_id = cuenta()
    contenido = Column(DATOS, nullable=False)
    fecha = Column(FECHA, nullable=False)
    __table_args__ = claves(ref("ciclo_id", "ss_ciclos"), ref("version_id", "ss_versiones"))


class Evidencia(Registro, Base):
    __tablename__ = "ss_evidencias"
    hallazgo_id = Column(Uuid)
    respuesta_id = Column(Uuid)
    autor_id = cuenta()
    clave_privada = Column(String(255), nullable=False, unique=True)
    huella = Column(String(64), nullable=False)
    tipo = Column(String(80), nullable=False)
    bytes = Column(Integer, nullable=False)
    fecha = Column(FECHA, nullable=False)
    conservar_hasta = Column(FECHA)
    __table_args__ = claves(
        ref("hallazgo_id", "ss_hallazgos"),
        ref("respuesta_id", "ss_respuestas"),
        CheckConstraint("(hallazgo_id IS NULL) <> (respuesta_id IS NULL)"),
        CheckConstraint("bytes > 0"),
    )


class Historial(Registro, Base):
    __tablename__ = "ss_historial"
    evento_id = Column(Integer, ForeignKey("eventos.id"), nullable=False, unique=True)
    hallazgo_id = Column(Uuid)
    caso_id = Column(Uuid)
    ciclo_id = Column(Uuid)
    actor_id = cuenta()
    accion = Column(String(30), nullable=False)
    cambio = Column(DATOS, nullable=False)
    motivo = Column(String(500))
    instante = Column(FECHA, nullable=False)
    __table_args__ = claves(
        ref("caso_id", "ss_casos"),
        ref("hallazgo_id", "ss_hallazgos"),
        ForeignKeyConstraint(
            ["sala_id", "caso_id", "ciclo_id"], ["ss_ciclos.sala_id", "ss_ciclos.caso_id", "ss_ciclos.id"]
        ),
        CheckConstraint("caso_id IS NOT NULL OR (hallazgo_id IS NOT NULL AND ciclo_id IS NULL)"),
        Index("ix_ss_historia", "caso_id", "instante"),
    )


class Aviso(Registro, Base):
    __tablename__ = "ss_avisos"
    historial_id = Column(Uuid, nullable=False)
    destinatario_id = cuenta()
    canal = Column(String(16), nullable=False, default="interno")
    estado = Column(String(20), nullable=False, default="pendiente")
    acuse = Column(FECHA)
    __table_args__ = claves(
        ref("historial_id", "ss_historial"), UniqueConstraint("historial_id", "destinatario_id", "canal")
    )


class Intento(Registro, Base):
    __tablename__ = "ss_intentos"
    aviso_id = Column(Uuid, nullable=False)
    numero = Column(Integer, nullable=False)
    fecha = Column(FECHA, nullable=False)
    resultado = Column(String(50), nullable=False)
    __table_args__ = claves(ref("aviso_id", "ss_avisos"), UniqueConstraint("aviso_id", "numero"))


class Solicitud(Registro, Base):
    """Reserva transaccional de la clave del cliente para reintentos de operaciones."""

    __tablename__ = "ss_solicitudes"
    actor_id = cuenta()
    clave = Column(Uuid, nullable=False)
    huella = Column(String(64), nullable=False)
    resultado = Column(DATOS, nullable=False)
    __table_args__ = claves(UniqueConstraint("sala_id", "actor_id", "clave"))


class Archivo(Base):
    """El contenido privado se consulta por separado de los metadatos."""

    __tablename__ = "ss_archivos"
    evidencia_id = Column(Uuid, ForeignKey("ss_evidencias.id"), primary_key=True)
    contenido = Column(LargeBinary, nullable=False)


class Suscripcion(Registro, Base):
    guardias = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    __tablename__ = "ss_suscripciones"
    usuario_id = cuenta()
    territorio_id = Column(Uuid, nullable=False)
    canal = Column(String(10), nullable=False)
    modo = Column(String(10), nullable=False)
    destino = Column(String(64), nullable=False)
    avisos = Column(String(10), nullable=False)
    frecuencia = Column(String(10), nullable=False)
    hora = Column(String(5), nullable=False)
    dia = Column(Integer, nullable=False)
    formato = Column(String(4), nullable=False)
    creada = Column(FECHA, nullable=False)
    baja = Column(FECHA)
    __table_args__ = claves(
        ref("territorio_id", "ss_territorios"),
        Index(
            "uq_ss_suscripcion_activa",
            "sala_id",
            "usuario_id",
            "territorio_id",
            "canal",
            unique=True,
            postgresql_where=text("baja IS NULL"),
            sqlite_where=text("baja IS NULL"),
        ),
    )


class Salida(Registro, Base):
    __tablename__ = "ss_salidas"
    suscripcion_id = Column(Uuid, nullable=False)
    usuario_id = cuenta()
    canal = Column(String(10), nullable=False)
    clave = Column(String(120), nullable=False)
    resumen = Column(String(200), nullable=False)
    desde = Column(String(10))
    hasta = Column(String(10))
    estado = Column(String(20), nullable=False, default="pendiente")
    creada = Column(FECHA, nullable=False)
    proxima = Column(FECHA, nullable=False)
    proveedor = Column(String(255), unique=True)
    registro = Column(DATOS, nullable=False, default=list)
    __table_args__ = claves(
        ref("suscripcion_id", "ss_suscripciones"),
        UniqueConstraint("sala_id", "usuario_id", "canal", "clave"),
        Index("ix_ss_salidas_turno", "estado", "proxima"),
    )


class Relevo(Registro, Base):
    __tablename__ = "ss_relevos"
    territorio_id = Column(Uuid, nullable=False)
    saliente_id = cuenta()
    entrega = Column(FECHA, nullable=False)
    evento_entrega = Column(Integer, ForeignKey("eventos.id"), nullable=False, unique=True)
    nota = Column(String(500), nullable=False)
    parte = Column(DATOS, nullable=False)
    entrante_id = cuenta(True)
    recepcion = Column(FECHA)
    evento_recepcion = Column(Integer, ForeignKey("eventos.id"), unique=True)
    respuesta = Column(String(500))
    al_recibir = Column(JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql"))
    __table_args__ = claves(
        ref("territorio_id", "ss_territorios"),
        CheckConstraint(
            "(recepcion IS NULL AND entrante_id IS NULL AND evento_recepcion IS NULL AND respuesta IS NULL"
            " AND al_recibir IS NULL)"
            " OR (recepcion IS NOT NULL AND recepcion >= entrega AND entrante_id IS NOT NULL "
            "AND entrante_id <> saliente_id"
            " AND evento_recepcion IS NOT NULL AND al_recibir IS NOT NULL)"
        ),
        unico("uq_ss_relevo_pendiente", "territorio_id", "recepcion IS NULL"),
        Index("ix_ss_relevo_historial", "sala_id", "territorio_id", "entrega"),
    )


class ReglaGuardia(Registro, Base):
    __tablename__ = "ss_reglas_guardia"
    territorio_id = Column(Uuid, nullable=False)
    minutos = Column(Integer, nullable=False)
    adicional = Column(Integer, nullable=False)
    evento_id = Column(Integer, ForeignKey("eventos.id"), nullable=False, unique=True)
    __table_args__ = claves(
        ref("territorio_id", "ss_territorios"),
        CheckConstraint("minutos BETWEEN 6 AND 1440 AND adicional BETWEEN 1 AND 1440"),
        Index("ix_ss_regla_vigente", "territorio_id", "evento_id"),
    )


class HitoGuardia(Registro, Base):
    __tablename__ = "ss_hitos_guardia"
    relevo_id = Column(Uuid, nullable=False)
    etapa = Column(String(16), nullable=False)
    fecha = Column(FECHA, nullable=False)
    actor_id = cuenta(True)
    evento_id = Column(Integer, ForeignKey("eventos.id"), unique=True)
    texto = Column(String(500))
    __table_args__ = claves(
        ref("relevo_id", "ss_relevos"),
        UniqueConstraint("relevo_id", "etapa"),
        CheckConstraint(
            "(etapa IN ('supervision','central') AND actor_id IS NULL AND evento_id IS NULL AND texto IS NULL)"
            " OR (etapa IN ('accion','verificacion') AND actor_id IS NOT NULL AND evento_id IS NOT NULL "
            "AND texto IS NOT NULL)"
        ),
    )
