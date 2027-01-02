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

El [Departamento Central](docs/central.md) está disponible en `/dept/central` para ADMIN y GESTOR_CENTRAL. Incluye resumen en vivo, filtros combinados, movimientos, turnos, eventos, auditoría y gestión de accesos. El [modelo departamental](docs/modelo-departamental.md) conserva las identidades globales y el bloqueo por punto. DPP y Sala Situacional mantienen sus rutas.

[SS-14](docs/ss-14.md) documenta la candidata de publicación, el ensayo de cambio y retorno con DPP, y la comprobación conjunta de archivos y PostgreSQL sin conectar con sistemas en servicio.

[SS-13](docs/ss-13.md) reúne la auditoría, las pruebas en Linux, la validación aislada del respaldo y el plan de cambio y retorno. Conserva la revisión `0010_control_guardia`. El ensayo ficticio usa localhost:15188.

[SS-12](docs/ss-12.md) integra el Centro de mando operacional de Central con los eventos, las alertas de guardia y los indicadores de Sala. Ensayo Linux en localhost:15187, sin migración adicional.

[SS-11](docs/ss-11.md) incorpora plazos por territorio, escalamiento de guardias, justificaciones, acciones verificadas, avisos optativos e informes mensuales. El ensayo Linux usa localhost:15186 y la migración `0010_control_guardia`.

[SS-10](docs/ss-10.md) incorpora alertas por demora de recepción de guardias, tiempos por territorio e informes auditados en PDF y Excel para Sala y Central. El paquete Linux usa el puerto local 15185 y la revisión existente `0009_relevos_ss`.

[SS-9](docs/ss-9.md) incorpora relevos de guardia entre supervisores de Sala, comparación de novedades y monitoreo en Central. Usa la revisión aditiva `0009_relevos_ss`. El paquete de ensayo para Linux utiliza el puerto local 15184.

[SS-8](docs/ss-8.md) añade búsqueda avanzada de hallazgos y casos en Sala y Central. Permite abrir los expedientes desde los indicadores del tablero ejecutivo. Mantiene la revisión `0008_envios_ss`.

[SS-7](docs/ss-7.md) habilita la captura sin conexión para reportantes de campo, sincronización de pendientes, revisión de posibles duplicados y tablero ejecutivo en Central. Conserva la revisión `0008_envios_ss`.

[SS-6](docs/ss-6.md) incorpora seguimiento de solicitudes entre Central y Sala, acuses, respuestas, avisos de próximos vencimientos y vistas personalizadas. Conserva la revisión `0008_envios_ss`.

[SS-5](docs/ss-5.md) incorpora avisos por WhatsApp y correo, informes programados e historial en Central. Las salidas externas están desactivadas por defecto.

[SS-4](docs/ss-4.md) añade a Sala y Central análisis por territorio, mapa agregado, exportación PDF y Excel, formatos versionados y alertas internas de vencimiento.

El [tablero SS-3](docs/ss-3.md) en `/dept/central/sala` permite al gestor autorizado monitorear los expedientes de Sala y solicitar intervención con motivo.

La API requiere todas las migraciones hasta `0010_control_guardia`. [SS-2](docs/ss-2.md) incorpora la gestión de Sala en `/dept/sala-situacional/gestion`, con reportes, atención, fotos privadas y acceso por territorio. [SS-1](docs/ss-1.md) añade el backend de expedientes y la supervisión de Sala en tiempo real desde Central. El [directorio de usuarios y permisos](docs/cuentas.md) está disponible en Central para ADMIN. ADMIN puede delegar la gestión a GESTOR_CENTRAL. Los usuarios con tokens anteriores necesitan iniciar sesión de nuevo para entrar a Central.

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

## Topología de producción · Fase 4

```mermaid
flowchart LR
    Cliente[Navegador] -->|HTTPS 443| Proxy[Nginx TLS]
    Proxy -->|SPA y recursos| Web[Nginx con React]
    Proxy -->|API, SSE y health| API[Gunicorn con 4 procesos Uvicorn]
    API -->|Consultas y LISTEN| DB[(PostgreSQL 15)]
    API --> Archivos[(uploads_prod)]
    Inicio[Inicialización única por arranque] --> DB
    Inicio --> Archivos
```

El proxy redirige HTTP a HTTPS, limita los intentos de inicio de sesión y entrega los eventos de `/api/consolidacion/stream`, `/api/central/ss/stream` y `/api/central/ss/mando/stream` sin almacenamiento intermedio. Solo se publican los puertos 80 y 443. Cada suscripción SSE usa una conexión de escucha adicional a las de consulta. Dimensionar PostgreSQL para el número de paneles abiertos y procesos.

| Departamento inicial | Operación y permisos |
|---|---|
| DPP | Mantiene las rutas y sesiones por punto de control. |
| SS | Sala Situacional consulta DPP inicialmente. Central puede modificar su alcance. |
| CENTRAL | Consolida los departamentos autorizados en tiempo real y registra las consultas y cambios. |

El inicializador conserva cuentas, contraseñas y alcances ya configurados. Las identidades de personal, visitantes y vehículos son globales con permisos por departamento. Dar de alta las nuevas áreas desde Gestión cuando se confirmen sus nombres y códigos. Sus páginas usan las rutas dinámicas existentes.

