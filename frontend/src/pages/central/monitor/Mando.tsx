import { useState, useRef, useEffect } from 'react';
import {
  ArrowLeft,
  ArrowUpRight,
  Maximize2,
  Minimize2,
  Radio,
  FileText,
  Sheet,
  ChevronRight,
  ShieldAlert,
} from 'lucide-react';
import { api } from '../../../services/api';
import { nombre, nombres, type Base } from '../../../services/gestionSala';
import Ficha, { type Seleccion } from './Ficha';
import { SS, useMonitor, type Tablero } from './useMonitor';
import AlertasMando from './AlertasMando';
import MapaMando from './MapaMando';
import './mando.css';

const ruta = SS + '/mando';
const colores = { verde: 'Verde', ambar: 'Ámbar', rojo: 'Rojo' };
const titulos = {
  hallazgos: 'Hallazgos recibidos',
  casos: 'Casos abiertos en el período',
  cierres: 'Cierres',
  recepciones: 'Guardias recibidas',
};
const niveles = { proximo: 'Por vencer', supervision: 'En demora', central: 'Escalada a Central' };
type Riesgo = keyof typeof colores;
type Totales = {
  activos: number;
  criticos: number;
  altos: number;
  vencidos: number;
  demoras: number;
  escaladas: number;
  proximas: number;
  incumplimientos: number;
};
type Medidas = Record<keyof typeof titulos, number>;
export type Incidente = Base &
  Seleccion & { codigo: string; vencido: boolean; limite?: string; punto?: [number, number] };
