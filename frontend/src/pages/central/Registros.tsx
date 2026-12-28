import { useState } from 'react';
import { Unlock, RefreshCw } from 'lucide-react';
import { api } from '../../services/api';
import { BASE, useDatos, type Activa, type Movimiento, type Evento } from '../../services/central';
import { Confirmar, Espera, Tabla, Paginas, fecha, texto, type Accion } from './comun';

type Props = { query: string; sigla: (i: number) => string };
const limite = 25;
export function Registros({ query, sigla, vista }: { vista: string } & Props) {
  const [pagina, cambiar] = useState(0);
  const [tope, fijar] = useState<number>();
  const movimientos = vista === 'movimientos';
  const auditoria = vista === 'auditoria';
  const url =
    BASE +
    (movimientos ? '/movimientos?' : '/eventos?') +
    query +
    '&limite=' +
    (limite + 1) +
    '&offset=' +
    pagina * limite +
    (auditoria ? '&auditoria=true' : '') +
    (tope ? '&hasta_id=' + tope : '');
  const lista = useDatos<(Evento | Movimiento)[]>(url);
  if (!lista.data) return <Espera error={lista.error} reintentar={lista.refetch} />;
  const filas = lista.data;
  const columnas = movimientos
    ? ['Fecha y hora', 'Área', 'Categoría', 'Movimiento', 'Detalle', 'Punto / zona', 'Turno']
    : ['Fecha y hora', 'Área', 'Acción', 'Usuario', 'Motivo y detalle', 'Turno'];
  return (
    <section className="bloque sin">
      <header>
        <h2>
          {movimientos
            ? 'Movimientos de todas las categorías'
            : auditoria
              ? 'Registro de auditoría'
              : 'Eventos de seguridad'}
        </h2>
        <button
          className="btn"
          onClick={() => {
            if (!pagina) void lista.refetch();
            fijar(undefined);
            cambiar(0);
          }}
        >
          <RefreshCw />
          Actualizar
        </button>
      </header>
      <Tabla columnas={columnas} vacio={!filas.length}>
        {filas.slice(0, limite).map((r) => (
          <tr key={['tipo' in r ? r.tipo : r.tipo_evento, r.departamento_id, r.id].join('-')}>
            <td>
              {fecha(r.fecha)}
              <small>{r.hora}</small>
            </td>
            <td>
              <b>{sigla(r.departamento_id)}</b>
            </td>
            {'tipo' in r ? (
              <>
                <td>{texto(r.tipo)}</td>
                <td>
                  <span className={'marca ' + (r.movimiento === 'SALIDA' ? 'salida' : '')}>
                    {texto(r.movimiento)}
                  </span>
                </td>
                <td>{r.detalle || '—'}</td>
                <td>
                  {r.punto_control}
                  <small>{r.zona}</small>
                </td>
              </>
            ) : (
              <>
                <td>
                  {texto(r.accion)}
                  <small>
                    {texto(r.tipo_evento)} · #{r.id}
                  </small>
                </td>
                <td>{r.usuario || '—'}</td>
                <td>
                  {r.razon || '—'}
                  {r.detalle && r.detalle !== '{}' && (
                    <details>
                      <summary>Ver detalle</summary>
                      <div>{r.detalle}</div>
                    </details>
                  )}
                </td>
              </>
            )}
            <td>{r.sesion_id ? '#' + r.sesion_id : '—'}</td>
          </tr>
        ))}
      </Tabla>
      <Paginas
        pagina={pagina}
        cambiar={(p) => {
          if (!movimientos && !tope) fijar(filas[0]?.id);
          cambiar(p);
        }}
        mas={filas.length > limite}
      />
    </section>
  );
}

export function Turnos({ query, sigla }: Props) {
  const [pagina, cambiar] = useState(0);
  const [seleccion, elegir] = useState<number[]>([]);
  const [accion, abrir] = useState<Accion>();
  const lista = useDatos<Activa[]>(
    BASE + '/sesiones?' + query + '&limite=' + (limite + 1) + '&offset=' + pagina * limite,
    true,
    15000,
  );
  if (!lista.data) return <Espera error={lista.error} reintentar={lista.refetch} />;
  const filas = lista.data.slice(0, limite);
  const elegidas = filas.filter((f) => seleccion.includes(f.id));
  const todas = !!filas.length && elegidas.length === filas.length;
  function liberar() {
    const sesiones = elegidas.map((t) => t.id);
    abrir({
      titulo: 'Liberar turnos',
      contexto:
        'Se cerrarán de forma forzada los turnos seleccionados. La operación quedará registrada por punto.',
      confirmar: 'Confirmar liberación',
      contenido: (
        <ul>
          {elegidas.map((t) => (
            <li key={t.id}>
              #{t.id} · {sigla(t.departamento_id)} · {t.punto_control} · {t.usuario_nombre}
            </li>
          ))}
        </ul>
      ),
      guardar: async (razon) => {
        try {
          await api.post(BASE + '/liberar', { sesiones, razon });
        } finally {
          void lista.refetch();
        }
      },
    });
  }
  return (
    <section className="bloque sin">
      <header>
        <h2>Turnos en curso</h2>
        <button disabled={!elegidas.length || lista.isError} className="btn" onClick={liberar}>
          <Unlock />
          Liberar seleccionados ({elegidas.length})
        </button>
      </header>
      {lista.isError && <Espera error={lista.error} reintentar={lista.refetch} />}
      <div className="tabla">
        <table>
          <thead>
            <tr>
              <th>
                <input
                  type="checkbox"
                  aria-label="Seleccionar página"
                  checked={todas}
                  disabled={!filas.length}
                  onChange={() => elegir(todas ? [] : filas.map((t) => t.id))}
                />
              </th>
              {['Turno', 'Departamento', 'Punto de control', 'Zona', 'Usuario', 'Apertura'].map((t) => (
                <th key={t}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {!filas.length && (
              <tr>
                <td colSpan={7} className="vacio">
                  No hay turnos activos en esta selección.
                </td>
              </tr>
            )}
            {filas.map((t) => (
              <tr key={t.id}>
                <td>
                  <input
                    type="checkbox"
                    aria-label={'Turno ' + t.id}
                    checked={seleccion.includes(t.id)}
                    onChange={(e) =>
                      elegir(e.target.checked ? [...seleccion, t.id] : seleccion.filter((i) => i !== t.id))
                    }
                  />
                </td>
                <td>
                  #{t.id} · {t.turno_codigo}
                </td>
                <td>
                  <b>{sigla(t.departamento_id)}</b>
                </td>
                <td>{t.punto_control}</td>
                <td>{t.zona || '—'}</td>
                <td>{t.usuario_nombre}</td>
                <td>
                  {fecha(t.hora_inicio)} · {t.hora_inicio.slice(11, 16)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Paginas
        pagina={pagina}
        cambiar={(p) => {
          elegir([]);
          cambiar(p);
        }}
        mas={lista.data.length > limite}
      />
      {accion && (
        <Confirmar
          accion={accion}
          cerrar={(ok) => {
            abrir(undefined);
            if (ok) elegir([]);
          }}
        />
      )}
    </section>
  );
}
