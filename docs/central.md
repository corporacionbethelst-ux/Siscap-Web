# Departamento Central · Interfaz y API

La revisión `0003_central` activa CENTRAL. DPP conserva su operación por punto y Sala Situacional empieza con acceso de lectura a DPP. Los nombres de nuevas áreas se definen al darlas de alta. La revisión `0005_cuentas` incorpora el [directorio de usuarios y permisos](cuentas.md).

## Uso del panel

Acceder por el portal o por `/dept/central`. El perfil GESTOR_CENTRAL llega directamente al panel al iniciar sesión. ADMIN puede elegir el módulo en el portal. La URL de una pantalla no concede permisos.

| Vista | Uso |
| --- | --- |
| [Sala Situacional](ss-3.md) | Para GESTOR_CENTRAL con monitoreo territorial. Indicadores, seguimiento y escalamiento autorizado. |
| Usuarios | Solo ADMIN. Alta directa por departamento, ficha de permisos, contraseña temporal, reasignación y estado de la cuenta. |
| Resumen | Muestra los últimos siete días por defecto. El indicador de conexión distingue la recepción en vivo de los reintentos. Al perder la conexión se consulta el resumen cada 15 segundos hasta restablecer el flujo. |
| Movimientos | Cronología de personal, materiales y visitantes. Exportar desde esta vista o desde el resumen descarga el resultado filtrado completo dentro del límite del servidor. |
| Turnos | Estado actual de los puntos. Seleccionar turnos de la página, revisar la lista y confirmar con motivo. Los filtros de fechas se reservan para el histórico. |
| Eventos | Incidencias de seguridad filtradas por departamento, punto, zona y período. |
| Auditoría | Consultar actor, motivo y detalle de cada registro. Al paginar se conserva el límite superior del primer resultado. Actualizar vuelve a incluir las consultas más recientes. |
| Gestión | Seleccionar el área para editar su ficha, crear puntos con zona, configurar Sala y administrar los permisos de las identidades. ADMIN también puede reasignar cuentas. |

Para incorporar un área, crear el departamento con su código oficial, activarlo, añadir puntos con su zona y conceder acceso a las fichas de personal requeridas para el turno. En las cuentas del área de origen, reasignar al operador al nuevo destino. Su siguiente inicio de sesión lo dirigirá a `/dept/<id>`. No hace falta añadir una copia del módulo al frontend.

El portal previo a la autenticación mantiene accesos a DPP, Sala y Central. La lista completa de departamentos se consulta con permisos de gestión. Cada cuenta operativa recibe su propia ficha mediante `/api/auth/me`. Los filtros de zona y punto usan una sola consulta a `GET /api/consolidacion/puntos` sin incluir cuentas de usuarios.

## Acceso

El inicio de sesión habitual emite un JWT con `sub`, `rol`, `departamento_id`, `version_acceso` y vencimiento. `GET /api/auth/me` devuelve la adscripción. La API comprueba la cuenta y el departamento en cada solicitud. Tras cambiar el rol o la adscripción hay que iniciar sesión de nuevo. Los tokens v6 firmados que todavía estén vigentes conservan el acceso anterior mientras la cuenta mantenga su rol y departamento originales. Central requiere un token nuevo.

| Rol | Ámbito |
| --- | --- |
| OPERADOR | Un departamento activo. Registra movimientos en sus propios turnos activos. |
| OBSERVADOR_SALA | Solo consulta las áreas activas habilitadas para su Sala. Sin asignaciones se deniega la consulta. |
| ADMIN | Administración habitual de DPP y cuentas de Sala. Acceso transversal en las rutas de Central y delegación de roles. |
| GESTOR_CENTRAL | Gestión, consultas y exportación en las rutas centrales. Sin acceso a las mutaciones operativas ni a la asignación de usuarios. |

Para delegar la gestión, ADMIN puede crear una cuenta directamente en CENTRAL desde Usuarios. Para trasladar una cuenta existente sin turno, obtiene el ID de CENTRAL con `GET /api/departamentos` y envía `PUT /api/departamentos/{id}/usuarios/{usuario_id}` con este cuerpo.

```json
{"rol":"GESTOR_CENTRAL","razon":"Delegación de supervisión regional"}
```

No se crea una contraseña predeterminada para Central. El destino debe estar activo y ser compatible con el rol. Se protegen las cuentas ADMIN y la propia cuenta. Una reasignación conserva el departamento histórico de turnos y movimientos.

## Gestión

Todas las escrituras de esta tabla requieren un campo `razon` de 1 a 500 caracteres en el cuerpo JSON. Las rutas son relativas a `/api/departamentos`. Los ejemplos de campos son adicionales al motivo.

