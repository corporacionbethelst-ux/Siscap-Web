"""Cada entrega conserva la regla vigente en su parte inmutable."""

from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import func, select

from app.core.config import get_settings
from app.crud.auditoria import auditar
from app.models.ss import HitoGuardia, ReglaGuardia, Relevo, Territorio
from app.ss.esquemas import Envio
from app.ss.permisos import GESTOR, ahora, utc

AVISO = timedelta(minutes=5)


class Ajuste(Envio):
    territorio_id: UUID
    revision: int = Field(ge=0)
    minutos: int = Field(ge=6, le=1440)
    adicional: int = Field(ge=1, le=1440)
    razon: str = Field(min_length=8, max_length=500)


class Medida(Envio):
    texto: str = Field(min_length=8, max_length=500)


def inicial():
    return dict(minutos=get_settings().SS_MINUTOS_RELEVO, adicional=10, revision=0)


def vigente(db, tid):
    r = db.scalar(
        select(ReglaGuardia).where(ReglaGuardia.territorio_id == tid).order_by(ReglaGuardia.evento_id.desc()).limit(1)
    )
    return dict(minutos=r.minutos, adicional=r.adicional, revision=r.evento_id) if r else inicial()


def configurar(db, ctx, datos):
    tid = datos.territorio_id
    ctx.territorio(tid)
    if tid not in ctx.escalar:
        raise HTTPException(403, "Se requiere permiso de escalamiento")
    db.execute(select(Territorio.id).where(Territorio.id == tid).with_for_update())
    anterior = vigente(db, tid)
    if anterior["revision"] != datos.revision:
        raise HTTPException(409, "El plazo cambió. Vuelve a revisar la regla.")
    evento = auditar(
        db,
        ctx.usuario,
        "SS_PLAZO_GUARDIA",
        [ctx.sala],
        datos.razon,
        datos=dict(territorio_id=tid, anterior=anterior, minutos=datos.minutos, adicional=datos.adicional),
    )
    db.flush()
    db.add(
        ReglaGuardia(
            sala_id=ctx.sala, territorio_id=tid, evento_id=evento.id, minutos=datos.minutos, adicional=datos.adicional
        )
    )
    return dict(territorio_id=tid, revision=evento.id)


def medir(entrega, recepcion, instante, plazo=None):
    regla = plazo or inicial()
    inicio = utc(entrega)
    fin = utc(recepcion) if recepcion else instante
    limite = inicio + timedelta(minutes=regla["minutos"])
    central = limite + timedelta(minutes=regla["adicional"])
    if recepcion:
        estado = "tarde" if fin > limite else "a_tiempo"
    elif fin > limite:
        estado = "demora"
    elif fin >= limite - AVISO:
        estado = "proximo"
    else:
        estado = "espera"
    return dict(
        estado=estado,
        minutos=regla["minutos"],
        central=central,
        nivel="central" if fin >= central else "supervision" if fin > limite else None,
        limite=limite,
        segundos=max(0, int((fin - inicio).total_seconds())),
        demora_s=max(0, int((fin - limite).total_seconds())),
    )


def registrar_niveles(db, r, t):
    # Con el relevo bloqueado. Recupera hitos incluso si se recibe entre dos ciclos.
    m = medir(r.entrega, r.recepcion, t, r.parte.get("plazo"))
    if not m["nivel"]:
        return False
    previos = set(db.scalars(select(HitoGuardia.etapa).where(HitoGuardia.relevo_id == r.id)))
    for etapa, fecha in (("supervision", m["limite"]), ("central", m["central"])):
        if etapa not in previos and (etapa == "supervision" or m["nivel"] == "central"):
            db.add(HitoGuardia(sala_id=r.sala_id, relevo_id=r.id, etapa=etapa, fecha=fecha))
    return True


def revisar(db, t):
    for r in db.scalars(
        select(Relevo)
        .where(Relevo.recepcion.is_(None), Relevo.entrega < t - timedelta(minutes=6))
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    ):
        registrar_niveles(db, r, t)
    db.commit()


def historial(db, rid):
    return db.scalars(
        select(HitoGuardia).where(HitoGuardia.relevo_id == rid).order_by(HitoGuardia.fecha, HitoGuardia.etapa.desc())
    ).all()


def corregir(db, ctx, r, datos):
    t = ahora()
    central = ctx.usuario.rol == GESTOR
    if central and r.territorio_id not in ctx.escalar:
        raise HTTPException(403, "Falta permiso de escalamiento")
    if not r.recepcion or medir(r.entrega, r.recepcion, t, r.parte.get("plazo"))["estado"] != "tarde":
        raise HTTPException(409, "Solo se corrigen recepciones tardías")
    previas = {h.etapa: h for h in historial(db, r.id)}
    etapa = "verificacion" if central else "accion"
    if etapa in previas or (central and "accion" not in previas):
        raise HTTPException(409, "La etapa no está disponible. Actualiza el parte.")
    if central and previas["accion"].actor_id == ctx.usuario.id:
        raise HTTPException(403, "La verificación requiere otro responsable")
    evento = auditar(
        db,
        ctx.usuario,
        "SS_" + etapa.upper() + "_GUARDIA",
        [ctx.sala],
        "Seguimiento de recepción tardía",
        datos=dict(relevo_id=r.id, territorio_id=r.territorio_id),
    )
    db.flush()
    db.add(
        HitoGuardia(
            sala_id=ctx.sala,
            relevo_id=r.id,
            etapa=etapa,
            fecha=t,
            actor_id=ctx.usuario.id,
            evento_id=evento.id,
            texto=datos.texto,
        )
    )
    return dict(id=r.id, territorio_id=r.territorio_id, etapa=etapa)


def resumen(db, ctx):
    # Una sola entrega pendiente por territorio. No cargar las filas de los partes históricos.
    t = ahora()
    alcance = (Relevo.sala_id == ctx.sala, Relevo.territorio_id.in_(ctx.zonas))
    total, recibidos = db.execute(select(func.count(Relevo.id), func.count(Relevo.recepcion)).where(*alcance)).one()
    demora = proximo = central = 0
    for entrega, regla in db.execute(
        select(Relevo.entrega, Relevo.parte["plazo"]).where(*alcance, Relevo.recepcion.is_(None))
    ):
        m = medir(entrega, None, t, regla)
        demora += int(m["estado"] == "demora")
        proximo += int(m["estado"] == "proximo")
        central += int(m["nivel"] == "central")
    hitos = db.scalar(
        select(func.count(HitoGuardia.id)).join(Relevo, Relevo.id == HitoGuardia.relevo_id).where(*alcance)
    )
    return dict(
        relevos=dict(pendientes=total - recibidos, version=total + recibidos + hitos),
        alertas_relevos=dict(demora=demora, proximo=proximo),
        guardias_central=central,
    )