export type DatosMando = Pick<Tablero, 'alcance'> & {
  total: Totales;
  riesgo: Riesgo;
  exportar: boolean;
  ranking: (Totales & { nombre: string; id: string; riesgo: Riesgo })[];
  eventos: Incidente[];
  guardias: { id: string; territorio_id: string; nivel: keyof typeof niveles; limite: string }[];
  comparacion: { periodo: string; desde: string; anterior: string; actual: Medidas; previo: Medidas }[];
};
const fecha = (iso: string) =>
  new Date(iso).toLocaleString('es-VE', {
    timeZone: 'America/Caracas',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
function Descargar({ zona }: { zona: string }) {
  const [espera, cargando] = useState(false);
  const [error, avisar] = useState(false);
  async function descargar(ext: 'pdf' | 'xlsx') {
    if (espera) return;
    cargando(true);
    avisar(false);
    try {
      const res = await api.get<Blob>(ruta + '/informe/' + ext, {
        params: { territorio_id: zona || undefined },
        responseType: 'blob',
        timeout: 60000,
      });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(res.data);
      a.download = 'Mando-' + new Date(Date.now() - 4 * 36e5).toISOString().slice(0, 10) + '.' + ext;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    } catch {
      avisar(true);
    } finally {
      cargando(false);
    }
  }
  return (
    <>
      <button disabled={espera} onClick={() => descargar('pdf')}>
        <FileText />
        PDF
      </button>
      <button disabled={espera} onClick={() => descargar('xlsx')}>
        <Sheet />
        Excel
      </button>
      {error && <small role="alert">No se pudo generar el informe. Comprueba tu acceso.</small>}
    </>
  );
}
function Comparacion({ d }: { d: DatosMando }) {
  const [indice, cambiar] = useState(0);
  const c = d.comparacion[indice];
  return (
    <section className="mo-caja mo-compara">
      <div className="mo-linea">
        <h2>Comparación</h2>
        <div className="mo-tabs">
          {d.comparacion.map((x, i) => (
            <button key={x.periodo} aria-pressed={indice === i} onClick={() => cambiar(i)}>
              {x.periodo}
            </button>
          ))}
        </div>
      </div>
      <small>
        Desde {fecha(c.desde)} frente a {fecha(c.anterior)} · Mismo tiempo transcurrido, hasta el fin de cada
        período.
      </small>
      <div className="mo-valores">
        <small>Indicador</small>
        <small>Actual</small>
        <small>Anterior</small>
        <small>Cambio</small>
        {(Object.keys(titulos) as (keyof Medidas)[]).map((k) => {
          const v = c.actual[k],
            antes = c.previo[k],
            delta = v - antes;
          return (
            <div key={k}>
              <span>{titulos[k]}</span>
              <b>{v}</b>
              <span>{antes}</span>
              <strong>
                {delta > 0 ? '+' : ''}
                {delta}
              </strong>
            </div>
          );
        })}
      </div>
    </section>
  );
}
function Indicadores({ d }: { d: DatosMando }) {
  const m = d.total;
  const razones = [
    m.criticos && 'Prioridad crítica',
    m.escaladas && 'Guardia escalada',
    m.vencidos && 'Plazo vencido',
    m.demoras && 'Guardia en demora',
    m.altos && 'Prioridad alta',
    m.proximas && 'Guardia por vencer',
  ].filter(Boolean);
  return (
    <div className="mo-cifras">
      <div className={'mo-riesgo ' + d.riesgo}>
        <span>Riesgo operacional</span>
        <b>
          <i />
          {colores[d.riesgo]}
        </b>
        <small>{razones.slice(0, 2).join(' · ') || 'Sin señales de riesgo'}</small>
      </div>
      <div>
        <span>Activos</span>
        <b>{m.activos}</b>
        <small>Casos y hallazgos</small>
      </div>
      <div className={m.criticos ? 'rojo' : ''}>
        <span>Críticos</span>
        <b>{m.criticos}</b>
        <small>Prioridad crítica</small>
      </div>
      <div className={m.vencidos ? 'ambar' : ''}>
        <span>Vencidos</span>
        <b>{m.vencidos}</b>
        <small>Incidentes activos</small>
      </div>
      <div>
        <span>Guardias en demora</span>
        <b>{m.demoras}</b>
        <small>
          {m.escaladas} a Central · {m.proximas} por vencer
        </small>
      </div>
    </div>
  );
}

function Operacion({ d, elegir, zona }: { d: DatosMando; elegir: (id: string) => void; zona: string }) {
  const [celda, marcar] = useState('');
  const [grupo, filtrar] = useState('todos');
  const [detalle, abrir] = useState<Seleccion>();
  const foco = celda && d.eventos.some((x) => x.punto?.join(',') === celda) ? celda : '';
  const visibles = d.eventos.filter(
    (x) =>
      (!foco || x.punto?.join(',') === foco) &&
      (grupo === 'todos' || (grupo === 'criticos' ? x.prioridad === 'critica' : x.vencido)),
  );
  return (
    <>
      <Indicadores d={d} />
      <div className="mo-grid">
        <MapaMando
          eventos={d.eventos}
          celda={foco}
          elegir={(k) => {
            marcar(k);
            filtrar('todos');
          }}
        />
        <section className="mo-caja">
          <div className="mo-linea">
            <h2>
              <ShieldAlert />
              Seguimiento en vivo
            </h2>
            <select aria-label="Filtrar incidentes" value={grupo} onChange={(e) => filtrar(e.target.value)}>
              <option value="todos">Todos los activos</option>
              <option value="criticos">Solo críticos</option>
              <option value="vencidos">Solo vencidos</option>
            </select>
          </div>
          <div className="mo-linea">
            <small>{visibles.length} visibles · Críticos primero</small>
            {foco && <button onClick={() => marcar('')}>Quitar filtro del mapa</button>}
          </div>
          <div className="mo-scroll" key={foco + grupo}>
            {visibles.map((x) => (
              <button key={x.id} className="mo-evento" onClick={() => abrir({ id: x.id, tipo: x.tipo })}>
                <span>
                  <b>{nombre(d.alcance.tipos, x.tipo_id)}</b>
                  <small>
                    {nombre(d.alcance.territorios, x.territorio_id)} · {x.codigo}
                  </small>
                  <small>{nombres[x.estado]}</small>
                </span>
                <span>
                  <strong
                    className={x.prioridad === 'critica' ? 'rojo' : x.prioridad === 'alta' ? 'ambar' : ''}
                  >
                    {nombres[x.prioridad]}
                  </strong>
                  <small className={x.vencido ? 'ambar' : ''}>
                    {x.limite ? (x.vencido ? 'Venció ' : 'Vence ') + fecha(x.limite) : 'Por validar'}
                  </small>
                </span>
                <ChevronRight />
              </button>
            ))}
            {!visibles.length && <p className="mo-vacio">Sin incidentes en esta selección.</p>}
          </div>
          {!!d.guardias.length && (
            <div className="mo-guardia">
              <b>Alertas de guardia</b>
              {d.guardias.map((g) => (
                <div key={g.id}>
                  <span>{nombre(d.alcance.territorios, g.territorio_id)}</span>
                  <strong className={g.nivel === 'central' ? 'rojo' : 'ambar'}>{niveles[g.nivel]}</strong>
                  <small>Límite · {fecha(g.limite)}</small>
                </div>
              ))}
            </div>
          )}
        </section>
        <section className="mo-caja">
          <div className="mo-linea">
            <h2>Incumplimientos por territorio</h2>
            {zona && <button onClick={() => elegir('')}>Ver todos</button>}
          </div>
          <small>Incidentes vencidos + guardias en demora. Pulsa una fila para filtrar el tablero.</small>
          <div className="mo-ranking">
            {d.ranking.map((z, i) => (
              <button
                key={z.id}
                aria-pressed={z.id === zona}
                onClick={() => elegir(z.id === zona ? '' : z.id)}
              >
                <span>{String(i + 1).padStart(2, '0')}</span>
                <span>
                  <b>{z.nombre}</b>
                  <small>
                    {z.vencidos} por incidentes · {z.demoras} por guardias
                  </small>
                  <span className="mo-barra">
                    <i
                      style={{
                        width: (100 * z.incumplimientos) / Math.max(1, d.ranking[0].incumplimientos) + '%',
                      }}
                    />
                  </span>
                </span>
                <span className={z.riesgo}>{colores[z.riesgo]}</span>
                <b>{z.incumplimientos}</b>
                <ArrowUpRight />
              </button>
            ))}
          </div>
        </section>
        <Comparacion d={d} />
      </div>
      <details className="mo-reglas">
        <summary>Cómo se calcula el riesgo</summary>
        <p>
          Rojo si hay prioridad crítica o guardias escaladas a Central. Ámbar si hay prioridad alta,
          incidentes vencidos o guardias por vencer o en demora. Verde si no hay estas señales. Se usa el
          nivel más alto del alcance seleccionado.
        </p>
        <p>
          Los activos son casos sin cerrar y hallazgos pendientes. El mapa y la lista se pueden explorar sin
          cambiar las cifras ni el alcance del informe gerencial.
        </p>
      </details>
      {detalle && (
        <Ficha
          key={detalle.id + JSON.stringify(d.alcance.territorios)}
          seleccion={detalle}
          abrir={abrir}
          panel={d}
        />
      )}
    </>
  );
}

export default function Mando({ inicial, volver }: { inicial: string; volver: () => void }) {
  const [zona, elegir] = useState(inicial);
  const [intento, reintentar] = useState(0);
  const [pantalla, ampliar] = useState(false);
  const raiz = useRef<HTMLDivElement>(null);
  const {
    datos: d,
    estado,
    hora,
  } = useMonitor<DatosMando>(zona ? 'territorio_id=' + zona : '', ruta, intento);
  useEffect(() => {
    const salir = () => {
      if (!document.fullscreenElement) ampliar(false);
    };
    const tecla = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !document.querySelector('dialog[open]') && !document.fullscreenElement)
        ampliar(false);
    };
    document.addEventListener('fullscreenchange', salir);
    document.addEventListener('keydown', tecla);
    return () => {
      document.removeEventListener('fullscreenchange', salir);
      document.removeEventListener('keydown', tecla);
    };
  }, []);
  function alternar() {
    if (pantalla) {
      ampliar(false);
      if (document.fullscreenElement) void document.exitFullscreen();
      return;
    }
    ampliar(true);
    void raiz.current?.requestFullscreen?.().catch(() => {
      /* Mantener la vista ampliada en navegadores sin pantalla completa. */
    });
  }
  return (
    <div className={'mo-mando' + (pantalla ? ' mo-amplio' : '')} ref={raiz}>
      <div className="mo-linea mo-top">
        <div>
          <span>SEGURIDAD INTEGRAL · SALA SITUACIONAL</span>
          <h1>Centro de mando</h1>
        </div>
        <div className="mo-linea">
          <span className={estado === 'En vivo' ? 'verde' : 'ambar'} role="status">
            <Radio />
            {estado}
          </span>
          {hora && (
            <small>
              {new Date(hora).toLocaleTimeString('es-VE', { timeZone: 'America/Caracas', hour12: false })} VE
            </small>
          )}
          <button onClick={alternar}>
            {pantalla ? <Minimize2 /> : <Maximize2 />}
            {pantalla ? 'Salir de pantalla' : 'Pantalla completa'}
          </button>
          <button onClick={volver}>
            <ArrowLeft />
            Volver a Sala
          </button>
        </div>
      </div>
      <div className="mo-linea mo-filtros">
        {d && (
          <select aria-label="Territorio de mando" value={zona} onChange={(e) => elegir(e.target.value)}>
            <option value="">Todos los autorizados</option>
            {d.alcance.territorios.map((t) => (
              <option key={t.id} value={t.id}>
                {t.nombre}
              </option>
            ))}
          </select>
        )}
        <AlertasMando datos={d} ambito={zona} />
        {d && (
          <div className="mo-linea">
            <small>Informe gerencial</small>
            {d.exportar ? (
              <Descargar zona={zona} />
            ) : (
              <small>Requiere permiso de exportación en toda la selección.</small>
            )}
          </div>
        )}
      </div>
      {d ? (
        <>
          {estado !== 'En vivo' && (
            <p role="status">Transmisión interrumpida. Mostrando la consulta de respaldo.</p>
          )}
          <Operacion key={zona} d={d} elegir={elegir} zona={zona} />
        </>
      ) : (
        <div className="mo-vacio">
          <p>
            {estado === 'Sin acceso'
              ? 'Acceso al centro de mando no disponible.'
              : estado === 'Conectando'
                ? 'Conectando con Sala…'
                : 'Esperando una conexión verificada…'}
          </p>
          {estado === 'Sin acceso' && (
            <button
              onClick={() => {
                elegir('');
                reintentar(intento + 1);
              }}
            >
              Consultar territorios autorizados
            </button>
          )}
        </div>
      )}
    </div>
  );
}
