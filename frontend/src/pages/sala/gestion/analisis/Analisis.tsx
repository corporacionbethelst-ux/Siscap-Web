import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { FileText, Sheet, RefreshCw } from 'lucide-react';
import { api } from '../../../../services/api';
import { mensaje, nombres, prioridad, type Catalogos } from '../../../../services/gestionSala';
import type { Filtros } from './Historico';
import Mapa, { type Punto } from './Mapa';
export type Medidas = {
  hallazgos: number;
  casos: number;
  criticos: number;
  resueltos: number;
  tasa: number | null;
  reincidentes: number;
  tasa_reincidencia: number | null;
  atenciones: number;
  media_s: number | null;
  cumplimiento: number | null;
  reaperturas: number;
};
export type Serie = { dia: string; hallazgos: number; casos: number };
type Datos = {
  total: Medidas;
  territorios: (Medidas & { nombre: string })[];
  estados: Record<string, number>;
  tipos: Record<string, number>;
  tendencia: Serie[];
  mapa: Punto[];
  responsables: Record<string, string>;
  exportar: boolean;
};
export function fechaVE(atras = 0, ahora = Date.now()) {
  return new Date(ahora - (atras * 24 + 4) * 36e5).toISOString().slice(0, 10);
}
export function porcentaje(n: number | null) {
  return n == null ? '—' : n.toLocaleString('es-VE') + ' %';
}
const tiempo = (n: number | null) => (n == null ? '—' : n < 60 ? n + ' s' : Math.round(n / 60) + ' min');
export function Tendencia({ dias }: { dias: Serie[] }) {
  const max = Math.max(1, ...dias.flatMap((d) => [d.casos, d.hallazgos]));
  const x = (i: number) => (dias.length === 1 ? 266 : 32 + (480 * i) / (dias.length - 1));
  const y = (n: number) => 145 - (n / max) * 124;
  const paso = Math.max(1, Math.ceil(dias.length / 6));
  return (
    <section className="ss4-panel">
      <h3>Tendencia diaria</h3>
      <div className="ss4-leyenda">
        <span>● Hallazgos</span>
        <span>● Casos</span>
      </div>
      <svg
        className="ss4-grafico"
        viewBox="0 0 550 180"
        role="img"
        aria-label="Tendencia por fecha de recepción y creación"
      >
        {Array.from(new Set([0, Math.round(max / 2), max])).map((n) => (
          <g key={n}>
            <path d={`M32 ${y(n)}H512`} stroke="#dee6ed" />
            <text x={25} y={y(n) + 4} textAnchor="end">
              {n}
            </text>
          </g>
        ))}
        {(['hallazgos', 'casos'] as const).map((k, j) => (
          <g key={k} color={j ? '#6749bf' : '#007970'}>
            <polyline
              points={dias.map((d, i) => x(i) + ',' + y(d[k])).join(' ')}
              fill="none"
              stroke="currentColor"
              strokeWidth="2.4"
            />
            {dias.map((d, i) => (
              <circle key={d.dia} cx={x(i)} cy={y(d[k])} r={dias.length > 50 ? 1.5 : 3.5} fill="currentColor">
                <title>
                  {d.dia} · {d[k]} {k}
                </title>
              </circle>
            ))}
          </g>
        ))}
        {dias.map(
          (d, i) =>
            i % paso === 0 && (
              <text key={i} x={x(i)} y={168} textAnchor="middle">
                {d.dia.slice(8)}/{d.dia.slice(5, 7)}
              </text>
            ),
        )}
      </svg>
    </section>
  );
}
function Distribucion({ d }: { d: Datos }) {
  const tonos = ['#007973', '#6250bd', '#e98727', '#2867af', '#ae4360', '#588540'];
  let valor = 0;
  const tipos = Object.entries(d.tipos)
    .sort((a, b) => b[1] - a[1])
    .map(([tipo, n], i) => {
      const inicio = valor;
      valor += (n / d.total.casos) * 100;
      return { tipo, n, color: tonos[i % tonos.length], inicio, fin: valor };
    });
  return (
    <section className="ss4-panel">
      <h3>Casos por tipo</h3>
      <div className="ss4-composicion">
        <div
          className="ss4-anillo"
          style={{
            background: tipos.length
              ? 'conic-gradient(' +
                tipos.map((x) => x.color + ' ' + x.inicio + '% ' + x.fin + '%').join(',') +
                ')'
              : '#e6edf2',
          }}
        >
          <b>{d.total.casos}</b>
        </div>
        <div>
          {tipos.map((x) => (
            <p key={x.tipo}>
              <i style={{ background: x.color }} />
              {x.tipo} <b>{x.n}</b>
            </p>
          ))}
        </div>
      </div>
    </section>
  );
}
function Indicadores({ d }: { d: Datos }) {
  const m = d.total;
  return (
    <>
      <div className="ss4-totales">
        {Object.entries({
          Hallazgos: m.hallazgos,
          Casos: m.casos,
          Resolución: porcentaje(m.tasa),
          Reincidencia: porcentaje(m.tasa_reincidencia),
          'Atención media': tiempo(m.media_s),
          'En plazo': porcentaje(m.cumplimiento),
        }).map(([k, v]) => (
          <div key={k}>
            <small>{k}</small>
            <b>{v}</b>
          </div>
        ))}
      </div>
      <div className="ss4-graficos">
        <Tendencia dias={d.tendencia} />
        <Distribucion d={d} />
      </div>
      <section className="ss4-panel">
        <h3>Estado actual de los casos</h3>
        <div className="ss4-barras">
          {['reportado', 'en_verificacion', 'en_atencion', 'resuelto', 'cerrado'].map((k) => (
            <div key={k}>
              <span>{nombres[k]}</span>
              <b>{d.estados[k] ?? 0}</b>
              <progress max={m.casos || 1} value={d.estados[k] ?? 0} />
            </div>
          ))}
        </div>
      </section>
      <section className="ss4-panel">
        <h3>Desempeño por territorio</h3>
        <div className="ss4-tabla">
          <table>
            <thead>
              <tr>
                {[
                  'Territorio',
                  'Hallazgos',
                  'Casos',
                  'Críticos',
                  'Resueltos',
                  'Resolución',
                  'Reincidentes',
                  'Reaperturas',
                  'Atención media',
                  'En plazo',
                ].map((t) => (
                  <th key={t}>{t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {d.territorios.map((x, i) => (
                <tr key={i}>
                  <td>{x.nombre}</td>
                  <td>{x.hallazgos}</td>
                  <td>{x.casos}</td>
                  <td>{x.criticos}</td>
                  <td>{x.resueltos}</td>
                  <td>{porcentaje(x.tasa)}</td>
                  <td>{x.reincidentes}</td>
                  <td>{x.reaperturas}</td>
                  <td>{tiempo(x.media_s)}</td>
                  <td>{porcentaje(x.cumplimiento)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <small>
          Reincidencia · Caso nuevo del mismo tipo y territorio hasta 30 días después de un cierre. Las
          reaperturas se cuentan aparte.
        </small>
        <small>
          Resolución · Proporción de casos resueltos o cerrados. En plazo · Proporción de primeras atenciones
          dentro del límite entre los ciclos atendidos.
        </small>
      </section>
      <Mapa puntos={d.mapa} />
    </>
  );
}
export default function Analisis({
  cat,
  base,
  buscar,
}: {
  cat: Catalogos;
  base: string;
  buscar?: (f: Filtros) => void;
}) {
  const [f, set] = useState({
    desde: fechaVE(29),
    hasta: fechaVE(),
    territorio_id: '',
    tipo_id: '',
    prioridad: '',
    responsable_id: '',
  });
  const [error, fallo] = useState('');
  const [descarga, iniciar] = useState(false);
  function cambiar(v: Partial<typeof f>) {
    set({ ...f, responsable_id: '', ...v });
    fallo('');
  }
  const query = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
  const valido = !!f.desde && !!f.hasta && f.desde <= f.hasta;
  const q = useQuery({
    queryKey: ['ss4', base, query],
    queryFn: async ({ signal }) =>
      (await api.get<Datos>(base + '/analisis?' + query, { signal, timeout: 25000 })).data,
    enabled: valido,
    gcTime: 0,
    retry: false,
    refetchInterval: 30000,
  });
  const d = valido && !q.error ? q.data : undefined;
  async function exportar(ext: string) {
    iniciar(true);
    fallo('');
    try {
      const res = await api.get<Blob>(base + '/informe/' + ext + '?' + query, {
        responseType: 'blob',
        timeout: 60000,
      });
      const url = URL.createObjectURL(res.data);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'Sala-' + f.desde + '-' + f.hasta + '.' + ext;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch {
      fallo('No se pudo descargar. Comprueba la conexión y los permisos de exportación.');
    } finally {
      iniciar(false);
    }
  }
  return (
    <div className="ss4-contenido">
      <div className="ss4-linea">
        <b>Período · Venezuela</b>
        {[1, 7, 30, 90].map((n) => (
          <button key={n} onClick={() => cambiar({ desde: fechaVE(n - 1), hasta: fechaVE() })}>
            {n === 1 ? 'Hoy' : n + ' días'}
          </button>
        ))}
        <button disabled={!valido || q.isFetching} onClick={() => q.refetch()}>
          <RefreshCw />
          Actualizar
        </button>
        {d && buscar && (
          <button onClick={() => buscar({ ...f, clase: 'casos' })}>Ver casos del período</button>
        )}
        {d?.exportar && (
          <>
            <button disabled={descarga} onClick={() => exportar('pdf')}>
              <FileText />
              PDF
            </button>
            <button disabled={descarga} onClick={() => exportar('xlsx')}>
              <Sheet />
              Excel
            </button>
          </>
        )}
      </div>
      <div className="ss4-filtros">
        <label>
          Desde
          <input type="date" value={f.desde} onChange={(e) => cambiar({ desde: e.target.value })} />
        </label>
        <label>
          Hasta
          <input type="date" value={f.hasta} onChange={(e) => cambiar({ hasta: e.target.value })} />
        </label>
        <label>
          Territorio
          <select value={f.territorio_id} onChange={(e) => cambiar({ territorio_id: e.target.value })}>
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
          <select value={f.tipo_id} onChange={(e) => cambiar({ tipo_id: e.target.value })}>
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
          <select value={f.prioridad} onChange={(e) => cambiar({ prioridad: e.target.value })}>
            <option value="">Todas</option>
            {prioridad.map((x) => (
              <option key={x} value={x}>
                {nombres[x]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Último responsable
          <select value={f.responsable_id} onChange={(e) => cambiar({ responsable_id: e.target.value })}>
            <option value="">Todos</option>
            {Object.entries(d?.responsables ?? {}).map(([id, n]) => (
              <option key={id} value={id}>
                {n}
              </option>
            ))}
          </select>
        </label>
      </div>
      {error && <p role="alert">{error}</p>}
      {!valido ? (
        <p role="alert">Revisa el período.</p>
      ) : q.error ? (
        <p role="alert">{mensaje(q.error)}</p>
      ) : d ? (
        <>
          <small>
            Hallazgos recibidos sin descartes y casos creados durante el período. Actualización cada 30 s.{' '}
            {!d.exportar && 'Para exportar elige solo territorios con permiso de exportación.'}
          </small>
          <Indicadores d={d} />
        </>
      ) : (
        <p>Calculando indicadores…</p>
      )}
    </div>
  );
}
