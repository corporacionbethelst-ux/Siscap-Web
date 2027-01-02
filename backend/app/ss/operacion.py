"""Transacciones de expediente. Los cambios de estado se ejecutan bajo bloqueo del caso."""

import hashlib
import json
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.crud.auditoria import auditar
from app.models.models import Usuario
from app.models.ss import (
    Acceso,
    Asignacion,
    Aviso,
    Caso,
    Ciclo,
    Hallazgo,
    Historial,
    Respuesta,
    Solicitud,
    Tipo,
)
from app.ss import formatos, fotos
from app.ss.permisos import CAMPO, OPERADOR, SUPERVISOR, ahora, destinatario_habilitado, utc, vigentes

# Objetivos iniciales de ensayo, en minutos. Cada ciclo conserva los límites aplicados.
PLAZOS = {"critica": (5, 120), "alta": (15, 480), "media": (30, 1440), "baja": (60, 4320)}


def calcular(ciclo, prioridad):
    atencion, resolucion = PLAZOS[prioridad]
    ciclo.limite_atencion = utc(ciclo.inicio) + timedelta(minutes=atencion)
    ciclo.limite_resolucion = utc(ciclo.inicio) + timedelta(minutes=resolucion)


def ejecutar(db, ctx, ruta, datos, operar):
    """La restricción única serializa reenvíos incluso desde procesos distintos."""
    contenido = datos.model_dump(mode="json")
    # Los reintentos anteriores a SS-2 no incluían el campo opcional de fotos.
    if not contenido.get("fotos"):
        contenido.pop("fotos", None)
    if contenido.get("precision_m") is None:
        contenido.pop("precision_m", None)
    for campo in ("version_id", "adicionales"):
        if not contenido.get(campo):
            contenido.pop(campo, None)
    cuerpo = json.dumps([ruta, contenido], sort_keys=True)
    huella = hashlib.sha256(cuerpo.encode()).hexdigest()
    clave = dict(sala_id=ctx.sala, actor_id=ctx.usuario.id, clave=datos.clave)
    try:
        solicitud = Solicitud(**clave, huella=huella, resultado={})
        db.add(solicitud)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            previa = db.scalar(select(Solicitud).filter_by(**clave))
            if not previa or previa.huella != huella:
                raise HTTPException(409, "Clave de envío ya utilizada con otros datos") from exc
            resultado = previa.resultado
            if resultado["territorio_id"] not in {str(z) for z in ctx.zonas}:
                raise HTTPException(404, "Registro inexistente") from exc
            return resultado
        resultado = jsonable_encoder(operar())
        solicitud.resultado = resultado
        db.commit()
        return resultado
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Conflicto al aplicar la operación") from exc
    except Exception:
        db.rollback()
        raise


def buscar(db, ctx, modelo, identificador, bloquear=False):
    consulta = select(modelo).where(
        modelo.sala_id == ctx.sala, modelo.territorio_id.in_(ctx.zonas), modelo.id == identificador
    )
    if ctx.usuario.rol == CAMPO:
        if modelo is not Hallazgo:
            raise HTTPException(403, "Un reportante solo consulta sus hallazgos")
        consulta = consulta.where(Hallazgo.autor_id == ctx.usuario.id)
    if bloquear:
        consulta = consulta.with_for_update().execution_options(populate_existing=True)
    fila = db.scalar(consulta)
    if not fila:
        raise HTTPException(404, "Registro inexistente")
    return fila


def registrar(db, ctx, accion, *, h=None, caso=None, ciclo=None, motivo=None, **cambio):
    t = ahora()
    tid = caso.territorio_id if caso else h.territorio_id
    evento = auditar(db, ctx.usuario, "SS_" + accion.upper(), [ctx.sala], "Gestión de Sala Situacional")
    db.flush()
    historia = Historial(
        sala_id=ctx.sala,
        evento_id=evento.id,
        actor_id=ctx.usuario.id,
        instante=t,
        hallazgo_id=h.id if h else None,
        caso_id=caso.id if caso else None,
        ciclo_id=ciclo.id if ciclo else None,
        accion=accion,
        motivo=motivo,
        cambio=jsonable_encoder(cambio),
    )
    db.add(historia)
    db.flush()
    # Solo avisos internos. Nunca se guardan fotos ni coordenadas en la notificación.
    destinos = (
        select(Acceso.usuario_id)
        .join(Usuario, Usuario.id == Acceso.usuario_id)
        .where(
            Acceso.sala_id == ctx.sala,
            Acceso.territorio_id == tid,
            *vigentes(t),
            destinatario_habilitado(),
        )
        .execution_options(identificar_usuario=True)
    )
    destinatarios = set(db.scalars(destinos))
    if accion == "asignar":
        destinatarios.add(cambio["responsable_id"])
    for uid in destinatarios - {ctx.usuario.id}:
        db.add(Aviso(sala_id=ctx.sala, historial_id=historia.id, destinatario_id=uid))
    fila = caso or h
    return dict(
        id=fila.id,
        territorio_id=tid,
        estado=fila.estado,
        **({"codigo": caso.codigo, "revision": caso.revision} if caso else {}),
    )


