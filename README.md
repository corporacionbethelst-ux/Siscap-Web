# 🛡️ SISCAP Web — Sistema de Control de Acceso y Personal

**Versión:** 6.0 · **Unidad:** Seguridad Integral · **Módulos** · Protección y Prevención, Sala Situacional y Central

Aplicación web para el control de acceso, materiales y visitantes en puntos de control, con apertura/cierre de turno validado, auditoría de eventos e importación masiva de datos maestros.

## 🏗️ Arquitectura

| Capa | Tecnología | Ubicación |
|------|------------|-----------|
| Frontend | React 18 + TypeScript + Vite + Tailwind (glassmorphism oscuro) | `frontend/` |
| Backend | FastAPI + SQLAlchemy 2 + Pydantic v2 | `backend/app/` |
| Base de datos | PostgreSQL 15 | docker compose |
| Producción | Gunicorn (4 workers UvicornWorker) + Nginx SSL + rate limiting | `Dockerfile.prod`, `nginx/`, `docker-compose.production.yml` |

**Organización del backend:** `api/` (rutas por módulo), `crud/` (acceso a datos), `models/` (tablas), `schemas/` (validación), `core/` (config, seguridad, motor UPSERT de importación).

**Fase 3.** El [Departamento Central](docs/central.md) está disponible en `/dept/central` para ADMIN y GESTOR_CENTRAL. Incluye resumen en vivo, filtros combinados, movimientos, turnos, eventos, auditoría y gestión de accesos. El [modelo departamental](docs/modelo-departamental.md) conserva las identidades globales y el bloqueo por punto. DPP y Sala Situacional mantienen sus rutas.

La API requiere la migración `0003_central`. ADMIN puede delegar la gestión a GESTOR_CENTRAL. Los usuarios con tokens anteriores necesitan iniciar sesión de nuevo para entrar a Central.

**Rutas por cuenta.** El portal público ofrece las tres entradas conocidas. Tras iniciar sesión, la API identifica el departamento de la cuenta y entrega el catálogo completo únicamente a los perfiles de Central. Los nuevos departamentos operativos utilizan `/dept/<id>` y las mismas páginas de turnos, movimientos y consultas. El operador puede entrar directamente por `/login`. Las rutas cortas de DPP siguen disponibles.

## 🔐 Reglas de negocio críticas

1. **Aislamiento por punto de control:** cada movimiento (personal/materiales/visitantes) pertenece a la sesión ACTIVA del punto; las consultas filtran por `sesion_id`.
2. **Bloqueo exclusivo:** un punto solo admite UNA sesión `ACTIVA` (validado en `crud/sesion.crear_sesion`).
3. **Override ADMIN:** la apertura forzada cierra la sesión anterior como `CERRADA_FORZADA` y la liberación manual como `LIBERADA_ADMIN`; ambas escriben en la tabla `eventos` (auditoría). La liberación exige razón.
   - Endpoint canónico: `POST /api/sesion/liberar-punto` (solo ADMIN).
   - `POST /api/zonas/puntos-control/{id}/liberar` está **DEPRECADO**: delega en el canónico (compatibilidad hacia atrás).
4. **Zonas como clasificadores:** cascada Zona → Punto (la zona filtra puntos disponibles; no bloquea).
5. **Importación masiva:** motor UPSERT (`INSERT … ON CONFLICT DO UPDATE`) para 9 tipos de datos maestros, con reporte de errores por fila.

## 🚀 Ejecución en desarrollo

```bash
# 1. Base de datos + servicios
docker compose up -d db

# 2. Backend
cd backend
cp .env.example .env          # complete SECRET_KEY: python -c "import secrets; print(secrets.token_urlsafe(64))"
pip install -r requirements.txt
# Solo en una BD nueva y vacía, antes del primer arranque
alembic upgrade head
uvicorn app.main:app --reload # http://localhost:8000/docs

# 3. Frontend
cd frontend && npm install && npm run dev  # http://localhost:5173
```

## 📦 Despliegue en producción

