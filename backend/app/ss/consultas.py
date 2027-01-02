"""Proyecciones filtradas en origen para Sala y Central."""

import json
from datetime import timedelta

from fastapi.encoders import jsonable_encoder
from sqlalchemy import String, and_, cast, func, or_, select

from app.core.security import GESTOR, autenticar, habilitar_central
from app.crud.auditoria import auditar
from app.db.session import SessionLocal
from app.models.models import Usuario
from app.models.ss import Acceso, Asignacion, Caso, Ciclo, Hallazgo, Historial, Respuesta, Version
from app.ss import formatos, fotos, monitoreo, plazo_guardia
from app.ss.operacion import PLAZOS, buscar
from app.ss.permisos import CAMPO, ahora, resolver, utc, vigentes


def lectura(db, ctx, accion, datos):
    auditar(db, ctx.usuario, "SS_" + accion, [ctx.sala], "Consulta de Sala", lectura=True)
    db.commit()
    return datos


def ficha(h, ctx, detalle=False):
    datos = dict(
        id=h.id,
        territorio_id=h.territorio_id,
        estado=h.estado,
        tipo_id=h.tipo_id,
        recibido=utc(h.recibido),
        prioridad=h.prioridad,
    )
    if detalle:
        datos.update(relato=h.relato, ubicacion=h.ubicacion, observado=utc(h.observado), autor_id=h.autor_id)
        if h.territorio_id in ctx.gps or (ctx.usuario.rol == CAMPO and ctx.usuario.id == h.autor_id):
            datos.update(latitud=h.latitud, longitud=h.longitud, precision_m=h.precision_m)
    if ctx.usuario.rol != CAMPO:
        datos["caso_id"] = h.caso_id
    if h.estado == "pendiente":
        datos["limite_atencion"] = utc(h.recibido) + timedelta(minutes=PLAZOS[h.prioridad][0])
    return datos


def tiempos(c):
    return {
        nombre: utc(valor) if (valor := getattr(c, nombre)) else None
        for nombre in ("inicio", "primera_atencion", "resolucion", "cierre", "limite_atencion", "limite_resolucion")
    }


def resumen(c):
    return dict(
        id=c.id,
        codigo=c.codigo,
        titulo=c.titulo,
        territorio_id=c.territorio_id,
        tipo_id=c.tipo_id,
        prioridad=c.prioridad,
        estado=c.estado,
        revision=c.revision,
    )


def nombres(db, ids):
    # Solo actores ya referenciados por un expediente o lista autorizada.
    return dict(
        db.execute(
            select(Usuario.id, Usuario.nombre_completo)
            .where(Usuario.id.in_(ids))
            .execution_options(identificar_usuario=True)
        ).all()
    )


def historia(db, **filtro):
    return [
        dict(
            accion=x.accion,
            actor_id=x.actor_id,
            cambio=x.cambio,
            motivo=x.motivo,
            instante=utc(x.instante),
            hallazgo_id=x.hallazgo_id,
            ciclo_id=x.ciclo_id,
        )
        for x in db.scalars(select(Historial).filter_by(**filtro).order_by(Historial.evento_id))
    ]


def detalle_hallazgo(db, ctx, hid):
    h = buscar(db, ctx, Hallazgo, hid)
    datos = ficha(h, ctx, True)
    fotos.adjuntar(db, ctx, h.territorio_id, [datos], [])
    if ctx.usuario.rol != CAMPO:
        datos["historial"] = historia(db, sala_id=ctx.sala, hallazgo_id=hid)
        if ctx.usuario.rol == GESTOR:
            datos["nombres"] = nombres(db, {h.autor_id, *(x["actor_id"] for x in datos["historial"])})
    return lectura(db, ctx, "VER_HALLAZGO", datos)


def expediente(db, ctx, cid):
    caso = buscar(db, ctx, Caso, cid)
    datos = resumen(caso)
    if ctx.usuario.rol != GESTOR:
        datos["formato"] = formatos.ficha(formatos.actual(db, ctx.sala, caso.territorio_id, caso.tipo_id))
    datos["hallazgos"] = [
        ficha(h, ctx, True)
        for h in db.scalars(select(Hallazgo).filter_by(caso_id=cid, sala_id=ctx.sala).order_by(Hallazgo.recibido))
    ]
    datos["historial"] = historia(db, sala_id=ctx.sala, caso_id=cid)
    datos["ciclos"] = [
        dict(id=x.id, numero=x.numero, **tiempos(x))
        for x in db.scalars(select(Ciclo).filter_by(caso_id=cid).order_by(Ciclo.numero))
    ]
    ids = [x["id"] for x in datos["ciclos"]]
    datos["asignaciones"] = [
        dict(
            ciclo_id=a.ciclo_id,
            responsable_id=a.responsable_id,
            asignador_id=a.asignador_id,
            asignada=utc(a.asignada),
            aceptada=utc(a.aceptada) if a.aceptada else None,
            fin=utc(a.fin) if a.fin else None,
        )
        for a in db.scalars(select(Asignacion).where(Asignacion.ciclo_id.in_(ids)).order_by(Asignacion.asignada))
    ]
    datos["respuestas"] = [
        dict(
            id=r.id,
            ciclo_id=r.ciclo_id,
            version_id=r.version_id,
            version=numero,
            campos=esquema.get("campos", []),
            autor_id=r.autor_id,
            contenido=r.contenido,
            fecha=utc(r.fecha),
        )
        for r, numero, esquema in db.execute(
            select(Respuesta, Version.numero, Version.esquema)
            .join(Version, Version.id == Respuesta.version_id)
            .where(Respuesta.ciclo_id.in_(ids))
            .order_by(Respuesta.fecha)
        )
    ]
    fotos.adjuntar(db, ctx, caso.territorio_id, datos["hallazgos"], datos["respuestas"])
    ids_usuarios = {x["actor_id"] for x in datos["historial"]}
    ids_usuarios.update(x["responsable_id"] for x in datos["asignaciones"])
    ids_usuarios.update(x["autor_id"] for x in datos["hallazgos"])
    datos["nombres"] = nombres(db, ids_usuarios)
    return lectura(db, ctx, "VER_CASO", datos)


