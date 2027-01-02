"""Captura diferida, coincidencias orientativas y proyección gerencial de Sala."""

import base64
import hmac
import re
import unicodedata
from datetime import timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.models.ss import Caso, Hallazgo
from app.ss import analisis, consultas, operacion, seguimiento
from app.ss.permisos import CAMPO, GESTOR, OPERADOR, SUPERVISOR, ahora, utc


def material(ctx):
    ctx.exigir(CAMPO)
    # Separar cuentas, instalaciones y finalidad. La clave de firma nunca sale del servidor.
    identidad = f"siscap/ss7/campo/v1/{ctx.sala}/{ctx.usuario.id}/{ctx.usuario.usuario}"
    clave = hmac.digest(get_settings().SECRET_KEY.encode(), identidad.encode(), "sha256")
    return dict(uid=ctx.usuario.id, material=base64.b64encode(clave).decode())


def terminos(valor):
    normal = unicodedata.normalize("NFKD", valor.casefold())
    letras = "".join(c for c in normal if not unicodedata.combining(c))
    return set(re.findall(r"[a-z0-9]+", letras)) - {
        "a",
        "al",
        "de",
        "del",
        "un",
        "una",
        "el",
        "la",
        "en",
        "los",
        "las",
        "con",
        "se",
        "y",
        "por",
    }


def similitud(a, b):
    return len(a & b) / len(a | b) if a and b else 0


def coincidencias(db, ctx, hid):
    ctx.exigir(GESTOR, SUPERVISOR, OPERADOR)
    h = operacion.buscar(db, ctx, Hallazgo, hid)
    inicio = utc(h.observado)
    margen = timedelta(hours=48)
    consulta = (
        select(Hallazgo, Caso.codigo, Caso.estado)
        .outerjoin(Caso, Caso.id == Hallazgo.caso_id)
        .where(
            Hallazgo.sala_id == ctx.sala,
            Hallazgo.territorio_id == h.territorio_id,
            Hallazgo.tipo_id == h.tipo_id,
            Hallazgo.id != hid,
            Hallazgo.estado != "descartado",
            Hallazgo.observado.between(inicio - margen, inicio + margen),
        )
        .order_by(Hallazgo.observado.desc(), Hallazgo.id)
    )
    lugar = terminos(h.ubicacion)
    descripcion = terminos(h.relato)
    lista = []
    for otro, codigo, estado in db.execute(consulta.execution_options(yield_per=200)):
        if h.caso_id and h.caso_id == otro.caso_id:
            continue
        palabras = terminos(otro.relato)
        referencia = terminos(otro.ubicacion)
        texto = similitud(descripcion, palabras)
        sitio = similitud(lugar, referencia)
        # No sugerir lugares numerados diferentes solo porque el resto de palabras coincide.
        if {x for x in lugar if x.isdigit()} != {x for x in referencia if x.isdigit()}:
            continue
        if sitio < 0.5 or texto < 0.4 or (sitio + texto) / 2 < 0.7:
            continue
        lista.append(
            dict(
                id=otro.id,
                caso_id=otro.caso_id,
                codigo=codigo,
                estado=estado or otro.estado,
                observado=utc(otro.observado),
                lugar=round(sitio * 100),
                relato=round(texto * 100),
                diferencia_min=round(abs((utc(otro.observado) - inicio).total_seconds()) / 60),
            )
        )
    lista.sort(key=lambda x: (-x["lugar"] - x["relato"], x["diferencia_min"]))
    return consultas.lectura(db, ctx, "COINCIDENCIAS", dict(total=len(lista), items=lista[:10]))


def direccion(db, ctx, dias, tid):
    ctx.exigir(GESTOR)
    if tid:
        ctx.territorio(tid)
    t = ahora()
    hoy = analisis.dia(t)

    def periodo(fin):
        desde = fin - timedelta(days=dias - 1)
        datos = analisis.generar(db, ctx, analisis.filtros(desde, fin, tid, responsable_id=None))
        return dict(desde=desde, hasta=fin, **{k: datos[k] for k in ("total", "territorios", "tendencia", "estados")})

    actual = periodo(hoy)
    anterior = periodo(hoy - timedelta(days=dias))
    pendientes = seguimiento.bandeja(db, ctx, (tid, None, None, "activas", 15, 0), resumen=True)
    return consultas.lectura(
        db,
        ctx,
        "GERENCIA",
        dict(
            fecha=t,
            actual=actual,
            anterior=dict(desde=anterior["desde"], hasta=anterior["hasta"], total=anterior["total"]),
            seguimiento=pendientes,
        ),
    )
