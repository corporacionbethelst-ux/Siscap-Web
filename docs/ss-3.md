# SS-3 · Monitoreo en vivo desde Central

Accede a **Departamento Central → Sala Situacional** o a `/dept/central/sala`. La información procede del historial y de los expedientes de Sala. Los movimientos de DPP conservan su propio resumen. Esta fase utiliza el esquema de [SS-2](ss-2.md) en la revisión `0007_fotos_ss`.

## Acceso y privacidad

1. ADMIN abre **Central → Usuarios** y busca al gestor de CENTRAL. En **Permisos de Sala** concede **Supervisar desde Central** en cada territorio que corresponda. Revisa la lista de territorios sin cobertura.
2. Para consultar fotos, ver coordenadas precisas o solicitar intervención se necesita el permiso adicional de cada función en el mismo territorio. La administración de cuentas no autoriza a leer expedientes.
3. El gestor inicia sesión y entra en **Sala Situacional**. Solo se incluyen territorios con permiso vigente. Sin ellos se informa que el monitoreo no está disponible. Una revocación invalida la sesión y requiere autenticarse de nuevo.
4. Los listados de pendientes omiten relatos, fotos y coordenadas. El detalle requiere una consulta autorizada. La descarga privada comprueba permisos y huella, impide caché y deja constancia de la consulta.

## Cómo leer el tablero

Los filtros de territorio, tipo y prioridad afectan a indicadores, rendimiento, actividad y registros. Elige una tarjeta para ver el subconjunto correspondiente. Una segunda pulsación recupera el listado completo. **Ver registros** permite seleccionar también estados y casos cerrados. Las tarjetas mantienen los totales del filtro general al cambiar de grupo o página.

| Indicador | Interpretación |
| --- | --- |
| Por verificar | Hallazgos pendientes sin vincular. Muestran prioridad sugerida. |
| Casos abiertos | Casos sin cierre, incluidos los resueltos por validar. |
| Críticos | Pendientes y casos abiertos de prioridad crítica. |
| Fuera de plazo | Pendientes con la primera atención vencida y casos abiertos sin resolver con plazo de atención o resolución vencido. |
| Sin asignar | Casos abiertos sin asignación vigente a un operador habilitado. |
| Por validar | Casos resueltos que esperan la decisión de supervisión. |

Los grupos se superponen. Por ejemplo, un hallazgo puede estar pendiente, ser crítico y estar fuera de plazo. La franja roja permite consultar la intersección de críticos y vencidos. Los plazos son los del piloto. La pantalla muestra la hora local del navegador.

**Primera atención** mide el tiempo entre el inicio de cada ciclo y la aceptación humana. Se consideran todos los ciclos con primera atención del conjunto filtrado, incluidos los de casos cerrados. Los pendientes se excluyen. La mediana divide las mediciones en dos mitades. El percentil 90 indica el tiempo dentro del cual se atendió aproximadamente el 90 % de los ciclos. Se interpolan valores entre mediciones. Las reaperturas cuentan los ciclos posteriores al primero.

**Actividad reciente** muestra los últimos 20 cambios, aunque estén fuera de la página actual. Al abrir un caso se ven responsables, plazos, ciclos, respuestas, evidencias autorizadas y motivos. Un hallazgo ya vinculado permite abrir su expediente.

**Escalar a Sala** solo aparece en casos sin cerrar y territorios con permiso de escalamiento. Describe el motivo y pulsa **Enviar solicitud**. El servidor registra la intervención, el actor, los avisos internos y la revisión. El estado, el responsable y los plazos se mantienen. Reintentar el mismo envío desde el formulario reutiliza su clave. La validación y el cierre siguen en Sala. No se envían correos ni mensajes externos.

## Conexión y recuperación

- **En vivo** aparece tras recibir la primera instantánea. La hora de sincronización incluye los pulsos del servidor. PostgreSQL avisa después de confirmar cada cambio y se vuelven a comprobar plazos y accesos cada 15 segundos aunque nadie escriba.
- Al perder el canal, se identifica la consulta de respaldo y se reintenta con espera creciente. Si tampoco responde la consulta se ocultan los datos. Si termina la autorización se detienen los intentos. Al cambiar de filtro se cancela el flujo anterior.
- La API de [SS-1](ss-1.md) comparte los parámetros de `GET /api/central/ss/panel` y `GET /api/central/ss/stream`. Además de territorio_id, prioridad, limite y offset admite tipo_id y grupo. Los grupos válidos son pendientes, abiertos, criticos, vencidos, sin_asignar, por_validar, cerrados, criticos_vencidos, en_atencion, en_verificacion y reportado. Los listados se paginan por separado con el mismo desplazamiento. El flujo usa Bearer y SSE. Cada suscripción PostgreSQL mantiene una conexión de escucha.

## Validación sin producción

Usar el paquete de ensayo aislado y dos sesiones de navegador independientes. Mantener el tablero abierto como gestor. En una ventana privada entrar como reportante, registrar un hallazgo de prueba y comprobar en Central el incremento de pendientes sin recargar. Abrir el detalle, verificar la ubicación y consultar una foto ficticia si se habilitó su acceso. Probar los filtros y el escalamiento en un caso de ejemplo. Como operador, comprobar que el historial incluye el motivo y que el estado no cambió.

Antes de un despliegue se debe validar la capacidad de conexiones, el proxy sin almacenamiento intermedio para SSE, la retención de datos y el rendimiento en la red de destino. Los ensayos sintéticos locales no determinan tiempos garantizados en esa red.
