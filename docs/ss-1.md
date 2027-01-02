# SS-1 · Backend de Sala Situacional y supervisión en Central

**Alcance.** Esta entrega incorpora la base de datos, la API y el flujo en tiempo real. El monitor de DPP, la pantalla actual de Sala y el panel de movimientos de Central se mantienen. Las nuevas pantallas de gestión y el consumo del flujo desde React corresponden a las siguientes fases. La [maqueta de SS-0](ss-0/README.md) sigue usando datos ficticios.

## 1. Preparar una prueba independiente

Usar una instancia desechable de PostgreSQL 15. El paquete Linux anterior valida la revisión 0005 y requiere una nueva versión antes de restaurar un respaldo para SS-1. No modificar su comprobación manualmente. Las pruebas automatizadas no necesitan un respaldo real.

Desde `backend/`, con Python 3.11 y las dependencias de desarrollo instaladas, ejecutar la comprobación rápida en SQLite.

```bash
env -u TEST_POSTGRES_URL python -m pytest tests/test_ss.py -q
```

Para comprobar concurrencia, migraciones y entrega de avisos también en PostgreSQL, este bloque de Bash crea un contenedor temporal independiente, con puerto local aleatorio, contraseña efímera y sin volúmenes compartidos. Requiere Docker y OpenSSL. Solo retira el contenedor que acaba de crear.

```bash
(
  set -eu
  export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
  contenedor=$(docker run --rm -d --tmpfs /var/lib/postgresql/data \
    -p 127.0.0.1::5432 -e POSTGRES_PASSWORD postgres:15-alpine)
  trap 'docker stop "$contenedor" >/dev/null' EXIT
  for intento in {1..60}; do
    if docker exec "$contenedor" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
    sleep 1
  done
  docker exec "$contenedor" pg_isready -h 127.0.0.1 -U postgres
  destino=$(docker port "$contenedor" 5432/tcp)
  export TEST_POSTGRES_URL="postgresql://postgres:$POSTGRES_PASSWORD@$destino/postgres"
  python -m pytest tests -q
)
```

La suite crea bases temporales con nombres únicos. El archivo [migrations/README](../backend/migrations/README) describe la actualización y la recuperación de una instalación de ensayo persistente. No apuntar Alembic ni las pruebas a la instalación operativa.

## 2. Configurar el piloto en la API de ensayo

En una instalación migrada a `0006_sala`, abrir `/docs` de la API y autenticarse con una cuenta ADMIN de prueba. Las cuentas nuevas deben sustituir la contraseña temporal por el flujo vigente de `/api/auth/login`. Enviar siempre el token Bearer en la cabecera.

1. Crear un territorio y un tipo mediante dos peticiones POST a `/api/central/ss/admin/catalogos/territorios` y `/api/central/ss/admin/catalogos/tipos`. Cada una recibe `codigo`, `nombre` y `razon`. Usar por ejemplo NORTE y FALLA. Guardar los dos UUID devueltos. El alta de tipo prepara el formato de intervención versión 1.
2. Consultar `GET /api/departamentos`. Usar los identificadores de SS y CENTRAL que devuelve la instalación.
3. Dar de alta cuentas de prueba a través de `POST /api/cuentas`. Además de los campos del [directorio](cuentas.md), indicar `perfil_ss` en las nuevas cuentas adscritas a SS. Si se omite, SS sigue creando observadores. Para Central se mantiene el perfil de gestor sin ese campo.
4. Otorgar permisos con `POST /api/central/ss/admin/permisos`. Usar `usuario_id`, `territorio_id`, `capacidad`, `razon` y, opcionalmente, `hasta` con zona horaria. Las concesiones son inmediatas. La consulta `GET /api/central/ss/admin/configuracion` devuelve los catálogos, las concesiones y los territorios sin cobertura de Central.
5. Para revocar, enviar `POST /api/central/ss/admin/permisos/{id}/revocar` con `razon`. Se invalida la sesión anterior. Desactivar o trasladar la cuenta retira los permisos. Al recuperar acceso, el supervisor debe reasignar los casos afectados.

| Cuenta | Capacidad territorial | Acciones |
|---|---|---|
| REPORTANTE_SS | gestion | Registrar y consultar reportes propios. |
| OPERADOR_SS | gestion | Verificar, vincular y abrir casos. Aceptar y resolver los asignados. |
| SUPERVISOR_SS | gestion | Verificar, descartar, corregir vínculos, asignar, devolver, cerrar y reabrir. |
| GESTOR_CENTRAL | monitoreo | Consultar panel, cambios, expedientes y tiempos del territorio. Para supervisar toda Sala conceder cada territorio. |
| ADMIN | Administración | Mantener permisos y catálogos. Sin acceso implícito a expedientes. |

