# SS-0 · Sala Situacional y Departamento Central

**Propuesta de diseño para revisión · Base 632146e · Sin despliegue.** Abrir [el prototipo](prototipo.html) tras descargarlo. Funciona sin Internet, con datos ficticios en memoria. Los perfiles de demostración permiten recorrer el trabajo de distintas personas. No conceden permisos reales.

## 01 · Qué podrá ver Central

**Desde el primer reporte.** Un hallazgo es el relato de una persona. El caso es el incidente que Sala decide atender. La recepción en el servidor inicia la medición. Central ve el hallazgo pendiente aunque Sala todavía no le haya asignado un número de caso.

| Momento ilustrativo | Trabajo en campo y Sala | Qué cambia en Central |
|---|---|---|
| 08:00 | Campo registra H-01 y una posible urgencia por una puerta dañada. | Aparece un pendiente sin responsable. La prioridad es preliminar. |
| 08:02 | Sala abre SS-001 desde H-01. | Un caso reportado. Se conserva la recepción de las 08:00. |
| 08:04 | Llega H-02. El operador verifica la coincidencia y lo vincula. | Dos hallazgos, un caso. La decisión queda registrada. |
| 08:06 | El responsable asignado acepta la atención. | Primera respuesta humana a los 6 minutos. |
| 08:26 | El responsable documenta el trabajo y marca Resuelto. | Resolución a los 26 minutos. Falta validación. |
| 08:30 | El supervisor verifica y cierra con motivo. | Cierre a los 30 minutos. Quedan visibles los tiempos e historial. |

**Acceso rápido al prototipo.** Prueba Nuevo hallazgo → Registrar → Central. Vuelve a Sala, selecciona el reporte y crea un caso. Recorre los cambios de perfil hasta cerrar y vuelve a Central. Reiniciar recupera el escenario inicial. Los minutos de la simulación son ficticios.

**Límite de SS-0.** Solo documentación y maqueta. Quedan fuera la ejecución de SQL, las migraciones, el alta de cuentas, las llamadas a proveedores y los cambios a rutas activas. SS-1 comenzaría con la base de datos y el backend aislados.

## 02 · Modelo de operación

![Entidades de operación y cardinalidades](modelo-1.svg)

## 03 · Modelo de control

![Permisos, auditoría y versionado](modelo-2.svg)

## 04 · Reglas de integridad

| Decisión | Regla para la futura implementación |
|---|---|
| Propiedad | Claves UUID en tablas nuevas. Se conservan las claves enteras de SISCAP. Todas las tablas nuevas llevan sala_id obligatorio apuntando a departamentos.id con código SS activo. El servidor obtiene el ámbito y rechaza su ausencia. Sin valor por defecto DPP. |
| Territorio | ss_territorios es el catálogo de trabajo propio. Se puede copiar una etiqueta autorizada de zonas verificando el par departamento_id y zona_id al incorporarla. Conservar ese par como procedencia informativa, sin sincronización automática ni FK que impida cambios en DPP. |
| Aislamiento | Referencias internas compuestas por sala_id e id. Entre hallazgo y caso incluir también territorio_id. El piloto agrupa hechos del mismo territorio. Cada fila de historial apunta al hallazgo, al caso o a ambos. Si incluye ciclo, debe pertenecer al caso. Las referencias de autor, destinatario y responsable apuntan a usuarios.id. No usar personal.id como cuenta. |
| Recepción | Guardar relato, territorio, tipo sugerido, posible urgencia, hora observada y hora de recepción del servidor. GPS opcional con precisión y permiso, ubicación manual alternativa. Una misma clave de envío por autor y Sala devuelve el registro previo. Repetirla con datos distintos da conflicto. |
| Verificación | Estados del hallazgo pendiente, vinculado o descartado. Solo vinculado lleva caso_id. Crear el caso, primer ciclo y vínculo juntos. Otro reporte del hecho se vincula conservando su origen. Descartar o corregir requiere supervisor, motivo e historial. Nunca dejar un caso sin hallazgos. |
| Concurrencia | Incrementar la revisión del caso con cada decisión. Validar versión y transición bajo bloqueo. Conflicto devuelve 409 y ofrece recargar. Índice único parcial para un ciclo abierto por caso y una asignación sin fin por ciclo. |
| Respuesta | Una versión por publicación con definición de campos, tipos, opciones y reglas en JSONB. Validar en servidor la versión publicada para el tipo de caso. Conservar respuestas y rectificar por referencia. El formulario inicial exige actuación, resultado y observaciones. |
| Archivos | Un único propietario mediante condición exclusiva. Guardar clave privada, huella, autor y metadatos. Validar contenido, tamaño y permisos por descarga. Retirar metadatos de ubicación de copias visibles. Sin URL pública ni borrado en cascada. Definir retención y respaldo antes de datos reales. |

