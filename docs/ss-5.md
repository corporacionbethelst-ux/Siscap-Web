# SS-5 · Comunicaciones de Sala Situacional

## Ensayo seguro en Linux

El paquete **SISCAP_SS5_Linux** incluye una interfaz compilada y una base PostgreSQL separada con datos ficticios. Requiere Docker Compose v2, OpenSSL, Linux x86_64 y acceso a las imágenes de Docker. El único puerto publicado es 15180 en la interfaz local. No necesita respaldos ni credenciales reales.

1. Descomprime el paquete en una carpeta nueva. Abre una terminal dentro de la carpeta que contiene `iniciar.sh`.
2. Ejecuta `bash iniciar.sh`. Cuando termine, abre [la página de ingreso](http://localhost:15180/login). Comprueba la banda **Pruebas**. La clave ficticia para las cuentas de esta guía es `Ficticio_Sala239`.
3. Entra con **gestor**. Abre **Sala Situacional → Comunicaciones**. Comprueba que diga **Simulación local**. En **Sector Norte** selecciona correo, críticos y vencimientos, informe diario y Excel. Escribe un motivo, marca el consentimiento y activa la suscripción. Pulsa **Simular informe**. Comprueba el estado **Simulado** en el historial y abre **Ver seguimiento** para revisar el tamaño del adjunto.
4. Cierra sesión. Con **jefess** pulsa **Comunicaciones** y repite para el mismo territorio con WhatsApp, semanal, lunes y PDF. Pulsa **Simular informe**. La simulación no cambia la próxima fecha.
5. Con **campo**, abre **Nuevo hallazgo**, elige **Sector Norte**, tipo **Control perimetral** y prioridad crítica. Escribe una descripción ficticia y una ubicación de referencia. Pulsa **Registrar hallazgo** una sola vez.
6. Vuelve como **gestor** a **Comunicaciones**. Espera unos segundos. El historial debe mostrar dos avisos con el mismo código de hallazgo y los dos informes. **Otra cuenta** identifica un envío ajeno sin revelar el contacto. Con **jefess** solo verás los envíos propios.
7. Para probar el reloj, crea una suscripción diaria en **Sector Sur** con una hora dos minutos posterior a la hora actual en Venezuela. Deja correr Docker y espera sin pulsar **Simular informe**. Verifica un solo informe del día anterior. Pulsa **Cancelar suscripción** para detener los próximos.
8. Para terminar, ejecuta `bash detener.sh` desde la misma carpeta. Conserva el archivo oculto `.ss5.env` que se genera localmente para volver a entrar con `bash iniciar.sh`. Evita compartir esa carpeta después de iniciarla.

## Permisos y alcance

En **Central → Usuarios → Permisos de Sala**, ADMIN concede accesos por territorio. En el ensayo las cuentas de supervisión y gestión ya cuentan con los permisos. Las cuentas existentes del sistema no reciben permisos automáticos.

| Perfil | Permisos por territorio | Alcance |
| --- | --- | --- |
| Supervisor de Sala | Operación en Sala y Recibir avisos e informes externos | Suscripciones e historial propios |
| Gestor de Central | Supervisar desde Central y Recibir avisos e informes externos | Suscripciones propias, seguimiento del territorio y conciliación de resultados inciertos |
| Ambos | Exportar informes, además de los anteriores | Programar informes |
| Operador, reportante y administrador de cuentas | Sin acceso a comunicaciones de expedientes | Conservan sus funciones anteriores |

Cada titular autoriza su propio destino ya verificado. No se permiten direcciones libres desde el navegador. Hay una suscripción activa por cuenta, canal y territorio. Para cambiarla, cancela y vuelve a crear. La baja cancela las salidas pendientes de esa suscripción. Un mensaje que el proveedor ya recibió no se puede retirar. Si cambia el destino, el modo activo, el secreto de firma o se pierde un permiso necesario, el trabajador da de baja la suscripción afectada. Al autorizar de nuevo hay que volver a suscribirse.

## Calendario, privacidad y seguimiento

- El horario es UTC−4, Venezuela. El informe diario contiene el día anterior. El semanal cubre la semana completa anterior de lunes a domingo, independientemente del día elegido para enviar. Tras una parada se procesa el último turno vencido posterior al alta. No se repone automáticamente todo el historial de turnos omitidos.
- Cada trabajador revisa los avisos internos confirmados después del alta y la agenda cada cinco segundos en PostgreSQL. La preparación se coordina con un bloqueo asesor y cada salida se reclama con bloqueo de fila. Los avisos internos y el seguimiento en tiempo real de SS-3 continúan de forma independiente.
- El filtro urgente sigue el criterio del buzón de SS-4, que incluye acciones con prioridad crítica explícita y plazos vencidos. Para todas las transiciones, incluida la resolución, elige **Todos los avisos**. La notificación contiene código territorial, referencia y acción. No incluye ubicación, fotos ni relato.
- Se utilizan los informes de SS-4 con filtros del territorio y período. Los documentos se generan en memoria al enviar. Se excluyen nombres personales, GPS, fotos y relatos. La aplicación conserva la huella del destino y un registro de intentos, sin almacenar el adjunto en la cola.
- Correo acepta PDF y Excel. WhatsApp utiliza PDF. **Simulado** indica que se preparó el mensaje sin salir del equipo. **Aceptado** indica aceptación por el proveedor. La entrega y lectura solo se actualizan si WhatsApp las confirma. Un envío SMTP aceptado aún puede rebotar.
- Los rechazos temporales explícitos permiten dos reintentos, al minuto y cinco minutos después del segundo intento. Un corte ambiguo o un proceso interrumpido durante diez minutos deja el envío **Por revisar**. Central puede filtrar **Solo incidencias**, consultar la referencia, verificarla con el proveedor y **Conciliar** con constancia y resultado. La conciliación no reenvía. Si no hay constancia, mantén el resultado incierto.

## Integración del servidor

La revisión Alembic `0008_envios_ss` crea dos tablas exclusivas de Sala. Para validar desde código usa una base PostgreSQL de ensayo independiente, aplica `alembic upgrade head` y ejecuta `alembic check` desde backend. No apliques el ensayo sobre una instalación operativa. El paquete local ejecuta la migración en su base propia.

`SS5_MODO` admite `apagado` (valor inicial), `simulado` y `real`. El modo real requiere además el perfil de servidor `ENVIRONMENT=production`. La distribución de ensayo usa `test` y `simulado`. Los datos de los proveedores se reciben exclusivamente mediante variables del proceso del servidor. No se incluyen en el repositorio, el navegador ni el paquete. Un cambio de configuración requiere reiniciar el servicio. Para una futura habilitación controlada, el responsable de la infraestructura debe verificar cada destino, la autorización para compartir informes y los siguientes parámetros en un entorno aislado de homologación.

| Variable | Contenido |
| --- | --- |
| SS5_DESTINOS | JSON con identificador de usuario como clave y objetos con campos opcionales correo y whatsapp. El teléfono se expresa en dígitos internacionales, sin signo +. |
| SS5_SMTP_HOST, SS5_SMTP_USER, SS5_SMTP_PASSWORD, SS5_SMTP_FROM | Servidor con TLS implícito en puerto 465, usuario, secreto y remitente autorizado |
| SS5_META_VERSION, SS5_META_TELEFONO_ID, SS5_META_TOKEN | Versión vigente de Graph API con prefijo v, identificador del número emisor y token de acceso |
| SS5_META_IDIOMA, SS5_META_AVISO, SS5_META_INFORME | Código de idioma y nombres de plantillas aprobadas en Meta |
| SS5_META_SECRET, SS5_META_VERIFICACION | Secreto de aplicación para verificar firmas y token independiente de validación del webhook |

Ejemplo de estructura ficticia para SS5_DESTINOS, sin credenciales ni direcciones operativas.

```json
{"25":{"correo":"ensayo@example.invalid","whatsapp":"12025550123"}}
```

La plantilla de aviso recibe un parámetro de texto en el cuerpo, por ejemplo «Sala Situacional informa sobre {{1}}. Consulte SISCAP para el seguimiento». La de informe lleva una cabecera de documento y un parámetro de texto en el cuerpo, por ejemplo «Se adjunta el informe de {{1}}. Uso interno». Registrar en Meta la URL HTTPS terminada en `/api/ss/whatsapp/webhook` para verificación GET y notificaciones POST del campo messages. Se valida la firma sobre el cuerpo original, el identificador del teléfono y la referencia del mensaje. Evitar el registro de parámetros de consulta y cabeceras sensibles en servidores y proxies. No se procesan respuestas de usuarios.

Las API autenticadas emplean `/api/ss/comunicaciones` y `/api/central/ss/comunicaciones`. GET muestra el panel y POST crea una suscripción. POST sobre `/{id}/baja` cancela y `/{id}/simular` prepara un informe de ensayo. Solo Central dispone de `/{id}/conciliar`. El historial se actualiza mediante consulta periódica mientras el panel está abierto.

Las pruebas con proveedores simulados comprueban contratos y efectos locales. La aprobación de las plantillas, la recepción en un teléfono o buzón, las políticas del proveedor y el acceso público al webhook requieren una validación independiente antes de habilitar tráfico real.