def panel(
    db,
    ctx,
    territorio_id=None,
    prioridad=None,
    limite=50,
    offset=0,
    tipo_id=None,
    estado=None,
    buscar=None,
    asignados=False,
    responsable_id=None,
    horas=None,
    grupo=None,
):
    if territorio_id:
        ctx.territorio(territorio_id)
    zonas = [territorio_id] if territorio_id else ctx.zonas
    t = ahora()

    def condiciones(modelo):
        filtros = [modelo.sala_id == ctx.sala, modelo.territorio_id.in_(zonas)]
        if prioridad:
            filtros.append(modelo.prioridad == prioridad)
        if tipo_id:
            filtros.append(modelo.tipo_id == tipo_id)
        if estado and not (estado == "abiertos" and modelo is Caso):
            filtros.append(modelo.estado == estado)
        if estado == "abiertos" and modelo is Caso:
            filtros.append(Caso.estado != "cerrado")
        if horas:
            fecha = Hallazgo.recibido if modelo is Hallazgo else Caso.creado
            filtros.append(fecha <= t - timedelta(hours=horas))
        if asignados or responsable_id:
            filtros.append(
                False
                if modelo is Hallazgo
                else Caso.id.in_(
                    select(Ciclo.caso_id)
                    .join(Asignacion, Asignacion.ciclo_id == Ciclo.id)
                    .where(Asignacion.fin.is_(None), Asignacion.responsable_id == (responsable_id or ctx.usuario.id))
                )
            )
        if buscar:
            columnas = (Hallazgo.relato, Hallazgo.ubicacion) if modelo is Hallazgo else (Caso.titulo, Caso.codigo)
            coincidencias = [c.icontains(buscar, autoescape=True) for c in columnas]
            if modelo is Hallazgo and buscar.upper().startswith("H-") and len(buscar) > 2:
                coincidencias.append(cast(Hallazgo.id, String).startswith(buscar[2:].lower(), autoescape=True))
            filtros.append(or_(*coincidencias))
        return filtros

    hs = condiciones(Hallazgo)
    if ctx.usuario.rol == CAMPO:
        hs.append(Hallazgo.autor_id == ctx.usuario.id)
    else:
        hs.append(Hallazgo.estado == "pendiente")
    vencidos = or_(
        *(and_(Hallazgo.prioridad == p, Hallazgo.recibido < t - timedelta(minutes=m)) for p, (m, _) in PLAZOS.items())
    )
    central = ctx.usuario.rol == GESTOR
    visibles = list(hs)
    if grupo:
        if grupo in ("criticos", "criticos_vencidos"):
            visibles.append(Hallazgo.prioridad == "critica")
        if grupo in ("vencidos", "criticos_vencidos"):
            visibles.append(vencidos)
        if grupo not in ("criticos", "vencidos", "criticos_vencidos", "pendientes"):
            visibles.append(False)
    orden_h = (Hallazgo.recibido.desc(), Hallazgo.id)
    if central:
        orden_h = (vencidos.desc(), (Hallazgo.prioridad == "critica").desc(), *orden_h)
    filas = db.scalars(select(Hallazgo).where(*visibles).order_by(*orden_h).limit(limite + 1).offset(offset))
    hallazgos = list(filas)
    datos = {
        "hallazgos": [
            (ficha(h, ctx) if ctx.usuario.rol == GESTOR else dict(ficha(h, ctx), resumen=h.relato[:140]))
            for h in hallazgos[:limite]
        ],
        "hay_mas": len(hallazgos) > limite,
    }
    if ctx.usuario.rol == CAMPO:
        return lectura(db, ctx, "MIS_HALLAZGOS", datos)
    n, criticos, fuera, urgentes = db.execute(
        select(
            func.count(),
            func.count().filter(Hallazgo.prioridad == "critica"),
            func.count().filter(vencidos),
            func.count().filter(vencidos, Hallazgo.prioridad == "critica"),
        ).where(*hs)
    ).one()
    # El cambio más reciente puede pertenecer a una página distinta de la visible.
    cambios = (
        select(Historial, Caso.codigo)
        .outerjoin(Caso, Caso.id == Historial.caso_id)
        .outerjoin(Hallazgo, Hallazgo.id == Historial.hallazgo_id)
        .where(
            Historial.sala_id == ctx.sala,
            or_(and_(*condiciones(Caso)), and_(Historial.caso_id.is_(None), *condiciones(Hallazgo))),
        )
        .order_by(Historial.evento_id.desc())
        .limit(20)
    )
    datos["ultimos_cambios"] = [
        dict(
            accion=x.accion,
            evento_id=x.evento_id,
            instante=utc(x.instante),
            hallazgo_id=x.hallazgo_id,
            caso_id=x.caso_id,
            **({"codigo": codigo} if central and codigo else {}),
        )
        for x, codigo in db.execute(cambios)
    ]
    recientes = select(Ciclo.caso_id, func.max(Ciclo.numero).label("numero")).group_by(Ciclo.caso_id).subquery()

    def casos(*columnas):
        return (
            select(*columnas)
            .select_from(Caso)
            .join(recientes, recientes.c.caso_id == Caso.id)
            .join(Ciclo, and_(Ciclo.caso_id == Caso.id, Ciclo.numero == recientes.c.numero))
            .outerjoin(Asignacion, and_(Asignacion.ciclo_id == Ciclo.id, Asignacion.fin.is_(None)))
            .where(*condiciones(Caso))
        )

    habilitado = (
        select(Acceso.id)
        .where(
            Acceso.sala_id == ctx.sala,
            Acceso.capacidad == "gestion",
            Acceso.territorio_id == Caso.territorio_id,
            Acceso.usuario_id == Asignacion.responsable_id,
            Acceso.desde <= Asignacion.asignada,
            *vigentes(t),
        )
        .exists()
    )
    abiertos = Caso.estado != "cerrado"
    vence = and_(
        Ciclo.resolucion.is_(None),
        or_(and_(Ciclo.primera_atencion.is_(None), Ciclo.limite_atencion < t), Ciclo.limite_resolucion < t),
    )
    totales = (
        db.execute(
            casos(
                func.count().filter(abiertos).label("abiertos"),
                func.count().filter(~abiertos).label("cerrados"),
                func.count().filter(abiertos, Caso.prioridad == "critica").label("criticos"),
                func.count().filter(abiertos, ~habilitado).label("sin_asignar"),
                func.count().filter(Caso.estado == "resuelto").label("por_validar"),
                func.count().filter(abiertos, vence).label("vencidos"),
                func.count().filter(abiertos, vence, Caso.prioridad == "critica").label("criticos_vencidos"),
            )
        )
        .mappings()
        .one()
    )
    datos["totales"] = dict(
        totales, pendientes=n, criticos=criticos + totales["criticos"], vencidos=fuera + totales["vencidos"]
    )
    criticos_vencidos = datos["totales"].pop("criticos_vencidos")
    listado = casos(Caso, Ciclo, Asignacion.responsable_id, habilitado)
    if central:
        datos["totales"]["criticos_vencidos"] = urgentes + criticos_vencidos
        datos["alcance"] = monitoreo.alcance(db, ctx)
        datos.update(plazo_guardia.resumen(db, ctx))
        datos["rendimiento"] = monitoreo.rendimiento(db, condiciones(Caso))
        if grupo:
            filtros_grupo = {
                "pendientes": False,
                "abiertos": abiertos,
                "criticos": and_(abiertos, Caso.prioridad == "critica"),
                "vencidos": and_(abiertos, vence),
                "criticos_vencidos": and_(abiertos, vence, Caso.prioridad == "critica"),
                "sin_asignar": and_(abiertos, ~habilitado),
                "por_validar": Caso.estado == "resuelto",
                "cerrados": ~abiertos,
            }
            listado = listado.where(filtros_grupo.get(grupo, Caso.estado == grupo))
        listado = listado.order_by(abiertos.desc(), vence.desc(), (Caso.prioridad == "critica").desc())
    filas_caso = db.execute(
        listado.order_by(abiertos.desc(), Caso.creado.desc(), Caso.id).limit(limite + 1).offset(offset)
    ).all()
    datos["hay_mas"] = datos["hay_mas"] or len(filas_caso) > limite
    datos["casos"] = [
        dict(**resumen(c), **tiempos(ciclo), ciclo=ciclo.numero, responsable_id=uid if activo else None)
        for c, ciclo, uid, activo in filas_caso[:limite]
    ]
    datos["nombres"] = nombres(db, {x["responsable_id"] for x in datos["casos"] if x["responsable_id"]})
    return lectura(db, ctx, "PANEL", datos)


def instantanea(engine, token, parametros):
    with SessionLocal(bind=engine) as db:
        if engine.dialect.name == "postgresql":
            # Mantener totales y filas en la misma instantánea durante escrituras concurrentes.
            db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        usuario = habilitar_central(db, autenticar(token, db))
        ctx = resolver(db, usuario, True)
        return json.dumps(jsonable_encoder(panel(db, ctx, **parametros)), ensure_ascii=False)