**Consulta y custodia.** Indexar por Sala, territorio, estado y recepción, por plazo pendiente y por caso e instante. Conservar el historial sin edición ni borrado para los perfiles operativos. Mantener fecha y hora con zona en UTC y presentar hora local configurada. Las versiones y motivos quedan disponibles aunque se desactive la cuenta.

## 05 · Matriz de permisos propuesta

**Lectura de la matriz.** Propio limita al autor. Zona exige concesión territorial activa. Asignado exige además una asignación vigente. Extra requiere una capacidad independiente. Un guion deniega la acción en el módulo nuevo.

| Acción | Campo | Operador SS | Supervisor SS | Gestor Central | ADMIN | Observador actual / DPP |
|---|---|---|---|---|---|---|
| Registrar hallazgos | Zona | Zona | Zona | — | — | — |
| Consultar hallazgos | Propio | Zona | Zona | Zona | — | — |
| Ver casos e historial | — | Zona | Zona | Zona | — | — |
| Crear, verificar y vincular | — | Zona | Zona | — | — | — |
| Descartar o corregir vínculo | — | — | Zona | — | — | — |
| Clasificar y asignar | — | — | Zona | — | — | — |
| Aceptar, responder y resolver | — | Asignado | — | — | — | — |
| Devolver, cerrar o reabrir | — | — | Zona | — | — | — |
| Ver archivos privados o GPS preciso | Propio | Extra | Extra | Extra | — | — |
| Panel transversal y auditoría SS | — | — | — | Zona | — | — |
| Escalar con motivo desde Central | — | — | — | Extra | — | — |
| Publicar formatos o exportar | — | — | Extra | Solo exportar con extra | — | — |
| Delegar o revocar accesos SS | — | — | — | — | Sí | — |

**Separación.** La tabla cubre las nuevas funciones. ADMIN conserva el directorio y la auditoría administrativa existente. OBSERVADOR_SALA mantiene el monitoreo de DPP autorizado por alcances_sala. OPERADOR conserva su departamento operativo. GESTOR_CENTRAL mantiene la gestión vigente. Ninguna concesión de Sala cambia esos permisos.

**Cobertura de Central.** Para supervisar toda Sala se asigna lectura de todos sus territorios al gestor designado, con aviso de territorios sin cobertura al crearlos. El acceso a archivos, GPS preciso, exportación e intervención se otorga por separado. Escalar solicita acción a Sala y deja constancia. El cierre corresponde al supervisor.

## 06 · Cómo se autoriza cada acción

**Identidad.** Mantener el inicio de sesión y el directorio existentes. Proponer tres perfiles base nuevos para cuentas adscritas a SS, REPORTANTE_SS, OPERADOR_SS y SUPERVISOR_SS. Separarlos de OBSERVADOR_SALA. Una persona que necesite monitoreo y operación deberá recibir una habilitación adicional de lectura específica, pendiente de diseño posterior. Durante el piloto se mantienen perfiles separados.

1. ADMIN elige una cuenta en Central → Usuarios, el perfil compatible con el departamento, territorio, capacidades, vigencia y motivo. Mostrar resumen antes de confirmar. Bloquear autoasignación y privilegios incompatibles. Registrar otorgante, revocador y cambios en auditoría.
2. La API autentica cuenta activa, versión de acceso, sesión actual y departamento. Para SS exige perfil permitido y concesión vigente para la acción y territorio. Para Central exige GESTOR_CENTRAL y concesión de consulta SS. La administración de concesiones exige ADMIN. Sin concesión no se muestran registros ni conteos.
3. Aplicar límites al consultar listas, detalle, archivos, exportaciones y flujo en vivo. Validar propiedad o asignación en servidor. Denegar con 403 una función prohibida y responder 404 al consultar un identificador ajeno. Los controles visuales solo ayudan al usuario.
4. Al revocar, cambiar de departamento o desactivar, invalidar accesos previos, cerrar el flujo y limpiar datos visibles. Revisar casos sin responsable y reasignar con motivo. No reciclar permisos tras un traslado.

**Compatibilidad que habrá que resolver en SS-1.** Hoy rol_departamento devuelve un único perfil por tipo y get_current_user otorga ámbito operativo en su rama general. Ampliar la validación en autenticación y directorio, con exclusión explícita de los nuevos perfiles en rutas heredadas. No permitir que un nuevo rol alcance la rama de escritura existente. Mantener los permisos actuales de /api/cuentas y la administración de DPP sin capacidad para conceder perfiles SS.

