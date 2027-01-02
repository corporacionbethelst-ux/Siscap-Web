"""SSE con una escucha PostgreSQL por suscripción, independiente del pool de consultas."""

import asyncio
import json
import time

import psycopg2
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from starlette.concurrency import run_in_threadpool

from app.core.security import autenticar, habilitar_central
from app.crud import consolidacion as crud
from app.db.session import SessionLocal


def _escuchar(engine, sala=False):
    args, kwargs = engine.dialect.create_connect_args(engine.url)
    conn = psycopg2.connect(*args, **kwargs)
    try:
        conn.autocommit = True
        with conn.cursor() as cursor:
            cursor.execute("LISTEN siscap_ss" if sala else "LISTEN siscap_central")
        return conn
    except Exception:
        conn.close()
        raise


def _instantanea(engine, token, parametros):
    # Comprobar revocaciones y vigencia en cada emisión, sin retener una transacción entre eventos.
    with SessionLocal(bind=engine) as db:
        actor = habilitar_central(db, autenticar(token, db))
        f = crud.filtrar(db, **parametros)
        datos = crud.resumen(db, f)
        datos["ultimos_movimientos"] = crud.movimientos(db, f, 20)
        datos["eventos_criticos"] = crud.eventos(db, f, 10, 0, False)
        crud.registrar_consulta(db, actor, f, "EMITIR_PANEL", "Supervisión en tiempo real")
        return json.dumps(jsonable_encoder(datos), ensure_ascii=False)


async def transmitir(engine, token, parametros, *, instantanea=_instantanea, sala=False):
    conn = None
    try:
        if engine.dialect.name == "postgresql":
            conn = await run_in_threadpool(_escuchar, engine, sala)
        anterior = None
        proxima = 0.0
        while True:
            ahora = time.monotonic()
            if conn:
                conn.poll()
            if ahora >= proxima or (conn and conn.notifies):
                if conn:
                    conn.notifies.clear()
                actual = await run_in_threadpool(instantanea, engine, token, parametros)
                if actual != anterior:
                    yield f"event: panel\ndata: {actual}\n\n"
                    anterior = actual
                else:
                    yield ": conectado\n\n"
                # Resincronizar aun sin notificaciones (cambio de día o permisos).
                proxima = ahora + (15 if conn else 1)
            await asyncio.sleep(0.25)
    except HTTPException as exc:
        yield f'event: fin\ndata: {{"estado":{exc.status_code}}}\n\n'
    finally:
        if conn:
            conn.close()
