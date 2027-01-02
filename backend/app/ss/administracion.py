"""Configuración inicial desde el directorio central sin permisos por defecto."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.cuentas import BD, Admin, cuenta
from app.core.security import validar_cuenta
from app.crud.auditoria import auditar
from app.models.models import Usuario
from app.models.ss import Acceso, Formato, Territorio, Tipo, Version
from app.schemas.central import Motivo
from app.ss.esquemas import Catalogo, Permiso
from app.ss.permisos import PERFILES, ahora, destinatario_habilitado, revocar, sala_id, utc, vigentes

router = APIRouter(prefix="/api/central/ss/admin", tags=["Sala · Administración"])


def guardar(db, actor, sid, registro, accion, motivo):
    try:
        db.flush()
        resultado = {"id": str(registro.id)}
        detalle = dict(resultado)
        if isinstance(registro, Acceso):
            detalle.update(
                usuario_id=registro.usuario_id, territorio_id=str(registro.territorio_id), capacidad=registro.capacidad
            )
        auditar(db, actor, "SS_" + accion, [sid], motivo, datos=detalle)
        db.commit()
        return resultado
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Conflicto en el catálogo o permiso de Sala") from exc


@router.get("/configuracion")
def configuracion(db: BD, actor: Admin):
    sid = sala_id(db)

    def lista(modelo):
        return [
            dict(id=x.id, codigo=x.codigo, nombre=x.nombre)
            for x in db.scalars(
                select(modelo).where(modelo.sala_id == sid, modelo.activo.is_(True)).order_by(modelo.codigo)
            )
        ]

    t = ahora()
    permisos = [
        dict(id=x.id, usuario_id=x.usuario_id, territorio_id=x.territorio_id, capacidad=x.capacidad, hasta=x.hasta)
        for x in db.scalars(select(Acceso).where(Acceso.sala_id == sid, *vigentes(t)))
    ]
    territorios = lista(Territorio)
    cobertura = set(
        db.scalars(
            select(Acceso.territorio_id)
            .join(Usuario, Usuario.id == Acceso.usuario_id)
            .where(Acceso.sala_id == sid, Acceso.capacidad == "monitoreo", *vigentes(t), destinatario_habilitado())
            .execution_options(identificar_usuario=True)
        )
    )
    datos = dict(
        territorios=territorios,
        tipos=lista(Tipo),
        permisos=permisos,
        sin_cobertura=[x["id"] for x in territorios if x["id"] not in cobertura],
    )
    auditar(db, actor, "SS_CONFIGURACION", [sid], "Consulta de permisos", lectura=True)
    db.commit()
    return datos


@router.post("/catalogos/{nombre}", status_code=201)
def crear(nombre: Literal["territorios", "tipos"], datos: Catalogo, db: BD, actor: Admin):
    sid = sala_id(db)
    modelo = Territorio if nombre == "territorios" else Tipo
    registro = modelo(sala_id=sid, codigo=datos.codigo, nombre=datos.nombre)
    db.add(registro)
    if nombre == "tipos":
        # La v1 común se conserva para territorios que aún no han publicado un formato.
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(409, "Código de tipo duplicado") from exc
        formato = Formato(sala_id=sid, tipo_id=registro.id, nombre="Intervención", creador_id=actor.id)
        db.add(formato)
        db.flush()
        db.add(
            Version(
                sala_id=sid,
                formato_id=formato.id,
                numero=1,
                autor_id=actor.id,
                publicada=ahora(),
                esquema={"obligatorios": ["actuacion", "resultado", "observaciones"]},
            )
        )
    return guardar(db, actor, sid, registro, "ALTA_" + nombre.upper(), datos.razon)


@router.post("/permisos", status_code=201)
def otorgar(datos: Permiso, db: BD, actor: Admin):
    sid = sala_id(db)
    usuario = cuenta(db, datos.usuario_id, modificar=True)
    validar_cuenta(db, usuario)
    if datos.capacidad not in PERFILES.get(usuario.rol, set()):
        raise HTTPException(409, "Capacidad incompatible con el perfil")
    if not db.scalar(
        select(Territorio.id).where(
            Territorio.sala_id == sid, Territorio.id == datos.territorio_id, Territorio.activo.is_(True)
        )
    ):
        raise HTTPException(404, "Territorio inexistente")
    t = ahora()
    hasta = utc(datos.hasta) if datos.hasta else None
    if hasta and hasta <= t:
        raise HTTPException(422, "Indique un vencimiento futuro")
    previo = db.scalar(
        select(Acceso).where(
            Acceso.usuario_id == usuario.id,
            Acceso.territorio_id == datos.territorio_id,
            Acceso.capacidad == datos.capacidad,
            *vigentes(t),
        )
    )
    if previo:
        raise HTTPException(409, "El permiso ya está vigente")
    acceso = Acceso(
        sala_id=sid,
        usuario_id=usuario.id,
        territorio_id=datos.territorio_id,
        capacidad=datos.capacidad,
        desde=t,
        hasta=hasta,
        motivo=datos.razon,
        otorgante_id=actor.id,
    )
    db.add(acceso)
    return guardar(db, actor, sid, acceso, "OTORGAR", datos.razon)


@router.post("/permisos/{permiso_id}/revocar")
def retirar_permiso(permiso_id: UUID, datos: Motivo, db: BD, actor: Admin):
    sid = sala_id(db)
    uid = db.scalar(select(Acceso.usuario_id).where(Acceso.id == permiso_id, Acceso.sala_id == sid))
    if uid is None:
        raise HTTPException(404, "Permiso inexistente")
    usuario = cuenta(db, uid, modificar=True)
    acceso = db.get(Acceso, permiso_id, populate_existing=True)
    if acceso.revocado:
        raise HTTPException(409, "Permiso ya revocado")
    revocar(acceso, actor, datos.razon)
    usuario.version_acceso += 1
    return guardar(db, actor, sid, acceso, "REVOCAR", datos.razon)
