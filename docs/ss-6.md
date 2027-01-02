# SS-6 · Seguimiento entre Sala Situacional y Central

El diseño original no enumera una fase SS-6. Esta entrega desarrolla el seguimiento de las solicitudes de intervención, los filtros personalizados y los criterios de aceptación del piloto de [SS-0](ss-0/README.md). El paquete de Linux usa una instalación de prueba independiente. Los datos son ficticios y los proveedores de [SS-5](ss-5.md) siguen simulados.

## Prueba en Linux desde cero

1. Necesitas Linux x86_64 con Docker local, Compose v2 y OpenSSL. Descomprime **SISCAP_SS6_Linux.zip** en una carpeta nueva. Entra en la carpeta que contiene `iniciar.sh`, haz clic derecho sobre un espacio vacío y elige **Abrir en terminal**.
2. Ejecuta `bash iniciar.sh`. La primera ejecución requiere acceso a las imágenes base de Docker. El servicio publica solo el puerto local 15181. Si está ocupado, no detengas servicios ajenos al ensayo.
3. Abre [el inicio de sesión](http://localhost:15181/login). Comprueba la banda **Pruebas**. La clave de las cuentas de ensayo es `Ficticio_Sala239`.
4. Entra con **gestor**. En Central abre **Sala Situacional**, busca **Cerradura averiada en el portón de servicio** y pulsa sobre el caso. En **Escalar a Sala** escribe un motivo ficticio y pulsa **Enviar solicitud**. Cierra la ficha y abre **Seguimiento → Respondidas**. Deja abierta esta ventana.
5. Abre una ventana privada e ingresa a la misma dirección como **jefess**. Pulsa **Seguimiento → Activas**. Lee el motivo, pulsa **Confirmar recepción**, escribe en **Respuesta a Central** y pulsa **Enviar respuesta**. Mantén la vista en **Activas** para ver ambos pasos en el mismo lugar.
6. Vuelve a la primera ventana. Comprueba la respuesta en **Respondidas**. Revisa la secuencia de autores y horas, abre **Ver caso** y comprueba que el estado y el responsable se mantienen.
7. En **Seguimiento**, prueba **Por vencer** con 60 minutos de anticipación y **Vencidos**. Abre el hallazgo crítico. Prueba **Guardar vista** y vuelve a abrir Seguimiento. Pulsa **Restablecer** para recuperar la selección inicial.
8. Para probar el monitoreo con dos gestores utiliza **gestor2** en otra sesión independiente. Con **campo** registra un hallazgo ficticio. Ambos gestores deben verlo en **Actividad reciente**. La cuenta **salaop** conserva la operación de casos y **adminss** administra permisos.
9. Para comprobar la recuperación, cierra las ventanas de ensayo y deja los contenedores en marcha. Desde la misma carpeta ejecuta `bash verificar_copia.sh`. Espera la confirmación de los conteos y de la integridad de los adjuntos. Si no agregaste evidencias, el número de archivos será cero.
10. Ejecuta `bash detener.sh` para detener solo este ensayo. Para retomarlo usa `bash iniciar.sh` en la misma carpeta. Conserva el archivo oculto `.ss6.env` creado al iniciar. No compartas esa carpeta una vez inicializada.

## Criterios operativos

| Vista | Qué muestra |
| --- | --- |
| Activas | Solicitudes pendientes de acuse y solicitudes recibidas que aún esperan respuesta |
| Sin acuse | Central solicitó una actuación y el supervisor aún no confirmó la recepción |
| Recibidas | Un supervisor del territorio confirmó la recepción |
| Respondidas | Respuesta registrada con fecha y autor, incluso después del cierre |
| Sin respuesta al cierre | Solicitudes del ciclo que terminó sin respuesta. Reabrir el caso no permite modificar el ciclo anterior |
| Por vencer | El siguiente plazo dentro de los próximos 5, 15, 30 o 60 minutos, según el filtro |
| Vencidos | El siguiente plazo pendiente que ya venció |

La barra de herramientas avisa de los próximos 15 minutos en todos los territorios autorizados. Las tarjetas dentro de Seguimiento usan los filtros de esa ventana. **Guardar vista** recuerda únicamente identificadores de filtros, grupo y anticipación en el navegador, por cuenta y módulo. Al abrir se comprueban contra los catálogos disponibles. La hora se muestra en la zona de Venezuela.

Se considera la verificación de hallazgos pendientes y la primera atención o resolución del ciclo abierto de cada caso. Se excluyen los casos ya resueltos y cerrados. No se cuentan de nuevo los hallazgos vinculados. Estas alertas son visuales. Los vencimientos efectivos conservan sus avisos internos y las reglas de comunicación de SS-5. Un acuse de recepción de la solicitud es independiente de la lectura de un aviso y del inicio de la atención del incidente.

## Permisos e integración

- Solo el gestor con monitoreo del territorio puede consultar desde Central. Solicitar intervención requiere además la capacidad **Escalar con motivo**. Solo **SUPERVISOR_SS** con operación en ese territorio puede confirmar la recepción y responder. El personal de campo, operador, observador y administrador de usuarios no obtienen capacidades adicionales.
- GET `/api/ss/seguimiento` y GET `/api/central/ss/seguimiento` entregan totales y páginas de 20 filas. Parámetros opcionales `territorio_id`, `tipo_id`, `prioridad`, `grupo`, `minutos` y `offset`. Los totales abarcan todos los registros filtrados antes de paginar.
- POST `/api/ss/casos/{caso_id}/solicitudes/{id}` acepta `accion` con valor `acusar` o `responder` y una `clave` UUID por envío. Para responder se exige `motivo` de 1 a 500 caracteres. La identidad y los permisos se obtienen del servidor.
- La revisión continúa en `0008_envios_ss`. Se usa la solicitud original de SS-3 en el historial del caso. Cada acuse y respuesta queda vinculado al mismo caso, ciclo y evento de solicitud. El bloqueo de fila serializa la actuación con otras respuestas y cierres. El reintento con la misma clave conserva el resultado. Dos acuses distintos concurrentes generan una confirmación y un conflicto. La revisión del caso avanza sin modificar su asignación, estado ni plazos.
- Los avisos de SS-5 con **Todos los avisos** incluyen los nuevos hitos sin el texto de la respuesta. Los motivos y respuestas se consultan en el seguimiento autorizado y el expediente. El panel de Central usa el canal de actualización de Sala. La vista abierta también consulta cada cinco segundos para actualizar vencimientos y recuperarse de cambios. La barra de avisos consulta cada diez segundos.

## Verificación local y límites

El script de recuperación solo se utiliza en el paquete Linux SS-6. Comprueba proyecto, base, conexión y simulación. Lee la base de ensayo con pg_dump y restaura en memoria en un contenedor PostgreSQL temporal sin red. Compara revisión, conteos de Sala y huella del historial y verifica cada evidencia con su longitud y huella. Detiene la copia al terminar. Si un aviso se genera durante la lectura y cambia un conteo, repetir en reposo. Esta comprobación no crea un archivo de respaldo permanente.

En el ensayo local con dos sesiones de Chromium, se crearon 100 hallazgos consecutivos por la API de campo, esperando en cada iteración a que ambos tableros mostraran el código en actividad reciente. Desde la respuesta HTTP de creación hasta la detección en pantalla, los 100 cambios de cada gestor tardaron menos de cinco segundos. Los percentiles 95 fueron 828 y 845 ms, con máximos de 880 y 1001 ms. Un cambio adicional fue visible tras restablecer la conexión del segundo navegador. Se verificó la restauración de 117 hallazgos, 14 casos, 195 registros del historial y una imagen de ensayo.

Esta medición local no predice el rendimiento en la red de destino ni bajo carga simultánea masiva. Siguen pendientes la validación con una copia real autorizada, la política de conservación, la homologación de proveedores y cualquier habilitación en producción.
