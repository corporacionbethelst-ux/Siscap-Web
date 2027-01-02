# SS-9 · Relevo de guardia de Sala Situacional

Dos supervisores del mismo territorio registran la entrega y la recepción. Central puede monitorear el relevo, consultar el parte de cada momento y abrir los expedientes. Se mantienen los permisos de consulta de fotos y coordenadas. El relevo no abre ni cierra turnos de DPP y tampoco reasigna casos, modifica su estado, reinicia sus plazos ni responde solicitudes de Central.

## Prueba en Linux desde cero

1. Necesitas Linux x86_64, Docker local, Compose v2 y OpenSSL. Extrae **SISCAP_SS9_Linux.zip** en una carpeta nueva. Dentro de **SISCAP_SS9_Linux**, junto a `iniciar.sh`, haz clic derecho en un espacio vacío y selecciona **Abrir en terminal**.
2. Ejecuta `bash iniciar.sh`. Espera el mensaje «Pruebas de Sala disponibles». La primera vez Docker puede descargar las imágenes base. El paquete usa un proyecto independiente y una base nueva. Si el puerto 15184 está ocupado, conserva el servicio que ya lo utiliza.
3. Abre [el inicio de sesión de prueba](http://localhost:15184/login). Comprueba la banda **Pruebas**. La clave común es `Ficticio_Sala239`. Usa solamente datos ficticios. Los proveedores de correo y WhatsApp están simulados.
4. En una ventana normal entra como **gestor**. En Central abre **Sala Situacional → Relevo de guardia**. En la primera ejecución no habrá partes. Mantén esta ventana abierta.
5. En una ventana privada independiente entra en la misma dirección como **jefess**. Abre **Relevo de guardia**, selecciona **Sector Norte** y pulsa **Preparar parte**. Comprueba el hallazgo crítico con plazo vencido y el caso abierto. Escribe «Priorizar el cable expuesto. Verificar el acceso lateral y avisar a Central». Marca **Revisé el parte y las alertas** y pulsa **Entregar guardia**.
6. Comprueba que el supervisor saliente no puede recibir su propia entrega. En la ventana de Central debe aparecer **Por recibir**. Pulsa **Ver parte**. Central no puede confirmar la recepción.
7. Para simular una novedad, sal de la cuenta privada e ingresa como **campo**. En **Nuevo hallazgo** elige **Sector Norte**, **Control perimetral** y prioridad **Alta**. Escribe «Falla de iluminación en acceso a patio» y «Patio de prueba 9». Pulsa **Registrar hallazgo** y espera el código del servidor antes de salir.
8. Usa la ventana privada para entrar como **jefess2**. Abre **Relevo de guardia → Revisar y recibir**. Compara **Consultar parte original** con la situación actual. El reporte adicional aparece como **Nuevo**. Escribe una observación si lo deseas. Marca la casilla y pulsa **Confirmar recepción**. Si hubo otro cambio, vuelve a revisar el parte y confirma de nuevo.
9. Vuelve a Central y comprueba ambas personas, fechas y observaciones. En **Historial** selecciona **Recibidos**. Abre el parte y una ficha. Los botones de los expedientes muestran la información vigente del caso o hallazgo. Regresa al historial para consultar el registro del relevo.
10. Cierra las ventanas y deja Docker funcionando. En la terminal del paquete ejecuta `bash verificar_copia.sh`. Se restaura la base del ensayo en memoria, en un contenedor temporal sin red. Se comparan los partes, las recepciones, el historial y los conteos. Tras un primer ciclo completo deben aparecer **Relevos|1**, **Recepciones|1** y **Errores|0**. La comprobación no genera un respaldo permanente.
11. Ejecuta `bash detener.sh` y usa `bash iniciar.sh` en la misma carpeta para retomar el ensayo. Conserva el archivo oculto `.ss9.env` generado en el primer arranque. Distribuye únicamente el ZIP original.

Dos pestañas del mismo perfil comparten sesión. Usa una ventana normal y otra privada, o dos navegadores. También puedes hacer la prueba cerrando sesión entre cuentas. Los usuarios **salaop**, **campo** y **adminss** carecen de acceso al relevo. La cuenta **gestor2** permite probar un segundo monitor.

## Reglas y límites

- Se requiere SUPERVISOR_SS con gestión vigente en el territorio para entregar y recibir. El entrante debe ser otra cuenta autorizada. Puede recibir cualquiera de los demás supervisores habilitados para esa zona. Es necesario disponer de dos cuentas distintas. La aplicación admite un solo relevo sin recepción por territorio, incluso con dos envíos concurrentes. No hay cancelación ni edición de partes.
- GESTOR_CENTRAL con monitoreo puede consultar los territorios que tiene autorizados. El contador del menú abarca todos esos territorios. La ventana permite filtrar el historial por territorio y estado, con diez entregas por página. Los relevos pendientes aparecen primero. Los cambios de entrega y recepción llegan por el canal de Sala. La ventana activa también consulta cada cinco segundos.
- El parte incluye todos los hallazgos pendientes y los casos aún sin cerrar, incluso resueltos pendientes de validación. Un hallazgo vinculado cuenta a través del caso. Se destaca primero la prioridad crítica. Los vencimientos usan el siguiente plazo de verificación, primera atención o resolución. Las solicitudes incluyen las que esperan acuse o respuesta. La columna «sin acuse» es un subconjunto. Las alertas son visuales y conservan las reglas de aviso de Sala.
- El servidor registra tiempos en UTC y la interfaz muestra la hora de Venezuela. Genera cada corte en una única consulta. La versión cambia al variar elementos, revisiones, solicitudes o vencimientos. La confirmación de una versión anterior devuelve 409. Un reintento con la misma clave y contenido recupera el resultado registrado. Se excluyen fotos, coordenadas y relatos del resumen. Evita incluir datos personales en los comentarios.
- Durante la espera se compara el parte original con la situación actual. Al recibir se conserva la segunda lista. Los elementos agregados, actualizados o que salieron de pendientes se distinguen en la comparación. Esto refleja las diferencias entre los dos momentos. Consulta el historial de cada expediente para conocer los pasos intermedios. Los nombres se consultan en el directorio por el identificador del usuario registrado.
- El piloto requiere conexión y recepción del reporte por el servidor. Los pendientes sin sincronizar de SS-7 no entran en el parte. El volumen máximo de pendientes simultáneos y los tiempos en la red de destino siguen sin validarse con datos reales.

## Contrato técnico

| Método y ruta | Función |
| --- | --- |
| GET /api/ss/relevos | Historial con territorio_id, estado y offset |
| GET /api/ss/relevos/previa | Vista previa para territorio_id |
| POST /api/ss/relevos | Entrega con territorio_id, version, clave UUID y nota obligatoria de hasta 500 caracteres |
| GET /api/ss/relevos/{id} | Parte original y comparación |
| POST /api/ss/relevos/{id}/recibir | Recepción con version de la comparación, clave UUID y nota opcional |
| GET /api/central/ss/relevos | Historial de los territorios autorizados |
| GET /api/central/ss/relevos/{id} | Consulta del parte y su comparación |

La revisión PostgreSQL `0009_relevos_ss` agrega `ss_relevos` y reutiliza `ss_notificar`. Solo se permite completar una vez la recepción. Un disparador impide alterar los datos de la entrega o eliminar el registro. La auditoría registra SS_ENTREGAR_GUARDIA y SS_RECIBIR_GUARDIA dentro de la transacción, con identificadores de relevo, territorio y actor. Las consultas también quedan auditadas. La reversión se bloquea al existir partes. El paquete ejecuta la migración en su propia base de ensayo. No utilizar sus scripts en producción.
