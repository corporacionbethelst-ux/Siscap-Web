import Herramientas from '../../sala/gestion/analisis/Herramientas';
import { lazy, Suspense, useEffect, useState } from 'react';
import {
  Activity,
  AlarmClock,
  ArrowRight,
  Briefcase,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  FilterX,
  Radio,
  Radar,
  RefreshCw,
  ShieldAlert,
  UserRoundSearch,
} from 'lucide-react';
import {
  corto,
  fecha,
  nombre,
  nombres,
  plazo,
  prioridad,
  type Fila,
  type Hallazgo,
} from '../../../services/gestionSala';
import { useMonitor, type Tablero } from './useMonitor';
import Ficha, { type Seleccion } from './Ficha';
import './monitor.css';

const Mando = lazy(() => import('./Mando'));

const tarjetas = [
  ['pendientes', 'Por verificar', ClipboardList, 'azul'],
  ['abiertos', 'Casos abiertos', Briefcase, 'verde'],
  ['criticos', 'Críticos', ShieldAlert, 'rojo'],
  ['vencidos', 'Fuera de plazo', AlarmClock, 'rojo'],
  ['sin_asignar', 'Sin asignar', UserRoundSearch, 'ambar'],
  ['por_validar', 'Por validar', CheckCircle2, 'violeta'],
] as const;
const grupos: Record<string, string> = {
  ...Object.fromEntries(tarjetas.map(([id, t]) => [id, t])),
  criticos_vencidos: 'Críticos fuera de plazo',
  reportado: 'Reportados',
  en_verificacion: 'En verificación',
  en_atencion: 'En atención',
  cerrados: 'Cerrados',
};
const inicial = { territorio_id: '', tipo_id: '', prioridad: '', grupo: '', pagina: 0 };
type Filtros = typeof inicial;
const limite = 10;