**Capacidades independientes.** Registrar cada acceso por usuario, Sala, territorio y acción. Impedir vigencias superpuestas. Distinguir leer panel, abrir evidencia, ver coordenadas, exportar, publicar y escalar. La asignación del caso exige un operador habilitado en ese territorio. Cualquier consulta sensible deja registro.

## 07 · Estados, alertas y respuesta

| Cambio | Quién lo ejecuta | Condición y efecto |
|---|---|---|
| Pendiente → Reportado | Operador o supervisor | Abre caso a partir del hallazgo. Alternativamente vincula a un caso abierto compatible o el supervisor descarta con motivo. |
| Reportado → En verificación | Operador o supervisor | Contrasta los hechos, revisa coincidencias y propone tipo. Supervisor confirma prioridad y asigna. |
| En verificación → En atención | Operador asignado | Aceptación humana registrada. Un mensaje recibido o una asignación no detiene el reloj de primera atención. |
| En atención → Resuelto | Operador asignado | Formato válido y constancia exigida según tipo. Se registra la resolución, pendiente de validación. |
| Resuelto → En atención | Supervisor | Devuelve con motivo. Mantener primera atención, historial de resolución y plazos del mismo ciclo. |
| Resuelto → Cerrado | Supervisor | Verifica la actuación, registra motivo y finaliza la asignación y el ciclo. |
| Cerrado → En verificación | Supervisor | Reabre con fundamento y nuevo ciclo. Requiere nueva asignación y aceptación. Conserva los tiempos anteriores. |

**Reloj.** Desde la recepción más temprana vinculada, incluso si el caso se abre después. Si se incorpora un reporte anterior, recalcular y auditar. Reaperturas desde la reapertura. Guardar los objetivos aplicados por ciclo y los cambios de prioridad. La reasignación no reinicia el reloj.

| Objetivos de ensayo pendientes de aprobación | Crítica | Alta | Media | Baja |
|---|---|---|---|---|
| Primera atención | 5 min | 15 min | 30 min | 60 min |
| Resolución | 2 h | 8 h | 24 h | 72 h |

**Avisos.** Posible crítico desde la recepción, confirmación de prioridad, falta de responsable, vencimiento, resolución y reapertura. Distinguir aviso preliminar de caso confirmado. Alertar una vez por hito y destinatario. Proponer escalamiento a supervisor y Central al vencer, incluso si aún no se abrió el caso. La clasificación automática solo sugiere.

## 08 · Pantallas y navegación

| Entrada propuesta | Persona y tarea | Controles y resultado esperado |
|---|---|---|
| Sala → Monitoreo actual | Observador o ADMIN | Mantener /dept/sala-situacional, filtros y consultas autorizadas. No insertar controles de escritura en la vista existente. |
| Sala → Nuevo hallazgo | Campo desde el teléfono | Territorio, referencia manual o GPS, tipo, relato, urgencia, fecha observada y evidencia. Confirmación con código. Reintentar el mismo envío sin duplicarlo. |
| Sala → Bandeja | Operador y supervisor | Separar hallazgos pendientes y casos abiertos. Buscar por estado, tipo, antigüedad, prioridad, zona o responsable. Comparar antes de vincular. |
| Sala → Expediente | Equipo autorizado | Cabecera con estado, plazos y responsable. Hallazgos, archivos, respuesta versionada, cambios y acciones permitidas. Solicitar motivo en decisiones sensibles. |
| Central → Sala Situacional | Gestor habilitado | Pendientes, críticos, vencimientos, casos sin asignar y por validar. Filtros compartidos, hora de sincronización y acceso a historial. Mantener por separado el resumen de movimientos. |
| Central → Usuarios | ADMIN | Ampliar la ficha con capacidades SS, alcance, vigencia, motivo, vista previa y revocación. No alterar la delegación actual a otros perfiles. |
| Sala → Formatos y análisis | Supervisor habilitado | Publicar versiones y previsualizar. Medir evolución por tipo, territorio y periodo. Mapas agregados, exportaciones controladas e informes programados en fases posteriores. |

**Estados de interfaz.** Vacío indica que no hay pendientes en el alcance. Sin permiso oculta la ruta y limpia datos. Sin conexión marca la última actualización válida y evita confirmar operaciones no guardadas. Conflicto muestra la versión reciente y permite revisar cambios antes de reintentar.

**Rutas candidatas.** Nuevas páginas bajo /dept/sala-situacional/gestion y /dept/central/sala. Ampliar la lista explícita de rutas de frontend y validarla contra permisos del servidor. No utilizar rutas operativas genéricas. El prototipo ilustra los recorridos principales y no simula la autenticación real.

## 09 · Integración en tiempo real

**Flujo propuesto.** Campo → API de Sala → transacción PostgreSQL → actualización autorizada en Sala y Central. Central consulta una proyección propia de SS. El resumen vigente solo incluye departamentos operativos. SS conserva el tipo observación.

