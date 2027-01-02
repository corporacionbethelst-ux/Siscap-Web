# SS-2 · Operación de Sala Situacional

El acceso directo para los perfiles operativos es `/dept/sala-situacional/gestion`. El observador mantiene su consulta de DPP en `/dept/sala-situacional`. Las cuentas de Sala requieren una concesión vigente en cada territorio. La cuenta ADMIN configura accesos desde Central.

## Preparar un ensayo

El paquete SISCAP_SS2_Linux ya incluye el esquema, los ejemplos y los permisos. En una instalación de desarrollo separada, usar una base de ensayo vacía, el backend con las dependencias actualizadas y Alembic en `0007_fotos_ss`. No reutilizar las variables, el volumen ni el respaldo de la instancia activa.

1. En **Central → Usuarios** crear una cuenta por perfil. En la ficha abrir **Permisos de Sala**. Crear al menos un territorio y un tipo de hallazgo.
2. Conceder **Operación en Sala** a reportante, operador y supervisor en el mismo territorio. Indicar motivo y, si procede, vencimiento. El acceso a fotos ajenas y GPS preciso se concede por separado a los perfiles habilitados.
3. Otorgar **Supervisar desde Central** al gestor en cada territorio que debe cubrir. Revisar la lista de territorios sin monitoreo. El permiso de escalamiento se asigna por separado. Tras cambiar accesos, iniciar una sesión nueva con la cuenta afectada.

## Prueba de aceptación

| Perfil | Pasos | Resultado esperado |
| --- | --- | --- |
| Reportante | En **Nuevo hallazgo** indicar territorio, tipo, prioridad, hora, descripción y referencia del lugar. Adjuntar una foto ficticia. Registrar. | Código H- en **Mis reportes**. No tiene acceso al expediente del equipo. |
| Operador | En **Bandeja de atención** buscar el texto, abrir el hallazgo, pulsar **Abrir caso** y **Iniciar verificación**. | Caso con código propio. La primera atención sigue pendiente. |
| Supervisor | Abrir el caso, confirmar prioridad, elegir operador y escribir el motivo. Pulsar **Asignar responsable**. | El caso aparece al operador con **Solo mis asignaciones**. |
| Operador asignado | **Aceptar atención**, documentar actuación, resultado y observaciones. Adjuntar foto opcional y pulsar **Marcar como resuelto**. | Queda pendiente de validación. Se conservan las horas y la respuesta. |
| Supervisor | Revisar el expediente. Devolver para corregir o **Validar y cerrar** con motivo. Probar **Reabrir caso**. | La reapertura genera otro ciclo y requiere nueva asignación. Se conserva el historial anterior. |

Para probar duplicados, registrar otro hallazgo del mismo territorio. Comparar título, tipo, prioridad, estado y fecha de inicio antes de vincularlo a un caso abierto compatible. Solo el supervisor puede descartar o separar con motivo. Se debe conservar al menos un hallazgo en el caso.

La bandeja consulta cada ocho segundos mientras está visible. Los filtros se aplican en el servidor. Antigüedad usa la fecha de recepción del hallazgo o de creación del caso. Los plazos de atención siguen el reloj del ciclo. Seleccionar territorio para filtrar por responsable como supervisor. Actualizar el expediente después de una intervención de otra cuenta. Si hay conflicto de revisión, recargar y verificar los cambios antes de decidir.

## Fotos y ubicación

- La referencia manual es obligatoria. El GPS es voluntario y requiere autorización del navegador y HTTPS o localhost. Para pruebas sin datos personales basta una referencia ficticia.
- Hasta tres fotos por hallazgo y tres por respuesta. JPEG, PNG o WebP de hasta 15 MB cada una en el navegador. La interfaz reduce las fotos a 1600 píxeles en su lado mayor y a un máximo de dos millones de caracteres base64 por archivo. El servidor valida el contenido y guarda una copia JPEG sin metadatos. La huella corresponde a la copia almacenada. No se conserva el archivo original.
- La descarga exige sesión, territorio y autoría o permiso específico. La API verifica la huella, registra la lectura y prohíbe almacenar la respuesta en caché. Los bytes se respaldan con PostgreSQL. Definir retención, protección de respaldos y custodia antes de usar pruebas reales.
- Ante una interrupción, mantener el formulario abierto y reintentar el mismo envío. Solo el código devuelto por el servidor confirma el alta. No se guarda un borrador persistente al cerrar el navegador.

## Integración y límites

El [backend de SS-1](ss-1.md) mantiene el panel y el flujo en vivo de Central. Esta fase añade los permisos en el directorio y la consulta autorizada de fotos en `GET /api/ss/evidencias/{id}` y `GET /api/central/ss/evidencias/{id}`. El tablero específico de Central está documentado en [SS-3](ss-3.md). El piloto usa el formato inicial versionado y los plazos de ensayo de [SS-0](ss-0/README.md). No se activan mensajería externa, exportaciones ni publicación de nuevos formatos.
