import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  AlarmClock,
  ArrowRight,
  Briefcase,
  ClipboardList,
  Plus,
  RotateCw,
  Search,
} from 'lucide-react';
import { useSala, nombre, nombres, prioridad, corto, fecha, type Panel } from '../../../services/gestionSala';
import { Carga, Cronologia, Estado, Limite, type Props } from './Comun';

const indicadores = [
  ['pendientes', 'Por verificar', ClipboardList],
  ['abiertos', 'Casos abiertos', Briefcase],
  ['criticos', 'Prioridad crítica', AlertTriangle],
  ['vencidos', 'Fuera de plazo', AlarmClock],
] as const;
const inicial = {
  territorio_id: '',
  tipo_id: '',
  prioridad: '',
  estado: '',
  asignados: '',
  responsable_id: '',
  horas: '',
};
export default function Bandeja({ ir, cat, user }: Props) {
  const campo = user.rol === 'REPORTANTE_SS';
  const [filtros, set] = useState(inicial);
  const [texto, buscar] = useState('');
  const [q, aplicar] = useState('');
  const [pag, pagina] = useState(0);
  useEffect(() => {
    const t = setTimeout(() => {
      aplicar(texto.trim());
      pagina(0);
    }, 300);
    return () => clearTimeout(t);
  }, [texto]);
  const cambiar = (nombre: string, valor: string) => {
    set({ ...filtros, [nombre]: valor, ...(nombre === 'territorio_id' ? { responsable_id: '' } : {}) });
    pagina(0);
  };
  const supervisor = user.rol === 'SUPERVISOR_SS';
  const equipo = useSala<{ id: number; nombre_completo: string }[]>(
    supervisor && filtros.territorio_id ? 'responsables?territorio_id=' + filtros.territorio_id : '',
  );
  const params = new URLSearchParams({ limite: '15', offset: String(pag * 15) });
  Object.entries({ ...filtros, buscar: q }).forEach(([k, v]) => {
    if (v) params.set(k, v);
  });
  const datos = useSala<Panel>('bandeja?' + params, 8000);
  const { data: p } = datos;
  return (
    <>
      <div className="linea separar">
        <div>
          <div className="nivel">Sala Situacional / {campo ? 'Campo' : 'Operación'}</div>
          <h1>{campo ? 'Mis reportes' : 'Bandeja de atención'}</h1>
          <p>
            {campo
              ? 'Consulta el estado de tus hallazgos.'
              : 'Revisa los reportes y coordina la respuesta de tu equipo.'}
          </p>
        </div>
        <button className="principal" onClick={() => ir('nuevo')}>
          <Plus />
          Nuevo hallazgo
        </button>
      </div>
      {!campo && (
        <div className="indicadores">
          {indicadores.map(([id, label, Icon]) => (
            <div className={'caja ' + id} key={id}>
              <div>
                <small>{label}</small>
                <strong>{datos.error ? '—' : (p?.totales?.[id] ?? '—')}</strong>
              </div>
              <Icon />
            </div>
          ))}
        </div>
      )}
      <section className="caja filtros">
        <div className="linea separar">
          <div className="buscar">
            <Search />
            <input
              aria-label="Buscar"
              type="search"
              value={texto}
              maxLength={80}
              placeholder="Buscar por texto o código"
              onChange={(e) => buscar(e.target.value)}
            />
          </div>
          <button
            className="link"
            onClick={() => {
              buscar('');
              aplicar('');
              set(inicial);
              pagina(0);
            }}
          >
            Limpiar filtros
          </button>
          <button onClick={() => datos.refetch()} disabled={datos.isFetching}>
            <RotateCw />
            Actualizar
          </button>
        </div>
        <div className="campos">
          <label>
            Territorio
            <select value={filtros.territorio_id} onChange={(e) => cambiar('territorio_id', e.target.value)}>
              <option value="">Todos</option>
              {cat.territorios.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.nombre}
                </option>
              ))}
            </select>
          </label>
          <label>
            Tipo
            <select value={filtros.tipo_id} onChange={(e) => cambiar('tipo_id', e.target.value)}>
              <option value="">Todos</option>
              {cat.tipos.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.nombre}
                </option>
              ))}
            </select>
          </label>
          <label>
            Prioridad
            <select value={filtros.prioridad} onChange={(e) => cambiar('prioridad', e.target.value)}>
              <option value="">Todas</option>
              {prioridad.map((x) => (
                <option key={x} value={x}>
                  {nombres[x]}
                </option>
              ))}
            </select>
          </label>
          <label>
            Estado
            <select value={filtros.estado} onChange={(e) => cambiar('estado', e.target.value)}>
              <option value="">Todos</option>
              {(campo
                ? ['pendiente', 'vinculado', 'descartado']
                : [
                    'pendiente',
                    'abiertos',
                    'reportado',
                    'en_verificacion',
                    'en_atencion',
                    'resuelto',
                    'cerrado',
                  ]
              ).map((x) => (
                <option key={x} value={x}>
                  {nombres[x] ?? 'Casos abiertos'}
                </option>
              ))}
            </select>
          </label>
          <label>
            Antigüedad
            <select value={filtros.horas} onChange={(e) => cambiar('horas', e.target.value)}>
              <option value="">Todas</option>
              <option value="1">Desde hace 1 h o más</option>
              <option value="8">Desde hace 8 h o más</option>
              <option value="24">Desde hace 1 día o más</option>
              <option value="72">Desde hace 3 días o más</option>
              <option value="168">Desde hace 7 días o más</option>
            </select>
          </label>
          {supervisor && (
            <label>
              Responsable
              <select
                value={filtros.responsable_id}
                disabled={!equipo.data}
                onChange={(e) => cambiar('responsable_id', e.target.value)}
              >
                <option value="">
                  {!filtros.territorio_id
                    ? 'Elige territorio'
                    : equipo.error
                      ? 'Equipo no disponible'
                      : 'Todos'}
                </option>
                {equipo.data?.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.nombre_completo}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <div className="linea separar pie">
          {user.rol === 'OPERADOR_SS' && (
            <label className="linea">
              <input
                type="checkbox"
                checked={!!filtros.asignados}
                onChange={(e) => cambiar('asignados', e.target.checked ? 'true' : '')}
              />
              Solo mis asignaciones
            </label>
          )}
          <small>
            {datos.isFetching
              ? 'Actualizando…'
              : datos.dataUpdatedAt
                ? 'Última actualización · ' + fecha(new Date(datos.dataUpdatedAt).toISOString())
                : ''}
          </small>
        </div>
      </section>
      {!p || datos.error ? (
        <Carga error={datos.error} reintentar={datos.refetch} />
      ) : (
        <div className={campo ? '' : 'division'}>
          <section className="caja">
            <h2>{campo ? 'Hallazgos enviados' : 'Hallazgos y casos'}</h2>
            {!campo && (
              <small>
                {p.totales?.sin_asignar} sin asignar · {p.totales?.por_validar} por validar ·{' '}
                {p.totales?.cerrados} cerrados
              </small>
            )}
            {!p.hallazgos.length && !p.casos?.length && (
              <p className="vacio">Sin registros para esta selección.</p>
            )}
            {p.hallazgos.map((h) => (
              <button className="fila" key={h.id} onClick={() => ir('hallazgo', h.id)}>
                <span>
                  <small>
                    {corto(h.id)} · {nombre(cat.territorios, h.territorio_id)} · {fecha(h.recibido)}
                  </small>
                  <b>{h.resumen}</b>
                  <small>
                    {nombre(cat.tipos, h.tipo_id)} · {nombres[h.estado]}
                  </small>
                </span>
                <span>
                  <Estado valor={h.prioridad} />
                  {!campo && <Limite hora={h.limite_atencion} />}
                </span>
                <ArrowRight />
              </button>
            ))}
            {p.casos?.map((c) => (
              <button className="fila" key={c.id} onClick={() => ir('caso', c.id)}>
                <span>
                  <small>
                    {c.codigo} · {nombre(cat.territorios, c.territorio_id)} · {fecha(c.inicio)}
                  </small>
                  <b>{c.titulo}</b>
                  <small>
                    {nombres[c.estado]} ·{' '}
                    {c.responsable_id
                      ? p.nombres?.[c.responsable_id]
                      : c.cierre
                        ? 'Finalizado'
                        : 'Sin asignar'}
                  </small>
                </span>
                <span>
                  <Estado valor={c.prioridad} />
                  {!c.resolucion && (
                    <Limite hora={c.primera_atencion ? c.limite_resolucion : c.limite_atencion} />
                  )}
                </span>
                <ArrowRight />
              </button>
            ))}
            {(pag > 0 || p.hay_mas) && (
              <div className="linea separar pie">
                <button disabled={!pag} onClick={() => pagina(pag - 1)}>
                  Anterior
                </button>
                {pag + 1}
                <button disabled={!p.hay_mas} onClick={() => pagina(pag + 1)}>
                  Siguiente
                </button>
              </div>
            )}
          </section>
          {!campo && <Cronologia lista={p.ultimos_cambios?.slice(0, 8) ?? []} abrir={ir} />}
        </div>
      )}
    </>
  );
}
