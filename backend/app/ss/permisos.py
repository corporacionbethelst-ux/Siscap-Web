"""Permisos propios de Sala. Nunca habilitar el ámbito de escritura operativo."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from fastapi import Depends, HTTPException
from sqlalchemy import or_, select

from app.core.security import GESTOR, ROLES_SS, autenticar, require_central
from app.db.session import get_db
from app.models.models import Departamento, Usuario
from app.models.ss import Acceso, Territorio

CAMPO = "REPORTANTE_SS"
OPERADOR = "OPERADOR_SS"
SUPERVISOR = "SUPERVISOR_SS"
PERFILES = {
    CAMPO: {"gestion"},
    OPERADOR: {"gestion", "gps", "evidencias"},
    SUPERVISOR: {"gestion", "gps", "evidencias", "publicar", "exportar", "comunicar"},
    GESTOR: {"monitoreo", "gps", "escalar", "evidencias", "exportar", "comunicar"},
}


def ahora():
    return datetime.now(UTC)


def utc(t):
    # SQLite devuelve las fechas guardadas en UTC sin tzinfo.
    return t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)


def sala_id(db):
    sid = db.scalar(
        select(Departamento.id).where(
            Departamento.codigo == "SS", Departamento.tipo == "observacion", Departamento.estado == "activo"
        )
    )
    if not sid:
        raise HTTPException(403, "Sala inactiva")
    return sid


def vigentes(t):
    return (Acceso.revocado.is_(None), Acceso.desde <= t, or_(Acceso.hasta.is_(None), Acceso.hasta > t))


def destinatario_habilitado():
    # Las concesiones previas a la activación se conservan para poder revocarlas.
    central = (
        select(Departamento.id)
        .where(Departamento.codigo == "CENTRAL", Departamento.tipo == "central", Departamento.estado == "activo")
        .correlate(None)
    )
    gestor = (Usuario.rol == GESTOR) & (Acceso.capacidad == "monitoreo") & Usuario.departamento_id.in_(central)
    supervisor = (
        (Usuario.rol == SUPERVISOR) & (Acceso.capacidad == "gestion") & (Usuario.departamento_id == Acceso.sala_id)
    )
    return (Usuario.estatus == "ACTIVO") & Usuario.temporal_hasta.is_(None) & (gestor | supervisor)


def concesiones(db, usuario):
    return db.execute(
        select(Acceso.territorio_id, Acceso.capacidad, Territorio.nombre)
        .join(Territorio, Territorio.id == Acceso.territorio_id)
        .join(Departamento, Departamento.id == Acceso.sala_id)
        .where(
            Acceso.usuario_id == usuario.id,
            *vigentes(ahora()),
            Territorio.activo.is_(True),
            Departamento.codigo == "SS",
            Departamento.tipo == "observacion",
            Departamento.estado == "activo",
            Acceso.capacidad.in_(PERFILES[usuario.rol]),
        )
        .order_by(Territorio.nombre, Acceso.capacidad)
    ).all()


def permisos_cuenta(db, usuario):
    if usuario.rol not in PERFILES:
        return []
    return [f"Sala · {nombre} · {permiso}" for _, permiso, nombre in concesiones(db, usuario)]


def revocar(acceso, actor, motivo):
    acceso.revocado = ahora()
    acceso.revocador_id = actor.id
    acceso.motivo_revocacion = motivo


def retirar(db, usuario, actor, motivo):
    if usuario.rol in PERFILES:
        for acceso in db.scalars(select(Acceso).where(Acceso.usuario_id == usuario.id, Acceso.revocado.is_(None))):
            revocar(acceso, actor, motivo)


@dataclass(frozen=True)
class Ambito:
    usuario: Usuario
    sala: int
    zonas: frozenset[UUID]
    gps: frozenset[UUID]
    escalar: frozenset[UUID]
    evidencias: frozenset[UUID]
    publicar: frozenset[UUID]
    exportar: frozenset[UUID]
    comunicar: frozenset[UUID] = frozenset()

    def exigir(self, *roles):
        if self.usuario.rol not in roles:
            raise HTTPException(403, "Acción no autorizada para este perfil")

    def territorio(self, tid):
        if tid not in self.zonas:
            raise HTTPException(404, "Territorio inexistente")


def resolver(db, usuario, central=False):
    if central:
        if usuario.rol != GESTOR:
            raise HTTPException(403, "Se requiere un gestor autorizado")
    elif usuario.rol not in ROLES_SS:
        raise HTTPException(403, "Se requiere un perfil de operación de Sala")
    sid = sala_id(db)
    filas = concesiones(db, usuario)

    def zonas(clave):
        return frozenset(tid for tid, cap, _ in filas if cap == clave)

    ambito = zonas("monitoreo" if central else "gestion")
    if not ambito:
        raise HTTPException(403, "Sin territorios habilitados")
    return Ambito(
        usuario,
        sid,
        ambito,
        ambito & zonas("gps"),
        ambito & zonas("escalar"),
        ambito & zonas("evidencias"),
        ambito & zonas("publicar"),
        ambito & zonas("exportar"),
        ambito & zonas("comunicar"),
    )


def sala(db=Depends(get_db), usuario=Depends(autenticar)):
    return resolver(db, usuario)


def central(db=Depends(get_db), usuario=Depends(require_central)):
    return resolver(db, usuario, True)