La capacidad adicional `gps` permite consultar coordenadas en el detalle a operadores, supervisores y gestores. El reportante accede a las de su propio reporte. `escalar` habilita al gestor a solicitar atención con motivo. Ambas requieren el permiso territorial base. Los perfiles de SS quedan excluidos de las rutas operativas. OBSERVADOR_SALA conserva la consulta anterior.

## 3. Seguir un incidente

Cada escritura operativa lleva una `clave` UUID distinta. Reutilizarla únicamente para reintentar la misma petición del mismo actor. Si cambia el contenido se recibe 409. La repetición correcta devuelve el resultado de la operación original.

| Paso | Petición | Datos además de la clave |
|---|---|---|
| Consultar catálogos | GET /api/ss/catalogos | Las consultas GET no requieren clave de envío. |
| Reportar | POST /api/ss/hallazgos | territorio_id, tipo_id, relato, ubicacion, prioridad. Opcionales observado con zona horaria, latitud y longitud juntas. |
| Consultar pendientes | GET /api/ss/bandeja | El reportante solo ve sus hallazgos. El equipo ve pendientes y casos. |
| Abrir | POST /api/ss/casos | hallazgo_id y titulo. Se crea el ciclo 1 y se conserva la recepción original. |
| Elegir responsable | GET /api/ss/responsables | Supervisor con territorio_id en la consulta. |
| Actualizar | POST /api/ss/casos/{id}/acciones | accion, revision actual y campos de la tabla siguiente. |
| Consultar | GET /api/ss/casos/{id} | Ciclos, hallazgos, asignaciones, respuestas e historial. |
| Descartar | POST /api/ss/hallazgos/{id}/descartar | motivo. Solo pendientes y supervisor. |

| Acción | Campos adicionales | Efecto |
|---|---|---|
| vincular / desvincular | hallazgo_id, motivo | Mismo territorio. Solo un supervisor puede separar y siempre debe quedar un hallazgo. |
| verificar | Ninguno | De reportado a en_verificacion. |
| asignar | responsable_id, prioridad, motivo | Confirmar prioridad o reasignar. El operador debe estar habilitado. |
| aceptar | Ninguno | Registra la primera respuesta humana sin reiniciar el plazo al reasignar. |
| resolver | actuacion, resultado, observaciones | Guarda respuesta v1 y pasa a resuelto. |
| devolver / cerrar | motivo | El supervisor devuelve a atención o valida el cierre. |
| reabrir | motivo | Inicia otro ciclo en verificación. Conserva el historial anterior. |

Los plazos de ensayo para primera atención y resolución son 5 min y 2 h para critica, 15 min y 8 h para alta, 30 min y 24 h para media, 60 min y 72 h para baja. Los indicadores de vencimiento se recalculan al consultar y al actualizar el flujo. No se activan envíos externos.

## 4. Supervisar desde Central

- `GET /api/central/ss/panel` y `GET /api/central/ss/stream` aceptan territorio_id, prioridad, limite de 1 a 200 y offset. Se paginan independientemente las listas de hallazgos pendientes y casos. Los totales cubren todo el filtro. Se incluyen los 20 cambios más recientes.
- `GET /api/central/ss/hallazgos/{id}` y `GET /api/central/ss/casos/{id}` permiten consultar el detalle autorizado. `POST /api/central/ss/casos/{id}/escalar` requiere clave y motivo. Registra la solicitud e incrementa la revisión sin cambiar el estado.
- Para probar el flujo en una terminal de ensayo con API y TOKEN_GESTOR definidos, usar `curl -N -H "Authorization: Bearer $TOKEN_GESTOR" "$API/api/central/ss/stream"`. Debe aparecer un evento panel inicial y otro al registrar el primer hallazgo. Al revocar el acceso debe finalizar con fin. El cliente debe vaciar datos y validar la sesión antes de reconectar.
- PostgreSQL emite un aviso vacío en siscap_ss tras confirmar el historial o cambios en los permisos o territorios. El flujo reconstruye una instantánea autorizada, comprueba vigencia al emitir y revisa cada 15 segundos aunque no haya avisos. Cada suscripción usa una conexión de escucha. Probar el proxy sin almacenamiento intermedio antes de cualquier despliegue.

## 5. Límites y conservación

Las 15 tablas incluyen reservas de reintentos y registros para evidencias e intentos de notificación. SS-1 registra avisos internos y un formato fijo versionado. El manejo de archivos privados, el editor de formatos, los envíos externos y la interfaz React se desarrollarán en fases posteriores. Evitar datos personales en títulos, ubicaciones libres y motivos. El aviso de PostgreSQL no contiene el relato. Los expedientes y sus datos estructurados se consultan mediante las rutas autorizadas.

Los plazos se usaron como valores de ensayo. Las pruebas locales con datos sintéticos no sustituyen la validación con una copia autorizada, la política de retención ni una prueba de carga en la red del usuario.