| Contrato candidato | Responsabilidad |
|---|---|
| POST /api/ss/hallazgos | Validar autor, territorio y clave de envío. Persistir hallazgo, historial y auditoría con hora del servidor. |
| GET /api/ss/bandeja y GET /api/ss/casos/{id} | Filtrar en origen y paginar. Mostrar estados, plazos y acciones permitidas. Archivos mediante descarga autenticada aparte. |
| POST /api/ss/casos y POST /api/ss/casos/{id}/acciones | Abrir desde hallazgo o ejecutar una transición explícita con revisión, motivo y clave de reintento. Rechazar cambios arbitrarios de estado. |
| GET /api/central/ss/panel y /api/central/ss/stream | Proyectar pendientes y casos en el mismo ámbito. Revalidar permisos en cada emisión. Permitir desglose por caso y consulta de historial. |
| POST /api/central/ss/casos/{id}/escalar | Solo con habilitación expresa. Registrar solicitud, motivo, actor y destinatario sin cambiar estado ni asumir la atención. |

1. Guardar cada cambio junto a ss_historial, auditoría y avisos aplicables. Usar eventos de gestión o lectura asociados a SS mediante eventos_departamentos. Excluir fotos, GPS, datos privados y textos libres sensibles de la auditoría general. Sin movimientos ni eventos de seguridad de DPP.
2. Emitir aviso vacío en canal PostgreSQL propio tras confirmar. Un fallo revierte todo. Reutilizar el patrón SSE de Central con autorización Bearer, instantánea inicial, renovación y lectura periódica de respaldo. Las consultas auditadas no disparan nuevos avisos.
3. Al recuperar conexión, reconstruir desde base persistente los pendientes, expediente e historial. Mostrar antigüedad del último dato hasta sincronizar. Controlar consumo de conexiones y avisos de plazos aunque no haya escrituras.
4. Diferir WhatsApp y correo. Una salida persistente por acción, canal y destinatario, con clave única y trazabilidad de intentos. Aplicar plantillas aprobadas, reintentos limitados y conciliación de entregas ambiguas. En ensayo usar un receptor simulado.

## 10 · Criterios para habilitar el piloto

**Validación futura en instalación aislada.** Primero datos sintéticos. Después copia autorizada y protegida, volúmenes independientes, credenciales de ensayo y comunicaciones externas bloqueadas. Confirmar que la instancia está rotulada como pruebas antes de cualquier migración. No conectar a la base activa.

| Prueba | Resultado exigido para avanzar |
|---|---|
| Regresión de DPP | Comparar contra línea base de apertura, seis movimientos, observación y cierre. Igual conteo, permisos y sesiones. Un caso de Sala aporta cero movimientos y cero alertas de seguridad DPP. |
| Sala actual | El observador ve las mismas áreas de alcances_sala y no escribe por interfaz ni por API. Las cuentas SS nuevas no acceden a turnos, importaciones, cuentas ni catálogos operativos. |
| Central | Un hallazgo llega antes de ser caso. Dos hallazgos, un caso, un historial. Filtros funcionan sin filtrar datos ajenos. La auditoría conserva el actor y el motivo. |
| Privacidad | Probar acceso directo por identificador, archivo, GPS, exportación y SSE. Revocar en vivo, comprobar desconexión y acceso denegado al recuperar sesión. |
| Consistencia | Reenvío móvil, dos cierres simultáneos, devolución, reapertura y fallo parcial. Sin duplicados, historial perdido ni avisos de transacciones revertidas. |
| Tiempo real | Objetivo de ensayo a ratificar, al menos 95 de 100 cambios visibles en menos de 5 segundos tras confirmar. Medir también reconexión, expiración del token y cambios con dos gestores. |
| Recuperación | Restaurar datos y medios juntos. Validar migración futura desde 0005_cuentas en copia desechable. Actualizar comprobación del paquete Linux. Ensayar desactivación y retorno conservando expedientes. |

**Decisiones que propongo ratificar antes de SS-1.** Reporte directo desde campo, territorios propios de Sala, supervisión completa de Central con escalamiento opcional, cierre y reapertura reservados al supervisor. Acordar plazos, catálogo inicial, plantilla anonimizada y conservación de evidencias antes de la prueba con datos reales.

**Referencias locales.** [Modelo](../../backend/app/models/models.py) · [Perfiles](../../backend/app/core/security.py) · [Filtros](../../backend/app/db/session.py) · [Consolidación](../../backend/app/crud/consolidacion.py) · [Rutas](../../frontend/src/config/departamentos.ts) · [Directorio](../cuentas.md) · [SSE](../central.md)
