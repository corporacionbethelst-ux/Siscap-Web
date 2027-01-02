"""Datos de supervisión calculados sobre la selección completa, antes de paginar."""

from sqlalchemy import extract, func, select

from app.models.ss import Caso, Ciclo, Territorio, Tipo
from app.ss.permisos import utc


def alcance(db, ctx):
    territorios = db.scalars(
        select(Territorio)
        .where(Territorio.sala_id == ctx.sala, Territorio.id.in_(ctx.zonas))
        .order_by(Territorio.nombre, Territorio.id)
    )
    tipos = db.scalars(select(Tipo).where(Tipo.sala_id == ctx.sala).order_by(Tipo.nombre, Tipo.id))
    return dict(
        territorios=[
            dict(
                id=x.id,
                nombre=x.nombre,
                codigo=x.codigo,
                escalar=x.id in ctx.escalar,
                gps=x.id in ctx.gps,
                evidencias=x.id in ctx.evidencias,
            )
            for x in territorios
        ],
        tipos=[dict(id=x.id, nombre=x.nombre, codigo=x.codigo) for x in tipos],
    )


def rendimiento(db, condiciones):
    # Cada reapertura inicia una nueva medición. Las atenciones pendientes no son ceros.
    def ciclos(*columnas):
        return select(*columnas).select_from(Ciclo).join(Caso, Caso.id == Ciclo.caso_id).where(*condiciones)

    if db.get_bind().dialect.name == "postgresql":
        segundos = extract("epoch", Ciclo.primera_atencion - Ciclo.inicio)
        n, reaperturas, mediana, p90 = db.execute(
            ciclos(
                func.count(Ciclo.primera_atencion),
                func.count().filter(Ciclo.numero > 1),
                func.percentile_cont(0.5).within_group(segundos),
                func.percentile_cont(0.9).within_group(segundos),
            )
        ).one()
    else:
        # SQLite de pruebas no dispone de percentile_cont.
        filas = db.execute(ciclos(Ciclo.inicio, Ciclo.primera_atencion, Ciclo.numero)).all()
        tiempos = sorted((utc(fin) - utc(inicio)).total_seconds() for inicio, fin, _ in filas if fin)
        n = len(tiempos)
        reaperturas = sum(numero > 1 for _, _, numero in filas)

        def percentil(p):
            if not n:
                return None
            indice = (n - 1) * p
            i = int(indice)
            return tiempos[i] + (tiempos[min(i + 1, n - 1)] - tiempos[i]) * (indice - i)

        mediana, p90 = percentil(0.5), percentil(0.9)
    return dict(atenciones=n, reaperturas=reaperturas, mediana_s=mediana, p90_s=p90)
