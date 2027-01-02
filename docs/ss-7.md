# SS-7 · Registro de campo y tablero ejecutivo

Se conservan los permisos de Sala y la revisión PostgreSQL `0008_envios_ss`. La entrega habilita la captura diferida para el perfil REPORTANTE_SS, la revisión de posibles coincidencias por Sala y Central y los indicadores ejecutivos de los territorios autorizados. El paquete usa datos ficticios, proveedores simulados y una base nueva, independiente de los ensayos anteriores.

## Prueba en Linux

1. Extrae **SISCAP_SS7_Linux.zip** en una carpeta nueva. Dentro de **SISCAP_SS7_Linux**, junto a `iniciar.sh`, abre una terminal. Necesitas Linux x86_64, OpenSSL y Docker Compose v2 con motor local. El primer arranque descarga las imágenes de Docker si faltan.
2. Ejecuta `bash iniciar.sh`. Espera a que se muestre el mensaje de inicio. En Chrome o Chromium abre [el inicio de sesión](http://localhost:15182/login) y verifica la banda **Pruebas**.
3. Inicia sesión como **campo**. La clave ficticia de las cuentas de este paquete es `Ficticio_Sala239`. Usa una ventana normal. Selecciona **Nuevo hallazgo**. Espera el mensaje **Registro sin conexión disponible en esta pestaña**.
4. Pulsa **F12** o **Ctrl + Mayús + I**. En las herramientas del navegador selecciona **Red** o **Network**. En la parte superior busca **Sin limitación** o **No throttling** y cambia a **Sin conexión** u **Offline**. Mantén abiertas las herramientas. Esta prueba afecta a la pestaña de ensayo. No desconectes la red del equipo ni detengas Docker.
5. Comprueba que Sala muestre **Sin conexión**. Selecciona **Sector Norte**, **Control perimetral** y **Alta**. Escribe «Candado roto en puerta lateral» y como lugar «Patio 8». Puedes adjuntar una foto ficticia. Pulsa **Registrar hallazgo** una vez. Busca el pendiente al principio de la página y pulsa **Revisar**.
6. Con el registro ya guardado, pulsa **Ctrl + R** en la misma pestaña para probar la carga sin red. Comprueba que se conserva el pendiente. Para ensayar la detección de coincidencias registra deliberadamente un segundo hallazgo con los mismos datos. Deben quedar dos pendientes.
7. En la misma pestaña de herramientas, vuelve a **Sin limitación**. Espera la sincronización automática. Si quedan pendientes pulsa **Sincronizar ahora**. Al llegar a cero, comprueba el código del último reporte y entra en **Volver a Sala** si aparece. Verifica los dos reportes en **Mis reportes**. Cierra las herramientas y la sesión.
8. Entra como **gestor**. En **Sala Situacional** abre el reporte más reciente del Norte. Verás la recomendación **Posibles duplicados** con el código del otro reporte. Cierra la ficha y pulsa **Tablero ejecutivo**. Selecciona un territorio y prueba los períodos de 7, 30 y 90 días.
9. Entra como **salaop**. Abre uno de los dos reportes. Compara el lugar y el relato. Si son el mismo hecho, abre un caso titulado «Cierre de puerta lateral» y anota el código. Regresa a la bandeja y abre el segundo reporte. En **Decisión** selecciona **Vincular a un caso existente**, elige el código anotado, justifica la decisión y pulsa **Confirmar vínculo**. Verifica que el expediente reúne dos hallazgos.
10. Regresa como **gestor**. Verás un caso nuevo y dos reportes de campo. Para comprobar la copia del servidor, termina primero todas las sincronizaciones, cierra las ventanas del ensayo y usa `bash verificar_copia.sh`. Para detener este proyecto ejecuta `bash detener.sh`. Conserva el archivo oculto `.ss7.env` y la misma carpeta para reiniciar con `bash iniciar.sh`.

Las cuentas **campo2** y **gestor2** permiten comprobar separación de usuarios y monitoreo concurrente. **jefess** es la cuenta de supervisión y **adminss** gestiona los permisos. No introduzcas información real en este ensayo.

## Reglas del registro sin conexión

- La preparación inicial requiere conexión, una cuenta de campo autorizada y un navegador moderno en HTTPS o localhost. El paquete incluye el formulario compilado. El servidor Vite de desarrollo carece del trabajador de recarga sin red. En una pantalla ya cargada el registro puede continuar mientras la pestaña siga abierta y la sesión sea válida.
- El formulario preparado permite enviar una descripción, referencia, prioridad, hora de observación y hasta tres imágenes reducidas. GPS depende de la autorización y la disponibilidad del dispositivo. Cuando se omite la hora, se conserva la del dispositivo al guardar. Comprueba que el reloj del equipo sea correcto. Los plazos operativos se calculan desde la recepción del servidor.
- El botón de registro guarda el reporte completo. Un texto a medio escribir todavía no se ha guardado. Las copias pendientes se cifran con AES-GCM en IndexedDB. La lista muestra fecha, código local y estado. La consulta detallada comprueba la sesión y descifra el contenido de esa cuenta. Los archivos estáticos de la captura usan una caché propia limitada a la ruta de gestión de Sala. No se guardan en ella las respuestas de la API ni expedientes de Central.
- Para reabrir el formulario sin red usa la misma pestaña preparada con la sesión vigente. Si cierras el navegador, la cola cifrada permanece en ese perfil de navegador hasta que vuelvas a iniciar sesión con la misma cuenta. No hay transmisión con el navegador cerrado. Al recuperar la conexión con la página de campo activa se intenta la entrega. También se revisa la cola cada 15 segundos. La red del navegador puede estar disponible aunque el servidor no responda.
- Cada reporte tiene un UUID que se conserva durante los reintentos. La API comprueba el titular, el perfil y el territorio y reutiliza la reserva transaccional de SS-1. Un corte después del registro en el servidor permite recuperar el mismo código. Los rechazos permanentes quedan para revisión manual. Una fila con error no bloquea las siguientes. La baja de permisos impide la recepción aunque el equipo haya guardado el reporte antes de conocer el cambio.
- Guarda los pendientes en un equipo protegido. El navegador conserva también metadatos locales de la cola para identificar cada registro. El cifrado depende de la seguridad de la sesión del navegador, la identidad de la cuenta y la clave privada de la instalación. Sincroniza antes de cambiar el nombre de usuario, rotar la clave del servidor, cambiar de instalación o limpiar los datos del sitio. Una ventana privada, el borrado de datos, la falta de espacio o la pérdida del dispositivo pueden impedir la recuperación. La copia de PostgreSQL no incluye pendientes del navegador.
- Si la sesión vence, vuelve a entrar con la misma cuenta. Revisa el motivo de rechazo antes de reintentar. Ante un dato inválido consulta la copia con **Revisar** y corrige el reporte mediante una nueva captura una vez descartada la recepción anterior. **Quitar** elimina solo la copia local, tras confirmación. No lo uses si aún falta recuperar información.

## Coincidencias y medición

Al consultar un hallazgo pendiente, Sala y el gestor de Central pueden revisar hasta diez coincidencias, ordenadas por similitud y cercanía temporal. El servidor compara el mismo territorio y tipo, con una separación máxima de 48 horas entre las observaciones. Excluye descartados y registros ya vinculados al mismo caso. No compara fotos ni coordenadas. El reportante carece de acceso a la búsqueda de terceros.

Los porcentajes expresan el tamaño de la intersección de palabras dividido por el de su unión después de normalizar tildes, mayúsculas y palabras frecuentes. Se exige 50 % en lugar, 40 % en descripción y una media mínima de 70 %. Se excluyen referencias con números distintos. Estos umbrales de ensayo requieren calibración con ejemplos autorizados. Pueden quedar coincidencias sin detectar o aparecer reportes de hechos diferentes. Solo Sala toma la decisión de vincular. La detección nunca borra ni combina evidencias.

El tablero ejecutivo de Central compara el período seleccionado, incluido el día en curso en Venezuela, con el período anterior de la misma duración. Usa las definiciones de [SS-4](ss-4.md) para resoluciones, primera atención, cumplimiento y reincidencia. Un guion indica ausencia de denominador. Los pendientes de [SS-6](ss-6.md) reflejan la situación actual de los territorios seleccionados con independencia del período. La actualización se activa con cambios recibidos por el tablero y una consulta periódica de respaldo cada 30 segundos.

## API

| Ruta | Uso |
| --- | --- |
| GET `/api/ss/campo` | Material de cifrado por cuenta. Solo para reportante, con respuesta privada sin caché |
| POST `/api/ss/campo/{uid}/hallazgos` | Recepción idempotente de una captura de esa cuenta |
| GET `/api/ss/hallazgos/{id}/coincidencias` | Revisión del operador o supervisor |
| GET `/api/central/ss/hallazgos/{id}/coincidencias` | Consulta territorial de Central |
| GET `/api/central/ss/gerencia` | Indicadores con filtros dias y territorio_id |

La validación usa PostgreSQL independiente y servicios de mensajes simulados. No se habilitan envíos reales ni se modifican datos de producción.