def reportar(db, ctx, datos):
    ctx.territorio(datos.territorio_id)
    if not db.scalar(select(Tipo.id).where(Tipo.sala_id == ctx.sala, Tipo.id == datos.tipo_id, Tipo.activo.is_(True))):
        raise HTTPException(404, "Tipo inexistente")
    t = ahora()
    observado = utc(datos.observado) if datos.observado else t
    if observado > t:
        raise HTTPException(422, "La hora observada debe ser anterior a la recepción")
    h = Hallazgo(
        sala_id=ctx.sala,
        autor_id=ctx.usuario.id,
        recibido=t,
        observado=observado,
        **datos.model_dump(exclude={"clave", "observado", "fotos"}),
    )
    db.add(h)
    fotos.guardar(db, ctx, datos.fotos, hallazgo=h)
    return registrar(db, ctx, "reportar", h=h, prioridad=h.prioridad, fotos=len(datos.fotos))


def pendiente(db, ctx, hid):
    h = buscar(db, ctx, Hallazgo, hid, True)
    if h.estado != "pendiente":
        raise HTTPException(409, "El hallazgo ya fue clasificado")
    return h


def descartar(db, ctx, hid, datos):
    ctx.exigir(SUPERVISOR)
    h = pendiente(db, ctx, hid)
    h.estado = "descartado"
    return registrar(db, ctx, "descartar", h=h, motivo=datos.motivo)


def nuevo_ciclo(db, caso, numero, inicio):
    ciclo = Ciclo(sala_id=caso.sala_id, caso_id=caso.id, numero=numero, inicio=inicio)
    calcular(ciclo, caso.prioridad)
    db.add(ciclo)
    db.flush()
    return ciclo


def abrir(db, ctx, datos):
    ctx.exigir(OPERADOR, SUPERVISOR)
    h = pendiente(db, ctx, datos.hallazgo_id)
    caso = Caso(
        sala_id=ctx.sala,
        territorio_id=h.territorio_id,
        tipo_id=h.tipo_id,
        titulo=datos.titulo,
        prioridad=h.prioridad,
        estado="reportado",
        codigo="SS-" + uuid4().hex[:12].upper(),
        creado=ahora(),
    )
    db.add(caso)
    db.flush()
    h.caso_id = caso.id
    h.estado = "vinculado"
    ciclo = nuevo_ciclo(db, caso, 1, h.recibido)
    return registrar(db, ctx, "abrir", h=h, caso=caso, ciclo=ciclo, estado=caso.estado, revision=1)


def vigente(db, caso):
    return db.scalar(select(Ciclo).where(Ciclo.caso_id == caso.id).order_by(Ciclo.numero.desc()).limit(1))


def asociar(db, ctx, caso, ciclo, datos):
    if datos.accion == "vincular":
        h = pendiente(db, ctx, datos.hallazgo_id)
        if h.territorio_id != caso.territorio_id:
            raise HTTPException(409, "Territorios distintos")
        h.caso_id = caso.id
        h.estado = "vinculado"
    else:
        ctx.exigir(SUPERVISOR)
        h = buscar(db, ctx, Hallazgo, datos.hallazgo_id, True)
        if h.caso_id != caso.id:
            raise HTTPException(409, "El reporte no pertenece al caso")
        h.caso_id = None
        h.estado = "pendiente"
    # SessionLocal desactiva autoflush. Contar después de aplicar el cambio en la transacción.
    db.flush()
    primero = db.scalar(select(func.min(Hallazgo.recibido)).where(Hallazgo.caso_id == caso.id))
    if primero is None:
        raise HTTPException(409, "El caso debe conservar al menos un hallazgo")
    if ciclo.numero == 1:
        ciclo.inicio = primero
        calcular(ciclo, caso.prioridad)
    return h


def operadores(sid, territorio_id, t):
    return select(Usuario.id, Usuario.nombre_completo).where(
        Usuario.rol == OPERADOR,
        Usuario.estatus == "ACTIVO",
        Usuario.departamento_id == sid,
        Usuario.temporal_hasta.is_(None),
        Usuario.id.in_(
            select(Acceso.usuario_id).where(
                Acceso.territorio_id == territorio_id, Acceso.capacidad == "gestion", *vigentes(t)
            )
        ),
    )