Antes de iniciar los servicios con esta versión, aplicar la [guía de migración](backend/migrations/README) en una ventana sin escrituras. La API comprueba la versión de PostgreSQL al arrancar. En bases v6 sin versión, verificar la estructura y registrar la línea base antes de actualizar.

```bash
cp .env.production .env.production.local   # Y rellene secretos (nunca versionar)
docker compose -f docker-compose.production.yml --env-file .env.production.local build
docker compose -f docker-compose.production.yml --env-file .env.production.local up -d --wait db
# Solo para una base vacía o con revisión de Alembic verificada
docker compose -f docker-compose.production.yml --env-file .env.production.local run --rm backend alembic upgrade head
docker compose -f docker-compose.production.yml --env-file .env.production.local up -d
./scripts/healthcheck.sh                   # verificación db/backend/frontend
./scripts/backup.sh ./backups              # pg_dump + uploads + checksums (retención 30 días)
./scripts/restore.sh backups/siscap_db_<TS>.dump
```

Coloque sus certificados en `nginx/ssl/fullchain.pem` y `nginx/ssl/privkey.pem` (ignorados por git). El proxy aplica HSTS, rate limiting (login 5 r/m) y redirige HTTP→HTTPS.

## Pruebas y migraciones · Fase 3

Esta fase usa el esquema `0003_central` sin cambios de tablas. Actualizar también la API para incluir el departamento en el perfil, las opciones de puntos y la paginación estable de auditoría.

Desde `frontend/` con Node.js 20

```bash
npm ci
npm test
npm run build
```

En desarrollo, Vite usa `http://localhost:8000` para la API. En producción se usa el mismo origen bajo `/api/` a través de Nginx. Para otra ubicación definir `VITE_API_URL` con el origen del backend al compilar.

**Para una base v6 con datos**, seguir la [guía de adopción y recuperación](backend/migrations/README)
antes de ejecutar Alembic. La primera revisión representa el esquema existente.
Cada cambio de esquema requiere una migración versionada y su prueba.

Desde `backend/` con Python 3.11

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
```

Sin `TEST_POSTGRES_URL` se utiliza SQLite en memoria y se omiten siete pruebas
específicas de PostgreSQL. Para la validación completa, configurar esa variable
con una URL PostgreSQL 15 sin parámetros, en un servidor de pruebas con permiso
para crear bases, y repetir pytest. La suite crea y elimina sus propias bases
`siscap_test_<uuid>`. La conexión inicial solo sirve para gestionar esas bases.
La CI ejecuta la suite sobre PostgreSQL 15.

Se prueban el ciclo de turnos y sus permisos, el aislamiento de movimientos
entre sesiones, el alcance configurable de Sala, las nueve categorías de importación,
el índice parcial y la instalación, adopción y reversión de la línea base.
La API v6 registra y consulta movimientos. No expone edición ni eliminación.

**Importaciones parciales.** Cada fila se procesa con un punto de guardado
de SQLAlchemy. Un error de validación, de tipo de dato o de integridad revierte
solo esa fila. El historial muestra su posición y el motivo. El sistema cuenta
las altas y actualizaciones una vez que la base acepta la fila. Confirma cada
100 filas y guarda el último lote junto con el historial. Un fallo de conexión
o de confirmación interrumpe el proceso y puede dejar lotes previos confirmados.

La corrección se aplica a las nuevas importaciones. Para revisar importaciones
parciales anteriores, comparar el archivo de origen con los registros actuales
antes de reimportar los faltantes.

## 🗂️ Estructura

```
backend/    app/{api,crud,models,schemas,core,db,utils}  Dockerfile[.prod]  .env.example
frontend/   src/{pages,components,services,config,types} Dockerfile[.prod]  nginx.conf
nginx/      nginx.conf + ssl/                            scripts/ backup|restore|healthcheck
docker-compose.yml (dev) · docker-compose.production.yml (prod) · .env.production (plantilla)
```
# Siscap-Web
Sistema para en control de acceso de personal