export function duracion(segundos: number | null) {
  if (segundos == null) return '—';
  const s = Math.round(segundos);
  return s < 60
    ? s + ' s'
    : s < 3600
      ? Math.floor(s / 60) + ' min ' + (s % 60) + ' s'
      : Math.floor(s / 3600) + ' h ' + Math.floor((s % 3600) / 60) + ' min';
}
export function vencimiento(f: Fila | Hallazgo) {
  if ('recibido' in f) return f.limite_atencion;
  return f.resolucion || f.estado === 'cerrado'
    ? undefined
    : f.primera_atencion
      ? f.limite_resolucion
      : f.limite_atencion;
}
function Registros({ p, abrir }: { p: Tablero; abrir: (s: Seleccion) => void }) {
  const [ahora, reloj] = useState(Date.now);
  useEffect(() => {
    const t = setInterval(() => reloj(Date.now()), 15000);
    return () => clearInterval(t);
  }, []);
  const lista = [...p.hallazgos, ...p.casos];
  if (!lista.length) return <p className="ms-vacio">Sin registros para esta selección.</p>;
  return (
    <>
      {lista.map((x) => {
        const caso = 'titulo' in x;
        const tiempo = plazo(vencimiento(x), ahora);
        return (
          <button
            className="ms-fila"
            key={x.id}
            onClick={() => abrir({ tipo: caso ? 'casos' : 'hallazgos', id: x.id })}
          >
            <span>
              <span className={'ms-prioridad ' + x.prioridad}>{nombres[x.prioridad]}</span>
              <small>{caso ? x.codigo : corto(x.id)}</small>
            </span>
            <span>
              <b>{caso ? x.titulo : nombre(p.alcance.tipos, x.tipo_id)}</b>
              <small>
                {nombre(p.alcance.territorios, x.territorio_id)} · {fecha(caso ? x.inicio : x.recibido)}
              </small>
            </span>
            <span>
              {nombres[x.estado]}
              <small>
                {!caso
                  ? 'Prioridad sugerida'
                  : x.estado === 'cerrado'
                    ? 'Finalizado'
                    : x.responsable_id
                      ? p.nombres[x.responsable_id]
                      : 'Sin asignar'}
              </small>
            </span>
            <span className={tiempo?.vencido ? 'ms-tarde' : ''}>
              {tiempo?.texto ?? (x.estado === 'resuelto' ? 'Por validar' : 'Cerrado')}
              {tiempo && <small>{caso && x.primera_atencion ? 'Resolución' : 'Primera atención'}</small>}
            </span>
            <ArrowRight aria-hidden />
          </button>
        );
      })}
    </>
  );
}
function Rendimiento({ p }: { p: Tablero }) {
  const r = p.rendimiento;
  return (
    <section className="ms-caja ms-rendimiento">
      <h2>Primera atención</h2>
      <small>
        {r.atenciones} {r.atenciones === 1 ? 'ciclo' : 'ciclos'} con atención registrada
      </small>
      <div>
        <span>
          Mediana<b>{duracion(r.mediana_s)}</b>
        </span>
        <span title="El 90 % de las primeras atenciones se registró en este tiempo o menos">
          Percentil 90<b>{duracion(r.p90_s)}</b>
        </span>
      </div>
      <p>
        Reaperturas <b>{r.reaperturas}</b>
      </p>
    </section>
  );
}
function Panel({ f, filtrar, mando }: { mando: () => void; f: Filtros; filtrar: (f: Filtros) => void }) {
  const params = new URLSearchParams({ offset: String(limite * f.pagina), limite: String(limite) });
  for (const [k, v] of Object.entries(f)) if (k !== 'pagina' && v) params.set(k, String(v));
  const { datos: p, estado, hora } = useMonitor(params.toString());
  const [detalle, abrir] = useState<Seleccion>();
  const cambiar = (v: Partial<Filtros>) => filtrar({ ...f, pagina: 0, ...v });
  const recargar = () => filtrar(f);
  const denegado = estado === 'Sin acceso';
  return (
    <>
      <div className="ms-cab">
        <h1>Sala Situacional</h1>
        {p && (
          <button className="btn principal" onClick={mando}>
            <Radar />
            Centro de mando
          </button>
        )}
        <div role="status" className="ms-senal">
          <span className={estado === 'En vivo' ? 'ms-ok' : ''}>
            <Radio />
            {estado}
          </span>
          {hora && (
            <>Última sincronización · {new Date(hora).toLocaleTimeString('es-VE', { hour12: false })}</>
          )}
        </div>
        <button className="btn" onClick={recargar} aria-label="Actualizar tablero">
          <RefreshCw />
          Actualizar
        </button>
      </div>
      {!p ? (
        <section className="ms-caja ms-vacio">
          <h2>
            {denegado
              ? 'Monitoreo no disponible'
              : estado === 'Conectando'
                ? 'Conectando con Sala…'
                : 'Recuperando conexión…'}
          </h2>
          <p>
            {denegado
              ? 'El gestor necesita permiso de monitoreo vigente en el territorio seleccionado. Revisa tus permisos en Central.'
              : 'Los registros se mostrarán al verificar la conexión y los permisos.'}
          </p>
          <button className="btn" onClick={() => filtrar(inicial)}>
            Restablecer y reintentar
          </button>
        </section>
      ) : (
        <>
          {estado !== 'En vivo' && (
            <p role="status">
              Transmisión interrumpida. Mostrando la última consulta de respaldo mientras se restablece.
            </p>
          )}
          <Herramientas
            central
            cat={p.alcance}
            relevos={p.relevos}
            alertas={p.alertas_relevos}
            escaladas={p.guardias_central}
            evento={p.ultimos_cambios[0]?.evento_id}
            abrir={(caso, id) => abrir({ tipo: caso ? 'casos' : 'hallazgos', id })}
          />
          <section className="ms-caja ms-filtros" aria-label="Filtros de Sala">
            <label>
              Territorio
              <select value={f.territorio_id} onChange={(e) => cambiar({ territorio_id: e.target.value })}>
                <option value="">Todos los autorizados</option>
                {p.alcance.territorios.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.nombre}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Tipo de hallazgo
              <select value={f.tipo_id} onChange={(e) => cambiar({ tipo_id: e.target.value })}>
                <option value="">Todos los tipos</option>
                {p.alcance.tipos.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.nombre}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Prioridad
              <select value={f.prioridad} onChange={(e) => cambiar({ prioridad: e.target.value })}>
                <option value="">Todas</option>
                {prioridad.map((x) => (
                  <option key={x} value={x}>
                    {nombres[x]}
                  </option>
                ))}
              </select>
            </label>
            <button className="btn" onClick={() => filtrar(inicial)}>
              <FilterX />
              Limpiar filtros
            </button>
          </section>
          <div className="ms-tarjetas">
            {tarjetas.map(([id, label, Icon, color]) => (
              <button
                key={id}
                className={'ms-caja ' + color}
                aria-pressed={f.grupo === id}
                onClick={() => cambiar({ grupo: f.grupo === id ? '' : id })}
              >
                <span>{label}</span>
                <b>{p.totales[id]}</b>
                <Icon />
              </button>
            ))}
          </div>
          {p.totales.criticos_vencidos > 0 && (
            <button className="ms-alerta" onClick={() => cambiar({ grupo: 'criticos_vencidos' })}>
              <ShieldAlert />
              Críticos fuera de plazo · {p.totales.criticos_vencidos}
              <span>Revisar</span>
              <ArrowRight />
            </button>
          )}
          <div className="ms-columnas">
            <section className="ms-caja ms-listado">
              <div className="ms-cab">
                <h2>Hallazgos y casos</h2>
                <select
                  aria-label="Ver registros"
                  value={f.grupo}
                  onChange={(e) => cambiar({ grupo: e.target.value })}
                >
                  <option value="">Todos los registros</option>
                  {Object.entries(grupos).map(([id, t]) => (
                    <option key={id} value={id}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
              <Registros p={p} abrir={abrir} />
              <div className="ms-pie">
                <small>
                  Hasta {limite} hallazgos y {limite} casos por página
                </small>
                <button
                  className="btn"
                  aria-label="Página anterior"
                  disabled={!f.pagina}
                  onClick={() => cambiar({ pagina: f.pagina - 1 })}
                >
                  <ChevronLeft />
                </button>
                {f.pagina + 1}
                <button
                  className="btn"
                  aria-label="Página siguiente"
                  disabled={!p.hay_mas}
                  onClick={() => cambiar({ pagina: f.pagina + 1 })}
                >
                  <ChevronRight />
                </button>
              </div>
            </section>
            <aside>
              <Rendimiento p={p} />
              <section className="ms-caja ms-actividad">
                <h2>
                  <Activity />
                  Actividad reciente
                </h2>
                {!p.ultimos_cambios.length && <small>Sin cambios registrados.</small>}
                {p.ultimos_cambios.map((x) => (
                  <button
                    key={x.evento_id}
                    onClick={() =>
                      abrir(
                        x.caso_id
                          ? { tipo: 'casos', id: x.caso_id }
                          : { tipo: 'hallazgos', id: x.hallazgo_id! },
                      )
                    }
                  >
                    <span>
                      {nombres[x.accion] ?? x.accion}
                      <small>
                        {fecha(x.instante)} · {x.codigo ?? (x.hallazgo_id ? corto(x.hallazgo_id) : 'Caso')}
                      </small>
                    </span>
                    <ArrowRight />
                  </button>
                ))}
              </section>
            </aside>
          </div>
          {detalle && (
            <Ficha
              key={detalle.id + JSON.stringify(p.alcance.territorios)}
              seleccion={detalle}
              abrir={abrir}
              panel={p}
            />
          )}
        </>
      )}
    </>
  );
}
export default function MonitorSala() {
  const [vista, set] = useState({ f: inicial, n: 0 });
  const [mando, mostrar] = useState(false);
  return (
    <div className="monitor-ss">
      {mando ? (
        <Suspense fallback={<p>Abriendo centro de mando…</p>}>
          <Mando inicial={vista.f.territorio_id} volver={() => mostrar(false)} />
        </Suspense>
      ) : (
        <Panel
          mando={() => mostrar(true)}
          key={vista.n}
          f={vista.f}
          filtrar={(f) => set({ f, n: vista.n + 1 })}
        />
      )}
    </div>
  );
}