def asignar(db, ctx, caso, ciclo, anterior, datos, t):
    ctx.exigir(SUPERVISOR)
    responsable = db.scalar(
        operadores(ctx.sala, caso.territorio_id, t).where(Usuario.id == datos.responsable_id).with_for_update(read=True)
    )
    if not responsable:
        raise HTTPException(409, "El responsable no está habilitado en este territorio")
    if anterior:
        anterior.fin = t
        db.flush()
    db.add(
        Asignacion(
            sala_id=ctx.sala, ciclo_id=ciclo.id, responsable_id=responsable, asignador_id=ctx.usuario.id, asignada=t
        )
    )
    caso.estado = "en_verificacion"
    caso.prioridad = datos.prioridad
    calcular(ciclo, datos.prioridad)


def resolver(db, ctx, caso, ciclo, datos, t):
    version = formatos.actual(db, ctx.sala, caso.territorio_id, caso.tipo_id, bloquear=True)
    contenido = formatos.validar_respuesta(version, datos)
    respuesta = Respuesta(
        sala_id=ctx.sala,
        ciclo_id=ciclo.id,
        autor_id=ctx.usuario.id,
        version_id=version.id,
        contenido=contenido,
        fecha=t,
    )
    db.add(respuesta)
    fotos.guardar(db, ctx, datos.fotos, respuesta=respuesta)
    ciclo.resolucion = t
    caso.estado = "resuelto"


PERMITIDAS = {
    "reportado": {"verificar", "vincular", "desvincular"},
    "en_verificacion": {"asignar", "aceptar", "vincular", "desvincular"},
    "en_atencion": {"asignar", "resolver", "vincular", "desvincular"},
    "resuelto": {"devolver", "cerrar"},
    "cerrado": {"reabrir"},
}


def cambiar(db, ctx, cid, datos):
    ctx.exigir(OPERADOR, SUPERVISOR)
    caso = buscar(db, ctx, Caso, cid, True)
    accion = datos.accion
    if caso.revision != datos.revision or accion not in PERMITIDAS[caso.estado]:
        raise HTTPException(409, "Estado o revisión incompatible. Actualice el expediente")
    ciclo = vigente(db, caso)
    asignacion = db.scalar(select(Asignacion).where(Asignacion.ciclo_id == ciclo.id, Asignacion.fin.is_(None)))
    t = ahora()
    antes = caso.estado
    h = None
    cambios = {}
    if accion == "verificar":
        caso.estado = "en_verificacion"
    elif accion in ("vincular", "desvincular"):
        h = asociar(db, ctx, caso, ciclo, datos)
        cambios["inicio"] = ciclo.inicio
    elif accion == "asignar":
        asignar(db, ctx, caso, ciclo, asignacion, datos, t)
        cambios.update(responsable_id=datos.responsable_id, prioridad=datos.prioridad)
    elif accion in ("aceptar", "resolver"):
        ctx.exigir(OPERADOR)
        if not asignacion or asignacion.responsable_id != ctx.usuario.id:
            raise HTTPException(403, "Solo el operador asignado puede atender el caso")
        permiso_original = db.scalar(
            select(Acceso.id).where(
                Acceso.territorio_id == caso.territorio_id,
                Acceso.usuario_id == ctx.usuario.id,
                Acceso.capacidad == "gestion",
                Acceso.desde <= asignacion.asignada,
                *vigentes(t),
            )
        )
        if not permiso_original:
            raise HTTPException(409, "La asignación necesita renovarse")
        if accion == "aceptar":
            asignacion.aceptada = t
            ciclo.primera_atencion = ciclo.primera_atencion or t
            caso.estado = "en_atencion"
        else:
            resolver(db, ctx, caso, ciclo, datos, t)
            cambios["fotos"] = len(datos.fotos)
    else:
        ctx.exigir(SUPERVISOR)
        if accion == "cerrar":
            ciclo.cierre = t
            asignacion.fin = t
            caso.estado = "cerrado"
        elif accion == "devolver":
            ciclo.resolucion = None
            caso.estado = "en_atencion"
        elif accion == "reabrir":
            ciclo = nuevo_ciclo(db, caso, ciclo.numero + 1, t)
            caso.estado = "en_verificacion"
    caso.revision += 1
    return registrar(
        db,
        ctx,
        accion,
        h=h,
        caso=caso,
        ciclo=ciclo,
        motivo=getattr(datos, "motivo", None),
        anterior=antes,
        estado=caso.estado,
        revision=caso.revision,
        **cambios,
    )


def escalar(db, ctx, cid, datos):
    caso = buscar(db, ctx, Caso, cid, True)
    if caso.territorio_id not in ctx.escalar:
        raise HTTPException(403, "Falta permiso para escalar")
    if caso.estado == "cerrado":
        raise HTTPException(409, "Caso cerrado")
    ciclo = vigente(db, caso)
    caso.revision += 1
    return registrar(db, ctx, "escalar", caso=caso, ciclo=ciclo, motivo=datos.motivo, revision=caso.revision)