| Método y ruta | Función |
| --- | --- |
| GET en la raíz o `/{id}` | Catálogo completo o detalle. |
| POST en la raíz | Alta operativa con `codigo` y `nombre`. Estado inicial `proximamente`, admite `activo` e `inactivo`. |
| PATCH `/{id}` | Cambiar nombre, descripción, color, orden o estado. El código y el tipo son estables. |
| DELETE `/{id}` | Baja lógica. Se protegen DPP, SS, CENTRAL y los departamentos con turnos abiertos. |
| GET `/{id}/configuracion` | Usuarios sin credenciales, puntos con sus zonas y salas autorizadas. |
| POST `/{id}/puntos` | Alta con `nombre` y `zona` opcional. Crea la zona si hace falta. |
| PUT `/{id}/usuarios/{usuario_id}` | Solo ADMIN. Asignar `rol` compatible con el destino. |
| PUT `/{id}/sala/{sala_id}` | Conceder o retirar lectura del departamento a esa Sala con `autorizado` booleano. |
| GET `/{id}/permisos/{catalogo}` | Identificadores del catálogo global y nivel local. Admite `offset` y `limite` de hasta 500. |
| PUT `/{id}/permisos/{catalogo}/{identidad_id}` | `acceso` admite `lectura`, `edicion` o `revocar`. Catálogos válidos son `personal`, `visitantes` y `vehiculos`. |

Una identidad nueva queda asignada a su departamento de alta. Compartir la ficha permite consultar los datos actuales. Los movimientos siguen dentro de su departamento original. La edición de una identidad compartida exige permiso y un rol con acceso a la función correspondiente. Una importación sin permiso de edición rechaza esa fila y conserva el resto del lote.

## Consultas y liberaciones

Las lecturas en `/api/consolidacion` admiten `departamento_id` repetido, `zona_id`, `punto_id`, `desde` y `hasta` (fechas ISO inclusivas). Por defecto se consulta hoy según el servidor. El intervalo máximo es de 366 días. Una combinación incompatible de departamento, zona y punto devuelve 404. Los turnos activos reflejan el estado actual, incluso al consultar movimientos pasados. La zona de filtro es la asignación actual del punto.

| Ruta | Resultado |
| --- | --- |
| GET `/resumen` | Totales y comparación por departamento operativo, incluidas áreas sin actividad. Cuenta turnos activos, entradas, salidas, personal, materiales, visitantes y eventos de seguridad. |
| GET `/tendencias` | Movimientos agregados por día y área con actividad. |
| GET `/sesiones` | Turnos abiertos con identificadores de sesión, punto y departamento. |
| GET `/movimientos` | Cronología unificada de las tres categorías. |
| GET `/eventos` | Eventos de seguridad. Con `auditoria=true` incluye lecturas y gestión de todas las áreas, incluidas SS y CENTRAL. Una fila por par evento y departamento. El parámetro opcional `hasta_id` excluye registros posteriores al ID indicado. |
| GET `/exportar` | Movimientos en `formato=csv` o `formato=xlsx`. Más de 50 000 filas devuelve 413. Acotar con filtros. |
| GET `/stream` | Flujo SSE del panel con los últimos 20 movimientos y 10 eventos críticos. |
| POST `/liberar` | Recibe `sesiones` con hasta 100 IDs y `razon`. Bloquea en orden, valida el lote completo y registra una liberación por turno. Ante una sesión ausente o cerrada, se conserva todo el lote sin cambios. |

Sesiones, movimientos y eventos admiten `limite` (200 por defecto, hasta 1 000) y `offset`. El resumen usa agregaciones SQL con un número de consultas independiente del número de departamentos.

## Tiempo real y auditoría

Usar `fetch` con `Authorization: Bearer …` y procesar la respuesta `text/event-stream`. No enviar credenciales en la URL. El cliente recibe un evento `panel` completo al conectar y tras cambios relevantes. Al reconectar obtiene una instantánea nueva. El evento `fin` indica que debe revisar la autorización o los filtros. Los comentarios de mantenimiento se pueden ignorar.

PostgreSQL emite avisos vacíos en `siscap_central` al confirmar cambios. Cada suscripción usa una conexión dedicada a LISTEN y toma conexiones del pool para refrescar los datos. Reservar capacidad y mantener el proxy sin almacenamiento intermedio para esta ruta. El servidor vuelve a validar permisos antes de cada emisión y revisa el estado cada 15 segundos aunque no haya avisos. SQLite usa consultas periódicas para pruebas.

Las lecturas transversales registran actor, motivo funcional y departamentos consultados. Las mutaciones registran el motivo aportado junto con el cambio en la misma transacción. Los eventos de lectura no activan el flujo. Prever almacenamiento para la auditoría de suscripciones prolongadas. La proyección operativa excluye la bitácora de gestión y lectura de Central.

## Verificación

Seguir la [guía de migración](../backend/migrations/README). Desde `backend/` ejecutar `python -m pytest tests -q` con `TEST_POSTGRES_URL` de una instancia de ensayo. La prueba `test_resumen_cuatro_areas_con_cien_mil_movimientos` mide cinco consultas del resumen con filtros, cuatro turnos y 100 000 movimientos sintéticos de materiales. Ejecutarla con `-s` para ver los tiempos. Esta prueba local no estima la latencia con usuarios concurrentes en producción.
