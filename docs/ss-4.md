# SS-4 · Formatos, análisis, informes y avisos de Sala

Esta fase amplía [la operación de Sala](ss-2.md) y [el tablero de Central](ss-3.md). Usa las tablas disponibles en `0007_fotos_ss` y añade ReportLab a las dependencias del backend. No requiere migrar el esquema de SS-3 ni cambiar el monitoreo de DPP.

## Accesos

En **Central → Usuarios**, ADMIN elige una cuenta y abre **Permisos de Sala**. Primero concede operación o monitoreo. Después elige los permisos adicionales, uno por territorio, con vigencia y motivo.

| Perfil | Operaciones |
| --- | --- |
| Reportante | Enviar hallazgos y consultar los propios. Puede confirmar o ignorar sugerencias locales de tipo y prioridad. |
| Operador | Consultar avisos propios y completar la versión de intervención del caso asignado. |
| Supervisor | Consultar avisos, análisis y comparaciones. Para diseñar y publicar requiere **Publicar formatos**. |
| Gestor central | Consultar avisos, análisis, resultados y versiones históricas dentro del alcance autorizado. |
| ADMIN | Administrar accesos. El perfil administrativo por sí solo no permite consultar expedientes. |

**Exportar informes** es independiente para supervisor y gestor. Si el filtro incluye varios territorios, todos deben contar con permiso. El mapa incluye solo las ubicaciones de territorios con **Consultar GPS**. El acceso a fotografías y el escalamiento manual conservan sus permisos de SS-3. Los nuevos permisos no se conceden automáticamente a cuentas existentes.

## Diseñar y utilizar un formato

1. Como supervisor, en la bandeja pulsa **Formatos**, elige territorio y tipo. La versión inicial contiene actuación, resultado y observaciones.
2. Añade hasta 25 campos de texto, número, fecha, lista o sí/no. Elige obligatoriedad, límites numéricos, alternativas de lista y, cuando corresponda, fotografía obligatoria. Ordena con las flechas y verifica la vista previa.
3. Escribe el motivo y publica. Solo se aplica a las próximas respuestas del territorio y tipo indicados. Una versión con cero campos adicionales vuelve a los tres campos base sin borrar publicaciones previas.
4. El operador asignado acepta la atención y responde en el expediente. El servidor comprueba versión y valores, incluso para peticiones directas a la API. Si la plantilla cambió con el formulario abierto, recarga y revisa los campos antes de enviar.
5. Sala y Central muestran los valores con las etiquetas de su versión original. Cada publicación se registra en auditoría. Los números son consecutivos por tipo y pueden saltar para un territorio si se publicó en otro.

Las sugerencias de clasificación son reglas simples de palabras clave. Por ejemplo, «cable expuesto» sugiere riesgo eléctrico y prioridad crítica. Si el tipo existe en el catálogo puede aplicarse junto con la prioridad. La persona confirma la sugerencia y la supervisión conserva la decisión final.

## Análisis e informes

Se accede desde la bandeja del supervisor o el tablero de Sala en Central. Elige hasta 366 días, ambos extremos incluidos, en hora de Venezuela (UTC−4). Los accesos rápidos cubren hoy y los últimos 7, 30 o 90 días. El tablero de SS-3 sigue usando SSE. La vista analítica consulta cada 30 segundos mientras está visible. **Actualizar** hace una consulta inmediata.

| Medida | Cálculo |
| --- | --- |
| Hallazgos | Reportes recibidos en el intervalo, sin descartes. El mapa usa la misma selección y requiere ubicación y autorización GPS. |
| Casos | Casos creados en el intervalo. Vincular otro hallazgo no crea una incidencia adicional. |
| Resolución | Casos actualmente resueltos o cerrados sobre casos creados en el intervalo. |
| Reincidencia | Caso nuevo del mismo tipo y territorio en los 30 días siguientes a un cierre, incluso si este ocurrió antes del período seleccionado. Cada caso nuevo cuenta una vez. Es un criterio provisional de análisis. |
| Reaperturas | Ciclos posteriores al primero en los casos seleccionados. Se distinguen de los casos nuevos. |
| Atención media | Promedio entre el inicio y la primera aceptación humana de cada ciclo atendido. |
| En plazo | Proporción de ciclos atendidos cuya primera aceptación ocurrió dentro del plazo. El guion indica ausencia de denominador. |

El filtro por último responsable considera la asignación más reciente del caso, incluso si ya finalizó. Al elegir una persona solo se cuentan los hallazgos asociados a sus casos seleccionados. Los estados y responsables son los actuales al consultar. La serie diaria representa entradas y creación de casos.

El mapa agrupa por territorio y celdas de 0,05° de latitud y longitud. Los puntos representan centros de celdas. La representación es orientativa. La cartografía simplificada se sirve localmente desde `tierra.json`, derivada de [Natural Earth, países a escala 1:50 M](https://www.naturalearthdata.com/downloads/50m-cultural-vectors/50m-admin-0-countries-2/), de dominio público. El navegador no envía coordenadas a un servicio de mapas.

Los archivos PDF y Excel incluyen selección, comparaciones, estados, composición, códigos de caso y tendencia. Se excluyen relatos, fotos, coordenadas y nombres personales. Cada descarga registra actor, filtros y alcance de la consulta. Los textos de Excel se guardan como cadenas. Los documentos descargados deben mantenerse en un lugar protegido.

## Avisos y escalamiento

Los avisos internos existentes por reporte, asignación, cambio de estado y solicitud de Central se consultan en **Avisos**. El buzón se actualiza cada 10 segundos mientras la vista está activa. Permite abrir el registro, marcar avisos propios como leídos y consultar los anteriores. Los avisos de prioridad crítica y vencimientos se destacan.

En PostgreSQL el proceso periódico de la API revisa plazos cada 15 segundos con bloqueo transaccional para coordinar instancias. Se puede deshabilitar mediante `SS_VIGILAR_PLAZOS=false`. Un reporte pendiente fuera de plazo, una primera atención vencida y una resolución vencida generan avisos diferenciados para supervisores y gestores con acceso vigente al territorio. El identificador del hito, el destinatario y el canal evitan duplicados. El registro de entrega conserva fecha e intento. La lectura deja acuse. Ninguno de estos avisos reasigna ni cierra casos.

Los avisos son internos. No se activan proveedores de WhatsApp o correo ni entregas programadas externas. Antes de habilitar comunicaciones reales se necesitan destinatarios autorizados, credenciales, plantillas y pruebas con el proveedor.

## API y comprobaciones

- Bajo `/api/ss` y `/api/central/ss` están disponibles `GET /analisis`, `GET /informe/pdf`, `GET /informe/xlsx`, `GET /avisos` y `POST /avisos/{id}/leer`. El período usa desde y hasta. Los filtros opcionales son territorio_id, tipo_id, prioridad y responsable_id.
- Sala usa `GET` y `POST /api/ss/formatos/{territorio_id}/{tipo_id}`. La publicación requiere el identificador de la versión anterior. Al resolver, se envían version_id y adicionales junto con los campos iniciales. Se mantiene la compatibilidad con respuestas de la versión inicial.
- El paquete SISCAP_SS4_Linux incluye datos sintéticos en un proyecto separado. Las verificaciones de desarrollo usan PostgreSQL temporal y pruebas de interfaz. Falta validar carga, volumen, política de conservación y comunicaciones en la infraestructura destinataria antes de plantear producción.
