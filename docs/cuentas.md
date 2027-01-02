# Central · Usuarios y permisos

El directorio en `/dept/central/usuarios` requiere una sesión actual de ADMIN.
La ruta de la interfaz y cada operación de `/api/cuentas` comprueban el perfil.
Los gestores conservan la supervisión de cuentas en Gestión, sin delegación.
DPP conserva su panel de Administración y Sala mantiene la consulta de sus áreas autorizadas.

## Uso

1. Confirma el entorno en la banda superior. Para los ensayos con datos restaurados debe indicar **Pruebas · Copia restaurada**. Si indica Producción o Entorno sin verificar, detén el ensayo.
2. En **Usuarios → Nuevo usuario** escribe un identificador único de 3 a 50 caracteres, nombre completo y departamento activo. Usa letras sin tildes, números, guion, punto o guion bajo. Empieza por letra o número.
3. En SS elige la opción de observación para consultar las áreas autorizadas o selecciona uno de los tres perfiles de [operación de Sala](ss-2.md). Tras el alta, abre **Permisos de Sala** en la ficha para otorgar el acceso por territorio.

| Destino | Perfil | Alcance |
| --- | --- | --- |
| DPP u otra área operativa | OPERADOR | Turnos propios, movimientos e historial del área |
| SS | OBSERVADOR_SALA | Solo lectura de las áreas operativas activas autorizadas |
| SS | REPORTANTE_SS | Enviar y consultar sus propios hallazgos |
| SS | OPERADOR_SS | Verificar, abrir, vincular y atender asignaciones |
| SS | SUPERVISOR_SS | Asignar, corregir, devolver, validar y reabrir |
| CENTRAL | GESTOR_CENTRAL | Consolidación, auditoría, puntos, permisos y gestión de turnos |

4. Define y confirma una contraseña temporal de al menos 12 caracteres y como máximo 72 bytes. Entrega la clave por un canal seguro. Escribe un motivo sin claves ni datos personales. El usuario dispone de 24 horas para reemplazarla al iniciar sesión. Si vence, restablécela en la ficha.
5. Busca por usuario, nombre o departamento. Selecciona una fila para consultar los permisos y las áreas visibles. Usa Actualizar después de cambios de otros usuarios. El perfil indica las funciones disponibles una vez completado el cambio de contraseña.
6. En la ficha puedes editar el nombre, reasignar, restablecer la clave y activar o desactivar la cuenta. Si hay turno activo, coordina su cierre normal antes de modificar el acceso. Las cuentas ADMIN están protegidas en el directorio.
7. En **Gestión → DPP → Sala** comprueba la lectura para SS. El cambio afecta a todos los observadores de esa Sala. Los permisos de identidades de personal, visitantes y vehículos pertenecen al departamento. Se consultan y modifican en **Gestión → DPP → Permisos**.
8. En **Auditoría** selecciona el departamento y la fecha. Limpia los filtros de punto y zona. Busca la acción, el actor, el motivo y el ID de cuenta en el detalle. Las altas y modificaciones desde Administración de DPP también generan eventos.

## Contrato y pruebas

| Método y ruta | Acción |
| --- | --- |
| GET /api/auth/entorno | Etiqueta del servidor, sin datos de conexión. El paquete local reconoce la conexión aislada por socket de siscap_validacion. |
| GET /api/cuentas | Directorio de 20 filas con buscar, departamento_id y offset. |
| GET /api/cuentas/{id} | Perfil, permisos, áreas, turno y cambio de contraseña pendiente. |
| POST /api/cuentas | usuario, nombre_completo, departamento_id, password y razon. |
| PUT /api/cuentas/{id}/nombre | nombre_completo y razon. |
| PUT /api/cuentas/{id}/estado | estatus ACTIVO o INACTIVO y razon. |
| PUT /api/cuentas/{id}/clave | password temporal y razon. |
| PUT /api/departamentos/{destino}/usuarios/{id} | rol compatible y razon. |

El login conserva el formulario anterior. Solo para una clave temporal válida responde 428 y requiere repetir el formulario con nueva_clave. La clave se sustituye bajo bloqueo antes de emitir el token. Los cambios de estado, clave o departamento invalidan los tokens previos de esa cuenta, incluso si recupera el estado anterior. Los tokens heredados sin versión solo se aceptan en la versión inicial y con las restricciones previas.

Cada cambio y su auditoría se confirman en la misma transacción. El directorio registra CREAR_USUARIO, EDITAR_USUARIO, ASIGNAR_USUARIO, DESACTIVAR_USUARIO, ACTIVAR_USUARIO, RESTABLECER_CLAVE y CAMBIAR_CLAVE. Las consultas quedan como lecturas. Los datos de auditoría se componen por campos explícitos y excluyen las claves.

Para ejecutar la prueba focalizada en memoria desde backend, usa `env -u TEST_POSTGRES_URL python -m pytest tests/test_cuentas.py tests/test_central.py -q`. Desde frontend, usa `npm test` y `npm run build`. La suite PostgreSQL requiere una instancia desechable exclusiva de pruebas y crea bases temporales. Verifica que los operadores y observadores no puedan consultar el directorio y que el gestor no pueda administrar cuentas.

## Permisos adicionales de Sala

[SS-4](ss-4.md) permite conceder **Publicar formatos** al supervisor y **Exportar informes** al supervisor o gestor central. Cada permiso se limita al territorio seleccionado y requiere acceso base vigente.