## 📦 Despliegue en producción

Ensayar primero en una copia aislada, con respaldo recuperable de PostgreSQL y del volumen de archivos de la misma ventana sin escrituras. Seguir la [guía de migración](backend/migrations/README) para identificar la revisión y adoptar bases v6 sin versión. Completar las importaciones pendientes antes de detener el sistema anterior. Conservar el nombre del proyecto Compose y los volúmenes al actualizar.

1. Si todavía no hay configuración local, ejecutar `cp .env.production .env.production.local` y `chmod 600 .env.production.local`. Completar los secretos en la copia local. Para una instalación nueva usar valores independientes generados con `openssl rand -hex 32`. Las credenciales de PostgreSQL se interpolan en la URL y deben ser seguras para URL. En instalaciones existentes conservar los valores del servidor y comprobar que el entorno de la terminal no los sustituya.
2. Colocar los certificados TLS en `nginx/ssl/fullchain.pem` y `nginx/ssl/privkey.pem`. Mantenerlos fuera del repositorio.
3. Configurar `SISCAP_ADMIN_PASSWORD` solo en una instalación sin usuarios. El servicio `inicializar` crea únicamente la cuenta `admin` con esa clave (mínimo 12 caracteres y máximo 72 bytes). Si existen cuentas anteriores, verificar un ADMIN activo y rotar cualquier credencial de demostración antes de habilitar el acceso.
4. Con el servicio anterior detenido y la base verificada, ejecutar desde la raíz en Bash.

```bash
produccion=(docker compose --env-file .env.production.local -f docker-compose.production.yml)
"${produccion[@]}" config --quiet
"${produccion[@]}" build backend frontend
"${produccion[@]}" up -d --wait db
"${produccion[@]}" run --rm --no-deps backend alembic current
# Continuar solo en una base vacía o con la revisión previa verificada.
"${produccion[@]}" run --rm --no-deps backend alembic upgrade head
"${produccion[@]}" run --rm --no-deps backend alembic check
"${produccion[@]}" up -d --no-build
"${produccion[@]}" ps -a
# Sustituir por el dominio cubierto por el certificado.
SISCAP_BASE_URL=https://siscap.ejemplo.org ./scripts/healthcheck.sh
```

`inicializar` debe terminar con código 0. Solo entonces se inicia la API. Tras verificar el acceso inicial, retirar la clave de arranque de la configuración y eliminar el contenedor finalizado con `"${produccion[@]}" rm -f inicializar`. Comprobar la apertura y cierre de un turno, la visibilidad de Sala y la actualización del panel de Central. El esquema se migra explícitamente.

Para respaldar, suspender las escrituras y ejecutar `./scripts/backup.sh ./backups` con los contenedores de la base y API en ejecución. Definir `POSTGRES_USER` y `POSTGRES_DB` si se personalizaron. Validar el manifiesto con `sha256sum -c backups/checksums_<marca>.sha256` sustituyendo la marca. Probar la restauración con `pg_restore --exit-on-error --no-owner` en una base vacía y extraer el archivo de uploads correspondiente en un volumen aislado. Comprobar permisos, pendientes, historial y recuentos antes de reabrir. El script de restauración de la base por sí solo no recupera los archivos.

## Pruebas y migraciones

GitHub Actions ejecuta Ruff, Mypy y pytest con PostgreSQL 15. Exige al menos 70 % de cobertura de líneas en **cada** paquete de API, CRUD, núcleo y Sala. También ejecuta TypeScript, Vitest y la compilación de Vite. Un trabajo independiente construye las imágenes, migra una base desechable y prueba HTTPS, la interfaz, SSE, la importación concurrente entre dos instancias y la creación del respaldo.

Desde `frontend/` con Node.js 24.15 o posterior de la rama 24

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
python -m pytest tests -q --cov=app.api --cov=app.crud --cov=app.core --cov-report=term-missing
for area in api crud core; do
  python -m coverage report --include="app/$area/*" --fail-under=70 --precision=2 || break
done
```

Sin `TEST_POSTGRES_URL` se utiliza SQLite en memoria y se omiten las pruebas
específicas de PostgreSQL. Para la validación completa, configurar esa variable
con una URL PostgreSQL 15 sin parámetros, en un servidor de pruebas con permiso
para crear bases, y repetir pytest. La suite crea y elimina sus propias bases
`siscap_test_<uuid>`. La conexión inicial solo sirve para gestionar esas bases.

Se prueban el ciclo de turnos y sus permisos, el aislamiento de movimientos
entre sesiones, el alcance configurable de Sala, las nueve categorías de importación,
el índice parcial y la instalación, adopción y reversión de la línea base.
La API v6 registra y consulta movimientos. No expone edición ni eliminación.

**Importaciones entre procesos.** PostgreSQL guarda la referencia al archivo y su propietario. El volumen compartido conserva el archivo. Solo el administrador que lo subió puede previsualizarlo o confirmarlo dentro del mismo departamento. Dos confirmaciones simultáneas se serializan y solo una lo procesa.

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
