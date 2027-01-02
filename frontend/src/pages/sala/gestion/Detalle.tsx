import Coincidencias from './Coincidencias';
import { Campos, Valores } from './Formatos';
import { useState } from 'react';
import { Clock3, MapPin } from 'lucide-react';
import {
  useSala,
  useEnviar,
  fecha,
  corto,
  nombre,
  nombres,
  prioridad,
  type Expediente,
  type Hallazgo,
  type Panel,
  type Ciclo,
} from '../../../services/gestionSala';
import { Carga, Estado, Guardar, Cronologia, Limite, type Props } from './Comun';
import { Galeria, Adjuntar } from './Fotos';

type Detalle = Props & { id: string };
function Datos({ h }: { h: Hallazgo }) {
  return (
    <article className="reporte">
      <small>
        {corto(h.id)} · Recibido {fecha(h.recibido)}
      </small>
      <p>{h.relato}</p>
      <div className="linea">
        <MapPin />
        {h.ubicacion}
      </div>
      {h.latitud != null && (
        <small>
          GPS · {h.latitud}, {h.longitud}
          {h.precision_m != null && ' ± ' + Math.ceil(h.precision_m) + ' m'}
        </small>
      )}
      <small>Observado el {fecha(h.observado)}</small>
      <Galeria datos={h} />
    </article>
  );
}

