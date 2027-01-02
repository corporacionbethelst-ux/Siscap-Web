import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import (
    admin,
    auth,
    consolidacion,
    consulta,
    cuentas,
    dashboard,
    departamentos,
    historial,
    importacion,
    movimiento,
    personal,
    sala_situacional,
    sesion,
    visitante,
    zona,
)
from app.core.config import get_settings
from app.db.init_db import init_db
from app.db.session import get_db
from app.ss import canales, envios
from app.ss.api import router as ss_router
from app.ss.avisos import vigilar
from app.ss.privacidad import PrivacidadSala

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Inicializar BD y datos por defecto
    init_db()
    activo = settings.SS_VIGILAR_PLAZOS and settings.DATABASE_URL.startswith("postgresql")
    monitor = asyncio.create_task(vigilar()) if activo else None
    comunicar = canales.modo() != "apagado" and settings.DATABASE_URL.startswith("postgresql")
    envios_ss = asyncio.create_task(envios.vigilar()) if comunicar else None
    try:
        yield
    finally:
        for tarea in (monitor, envios_ss):
            if tarea:
                tarea.cancel()
                with suppress(asyncio.CancelledError):
                    await tarea
    # Shutdown
    print("🛑 Apagando aplicación SISCAP...")

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Sistema de Control de Pases y Materiales - API Web",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

app.add_middleware(PrivacidadSala)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def errores_de_formulario(request, exc):
    # El error estándar de Pydantic puede repetir el cuerpo completo, incluso las claves.
    if request.url.path.startswith(("/api/cuentas", "/api/admin/usuarios", "/api/auth/login")):
        return JSONResponse(status_code=422, content={"detail": "Revise los campos obligatorios de la cuenta."})
    if request.url.path.startswith(("/api/ss/", "/api/central/ss/")):
        return JSONResponse(status_code=422, content={"detail": "Revise los datos de Sala y los archivos adjuntos."})
    return await request_validation_exception_handler(request, exc)


# Registrar los routers de la API
app.include_router(auth.router)
app.include_router(cuentas.router)
app.include_router(departamentos.router)
app.include_router(consolidacion.router)
app.include_router(personal.router)
app.include_router(sesion.router)
app.include_router(movimiento.router)
app.include_router(visitante.router)
app.include_router(dashboard.router)
app.include_router(historial.router)
app.include_router(admin.router)
app.include_router(importacion.router)
app.include_router(zona.router)
app.include_router(consulta.router)
app.include_router(sala_situacional.router)
app.include_router(ss_router)

@app.get("/")
def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "online",
        "docs": "/docs"
    }

@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "healthy"}