function Clasificar({ h, ir, user, cat }: Props & { h: Hallazgo }) {
  const envio = useEnviar(ir);
  const [accion, elegir] = useState('abrir');
  const [seleccion, comparar] = useState('');
  const [pagina, paginar] = useState(0);
  const casos = useSala<Panel>(
    accion === 'vincular'
      ? 'bandeja?territorio_id=' + h.territorio_id + '&estado=abiertos&limite=50&offset=' + pagina * 50
      : '',
  );
  const candidatos = casos.data?.casos?.filter((c) => c.estado !== 'resuelto') ?? [];
  const destino = candidatos.find((c) => c.id === seleccion);
  return (
    <form
      className="caja"
      onSubmit={(e) => {
        e.preventDefault();
        const datos = Object.fromEntries(new FormData(e.currentTarget));
        if (accion === 'abrir')
          void envio.enviar('casos', { hallazgo_id: h.id, titulo: datos.titulo }, 'caso');
        if (accion === 'descartar')
          void envio.enviar('hallazgos/' + h.id + '/descartar', { motivo: datos.motivo }, 'hallazgo');
        if (accion === 'vincular') {
          const caso = candidatos.find((c) => c.id === datos.caso);
          if (caso)
            void envio.enviar(
              'casos/' + caso.id + '/acciones',
              { accion, revision: caso.revision, hallazgo_id: h.id, motivo: datos.motivo },
              'caso',
            );
        }
      }}
    >
      <h2>Clasificar hallazgo</h2>
      <fieldset disabled={envio.ocupado}>
        <label>
          Decisión
          <select value={accion} onChange={(e) => elegir(e.target.value)}>
            <option value="abrir">Abrir un caso</option>
            <option value="vincular">Vincular a un caso existente</option>
            {user.rol === 'SUPERVISOR_SS' && <option value="descartar">Descartar con motivo</option>}
          </select>
        </label>
        {accion === 'abrir' ? (
          <label>
            Título del caso
            <input name="titulo" defaultValue={h.relato.slice(0, 150)} maxLength={150} required />
          </label>
        ) : (
          <>
            {accion === 'vincular' && (
              <>
                {casos.error ? (
                  <p role="alert">No se pudo consultar la lista de casos.</p>
                ) : (
                  <label>
                    Caso del mismo territorio
                    <select
                      name="caso"
                      required
                      value={destino?.id ?? ''}
                      onChange={(e) => comparar(e.target.value)}
                    >
                      <option value="" disabled>
                        Selecciona un caso
                      </option>
                      {candidatos.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.codigo} · {c.titulo}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {destino && (
                  <article className="reporte">
                    <b>
                      {destino.codigo} · {destino.titulo}
                    </b>
                    <p>
                      {nombre(cat.tipos, destino.tipo_id)} · {nombres[destino.prioridad]} ·{' '}
                      {nombres[destino.estado]}
                    </p>
                    <small>Inicio del ciclo · {fecha(destino.inicio)}</small>
                  </article>
                )}
                {!casos.isLoading && !candidatos.length && <p>Sin casos compatibles en esta página.</p>}
                {(pagina > 0 || casos.data?.hay_mas) && (
                  <div className="linea">
                    <button type="button" disabled={!pagina} onClick={() => paginar(pagina - 1)}>
                      Anterior
                    </button>
                    <button type="button" disabled={!casos.data?.hay_mas} onClick={() => paginar(pagina + 1)}>
                      Siguiente
                    </button>
                  </div>
                )}
              </>
            )}
            <Motivo />
          </>
        )}
      </fieldset>
      <Guardar
        envio={envio}
        titulo={
          accion === 'abrir'
            ? 'Abrir caso'
            : accion === 'vincular'
              ? 'Confirmar vínculo'
              : 'Descartar hallazgo'
        }
        bloqueado={accion === 'vincular' && !candidatos.length}
      />
    </form>
  );
}

export function Reporte(props: Detalle) {
  const { cat, user, id, ir } = props;
  const q = useSala<Hallazgo>('hallazgos/' + id);
  const h = q.data;
  if (!h || q.error) return <Carga error={q.error} reintentar={q.refetch} />;
  const campo = user.rol === 'REPORTANTE_SS';
  return (
    <>
      <div className="nivel">Hallazgo · {corto(id)}</div>
      <h1>
        {nombre(cat.tipos, h.tipo_id)} · {nombre(cat.territorios, h.territorio_id)}
      </h1>
      <div className="linea">
        <Estado valor={h.estado} />
        <Estado valor={h.prioridad} />
        {!campo && <Limite hora={h.limite_atencion} />}
      </div>
      <div className="division">
        <div>
          <section className="caja">
            <h2>Reporte de campo</h2>
            <Datos h={h} />
          </section>
          {!campo && h.estado === 'pendiente' && (
            <Coincidencias id={h.id} abrir={(caso, id) => ir(caso ? 'caso' : 'hallazgo', id)} />
          )}
          {h.historial && <Cronologia lista={[...h.historial].reverse()} />}
        </div>
        {campo ? (
          <section className="caja">
            <h2>Seguimiento</h2>
            <p>
              Conserva el código {corto(h.id)}. En Mis reportes puedes consultar el estado de este hallazgo.
            </p>
            <button onClick={() => ir('bandeja')}>Mis reportes</button>
          </section>
        ) : h.estado === 'pendiente' ? (
          <Clasificar {...props} h={h} />
        ) : h.caso_id ? (
          <button className="principal" onClick={() => ir('caso', h.caso_id)}>
            Ver expediente
          </button>
        ) : null}
      </div>
    </>
  );
}

function Motivo() {
  return (
    <label>
      Motivo
      <textarea required name="motivo" maxLength={500} placeholder="Justifica la decisión" />
    </label>
  );
}

const acciones: Record<string, string> = {
  verificar: 'Iniciar verificación',
  asignar: 'Asignar responsable',
  aceptar: 'Aceptar atención',
  resolver: 'Marcar como resuelto',
  cerrar: 'Validar y cerrar',
  devolver: 'Devolver a atención',
  reabrir: 'Reabrir caso',
  desvincular: 'Desvincular hallazgo',
};

export function opciones(c: Expediente, supervisor: boolean, uid: number) {
  const pendientes: string[] = [];
  const activo = c.asignaciones.find((a) => !a.fin);
  if (c.estado === 'reportado') pendientes.push('verificar');
  if (supervisor) {
    if (['en_verificacion', 'en_atencion'].includes(c.estado)) pendientes.push('asignar');
    if (c.estado === 'resuelto') pendientes.push('cerrar', 'devolver');
    if (c.estado === 'cerrado') pendientes.push('reabrir');
    if (c.hallazgos.length > 1 && !['cerrado', 'resuelto'].includes(c.estado)) pendientes.push('desvincular');
  } else if (activo?.responsable_id === uid) {
    if (c.estado === 'en_verificacion') pendientes.push('aceptar');
    if (c.estado === 'en_atencion') pendientes.push('resolver');
  }
  return pendientes;
}

function Acciones({ c, user, ir }: Props & { c: Expediente }) {
  const opcionesCaso = opciones(c, user.rol === 'SUPERVISOR_SS', user.id);
  const [accion, elegir] = useState(opcionesCaso[0]);
  const [fotos, setFotos] = useState<string[]>([]);
  const [procesando, procesar] = useState(false);
  const equipo = useSala<{ id: number; nombre_completo: string }[]>(
    accion === 'asignar' ? 'responsables?territorio_id=' + c.territorio_id : '',
  );
  const envio = useEnviar(ir);
  const asignado = c.asignaciones.some((a) => !a.fin);
  const titulo = (a: string) => (a === 'asignar' && asignado ? 'Reasignar responsable' : acciones[a]);
  if (!opcionesCaso.length)
    return (
      <section className="caja">
        <h2>Seguimiento</h2>
        <p>
          {c.estado === 'cerrado'
            ? 'El supervisor validó el cierre.'
            : c.estado === 'resuelto'
              ? 'Esperando validación del supervisor.'
              : asignado
                ? 'La intervención corresponde al operador asignado.'
                : 'Pendiente de asignación por el supervisor.'}
        </p>
      </section>
    );
  return (
    <form
      className="caja"
      onSubmit={(e) => {
        e.preventDefault();
        if (procesando) return;
        const valores = Object.fromEntries(new FormData(e.currentTarget));
        const adicionales: Record<string, string> = {};
        if (accion === 'resolver')
          for (const k in valores)
            if (k.startsWith('extra_')) {
              adicionales[k.slice(6)] = String(valores[k]);
              delete valores[k];
            }
        void envio.enviar(
          'casos/' + c.id + '/acciones',
          {
            accion,
            revision: c.revision,
            ...valores,
            ...(accion === 'resolver' ? { fotos, version_id: c.formato?.id, adicionales } : {}),
          },
          'caso',
        );
      }}
    >
      <h2>Gestión del caso</h2>
      <fieldset disabled={envio.ocupado}>
        {opcionesCaso.length > 1 && (
          <label>
            Acción
            <select value={accion} onChange={(e) => elegir(e.target.value)}>
              {opcionesCaso.map((a) => (
                <option value={a} key={a}>
                  {titulo(a)}
                </option>
              ))}
            </select>
          </label>
        )}
        {accion === 'asignar' && (
          <>
            <label>
              Prioridad confirmada
              <select name="prioridad" defaultValue={c.prioridad}>
                {prioridad.map((p) => (
                  <option key={p} value={p}>
                    {nombres[p]}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Responsable
              <select name="responsable_id" required defaultValue="">
                <option disabled value="">
                  Selecciona un operador
                </option>
                {equipo.data?.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.nombre_completo}
                  </option>
                ))}
              </select>
            </label>
            {equipo.error ? (
              <p role="alert">No se pudo consultar el equipo.</p>
            ) : (
              equipo.data?.length === 0 && <p>Sin operadores habilitados para este territorio.</p>
            )}
          </>
        )}
        {accion === 'desvincular' && (
          <label>
            Hallazgo a separar
            <select name="hallazgo_id" defaultValue="" required>
              <option value="" disabled>
                Selecciona el reporte
              </option>
              {c.hallazgos.map((h) => (
                <option key={h.id} value={h.id}>
                  {corto(h.id)} · {h.relato.slice(0, 65)}
                </option>
              ))}
            </select>
          </label>
        )}
        {accion === 'resolver' ? (
          <>
            <p>Formato de intervención · v{c.formato?.numero ?? 1}</p>
            <label>
              Actuación
              <textarea required name="actuacion" maxLength={500} />
            </label>
            <label>
              Resultado
              <input required name="resultado" maxLength={500} />
            </label>
            <label>
              Observaciones
              <textarea required name="observaciones" maxLength={500} />
            </label>
            <Campos campos={c.formato?.campos ?? []} />
            {c.formato?.foto && <p>Este formato requiere una fotografía.</p>}
            <Adjuntar fotos={fotos} cambiar={setFotos} procesando={procesar} />
          </>
        ) : accion === 'verificar' ? (
          <p>Comprueba la ubicación y los reportes asociados antes de solicitar la asignación.</p>
        ) : accion === 'aceptar' ? (
          <p>Al aceptar quedará registrada la hora de atención.</p>
        ) : (
          <Motivo />
        )}
      </fieldset>
      <Guardar
        envio={envio}
        titulo={titulo(accion)}
        bloqueado={
          procesando ||
          (accion === 'resolver' && !!c.formato?.foto && !fotos.length) ||
          (accion === 'asignar' && !equipo.data?.length)
        }
      />
    </form>
  );
}

function Tiempos({ c }: { c: Ciclo }) {
  const demora = (t?: string) =>
    t ? Math.max(0, Math.round((Date.parse(t) - Date.parse(c.inicio)) / 60000)) + ' min' : 'Pendiente';
  return (
    <section className="caja">
      <h2>
        <Clock3 /> Tiempos · Ciclo {c.numero}
      </h2>
      <dl>
        <dt>Inicio</dt>
        <dd>{fecha(c.inicio)}</dd>
        <dt>Primera atención</dt>
        <dd>{demora(c.primera_atencion)}</dd>
        <dt>Resolución</dt>
        <dd>{demora(c.resolucion)}</dd>
        <dt>Cierre</dt>
        <dd>{demora(c.cierre)}</dd>
      </dl>
      {!c.resolucion && <Limite hora={c.primera_atencion ? c.limite_resolucion : c.limite_atencion} />}
    </section>
  );
}

export function CasoDetalle(props: Detalle) {
  const { id, cat } = props;
  const q = useSala<Expediente>('casos/' + id);
  const c = q.data;
  if (!c || q.error) return <Carga error={q.error} reintentar={q.refetch} />;
  const responsable = c.asignaciones.find((a) => !a.fin);
  return (
    <>
      <div className="nivel">Expediente · {c.codigo}</div>
      <h1>{c.titulo}</h1>
      <div className="linea">
        <Estado valor={c.estado} />
        <Estado valor={c.prioridad} />
        <span>
          {nombre(cat.territorios, c.territorio_id)} · {nombre(cat.tipos, c.tipo_id)} ·{' '}
          {responsable
            ? c.nombres[responsable.responsable_id]
            : c.estado === 'cerrado'
              ? 'Finalizado'
              : 'Sin asignar'}
        </span>
      </div>
      <div className="division expediente">
        <div>
          <section className="caja">
            <h2>Hallazgos · {c.hallazgos.length}</h2>
            {c.hallazgos.map((h) => (
              <Datos key={h.id} h={h} />
            ))}
          </section>
          {!!c.respuestas.length && (
            <section className="caja">
              <h2>Respuestas de intervención</h2>
              {[...c.respuestas].reverse().map((r) => (
                <article key={r.id} className="reporte">
                  <small>
                    {fecha(r.fecha)} · {c.nombres[r.autor_id]} · Ciclo{' '}
                    {c.ciclos.find((x) => x.id === r.ciclo_id)?.numero} · Formato v{r.version}
                  </small>
                  <p>
                    <b>Actuación</b> · {r.contenido.actuacion}
                  </p>
                  <p>
                    <b>Resultado</b> · {r.contenido.resultado}
                  </p>
                  <p>
                    <b>Observaciones</b> · {r.contenido.observaciones}
                  </p>
                  <Valores respuesta={r} />
                  <Galeria datos={r} />
                </article>
              ))}
            </section>
          )}
          <Cronologia lista={[...c.historial].reverse()} personas={c.nombres} />
        </div>
        <aside>
          <Acciones key={c.revision} {...props} c={c} />
          {[...c.ciclos].reverse().map((x) => (
            <Tiempos key={x.id} c={x} />
          ))}
        </aside>
      </div>
    </>
  );
}
