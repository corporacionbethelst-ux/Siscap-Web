import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  ArrowDownLeft,
  ArrowUpRight,
  Clock3,
  ShieldAlert,
  Users,
  Box,
  UserRound,
} from 'lucide-react';
import { CENTRAL } from '../../config/departamentos';
import { BASE, useDatos, type Dia, type Resumen, type Movimiento, type Evento } from '../../services/central';
import { Espera, Tabla, fecha, numero, texto } from './comun';

export function agrupar(filas: Dia[], desde: string, hasta: string) {
  const mapa = new Map<string, { fecha: string; entradas: number; salidas: number }>();
  for (let t = Date.parse(desde); t <= Date.parse(hasta); t += 86400000) {
    const fecha = new Date(t).toISOString().slice(0, 10);
    mapa.set(fecha, { fecha, entradas: 0, salidas: 0 });
  }
  for (const d of filas) {
    const dia = mapa.get(d.fecha);
    if (dia) {
      dia.entradas += d.entradas;
      dia.salidas += d.salidas;
    }
  }
  return [...mapa.values()];
}

function Grafico({ filas, desde, hasta }: { filas: Dia[]; desde: string; hasta: string }) {
  const dias = agrupar(filas, desde, hasta);
  const [indice, marcar] = useState<number | null>(null);
  const max = Math.max(1, ...dias.flatMap((d) => [d.entradas, d.salidas]));
  const unidad = 10 ** Math.floor(Math.log10(max / 4));
  const paso = Math.max(1, Math.ceil(max / 4 / unidad) * unidad);
  const x = (i: number) => (dias.length === 1 ? 300 : (i * 600) / (dias.length - 1));
  const y = (n: number) => 160 - (n * 40) / paso;
  const dia = indice !== null ? dias[indice] : null;
  return (
    <div className="grafico">
      {[0, 1, 2, 3, 4].map((i) => (
        <div key={i} className="regla" style={{ bottom: i * 25 + '%' }}>
          <span>{numero(i * paso)}</span>
        </div>
      ))}
      <svg
        viewBox="0 0 600 160"
        preserveAspectRatio="none"
        role="img"
        aria-label="Evolución diaria de entradas y salidas"
      >
        {(['entradas', 'salidas'] as const).map((k, j) => {
          const puntos = dias.map((d, i) => x(i) + ',' + y(d[k])).join(' ');
          const color = j ? '#7754db' : '#058a84';
          return (
            <g key={k}>
              <defs>
                <linearGradient id={k} x1="0" x2="0" y1="0" y2="1">
                  <stop stopColor={color} stopOpacity=".18" />
                  <stop offset="100%" stopColor={color} stopOpacity=".01" />
                </linearGradient>
              </defs>
              <polygon
                points={'0,160 ' + puntos + ' 600,160'}
                fill={'url(#' + k + ')'}
                opacity={dias.length === 1 ? 0 : 1}
              />
              <polyline
                points={puntos}
                stroke={color}
                strokeLinejoin="round"
                fill="none"
                strokeWidth="2.6"
                vectorEffect="non-scaling-stroke"
              />
              {dias.map((d, i) =>
                dias.length <= 14 || indice === i ? (
                  <circle
                    key={i}
                    cx={x(i)}
                    cy={y(d[k])}
                    r={indice === i ? 5 : 3.7}
                    fill={color}
                    stroke="white"
                    strokeWidth="1.6"
                  />
                ) : null,
              )}
            </g>
          );
        })}
      </svg>
      {dias.map((d, i) => (
        <button
          key={i}
          className="dato"
          style={{ left: x(i) / 6 + '%', width: 90 / dias.length + '%' }}
          aria-label={fecha(d.fecha) + ', ' + d.entradas + ' entradas y ' + d.salidas + ' salidas'}
          onFocus={() => marcar(i)}
          onBlur={() => marcar(null)}
          onMouseEnter={() => marcar(i)}
          onMouseLeave={() => marcar(null)}
          onClick={() => marcar(i)}
        >
          {i % Math.ceil(dias.length / 7) === 0 && <span>{fecha(d.fecha).slice(0, 5)}</span>}
        </button>
      ))}
      {dia && indice !== null && (
        <div className="detalle" style={{ left: Math.max(18, Math.min(82, x(indice) / 6)) + '%' }}>
          <b>{fecha(dia.fecha)}</b>
          <br />
          Entradas · {numero(dia.entradas)}
          <br />
          Salidas · {numero(dia.salidas)}
        </div>
      )}
    </div>
  );
}
function Distribucion({ datos }: { datos: Resumen }) {
  const total = datos.totales.movimientos;
  const categorias = [
    ['personal', 'Personal', '#058a84', Users],
    ['materiales', 'Materiales', '#7754db', Box],
    ['visitantes', 'Visitantes', '#eaa031', UserRound],
  ] as const;
  let inicio = 0;
  const items = categorias.map(([clave, nombre, color, Icon]) => {
    const n = datos.departamentos.reduce((acc, d) => acc + d[clave], 0);
    const desde = inicio;
    inicio += total ? (n * 100) / total : 0;
    return { nombre, color, n, Icon, sector: color + ' ' + desde + '% ' + inicio + '%' };
  });
  return (
    <section className="bloque">
      <h2>Movimientos por tipo</h2>
      <div className="distribucion">
        <div
          className="aro"
          style={{
            background: total ? 'conic-gradient(' + items.map((x) => x.sector).join(',') + ')' : '#e8edf3',
          }}
        >
          <div>
            <strong>{numero(total)}</strong>Total
          </div>
        </div>
        <div className="leyenda">
          {items.map(({ nombre, n, color, Icon }) => (
            <div key={nombre}>
              <Icon color={color} size={17} />
              {nombre}
              <b>{numero(n)}</b>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
export function ResumenVista({
  query,
  datos,
  ultimos,
  criticos,
}: {
  query: string;
  datos: Resumen;
  ultimos?: Movimiento[];
  criticos?: Evento[];
}) {
  const t = datos.totales;
  const dias = useDatos<Dia[]>(BASE + '/tendencias?' + query);
  const tarjetas = [
    ['Turnos activos', t.turnos_activos, Clock3, '#235fc6', 'turnos'],
    ['Movimientos', t.movimientos, Activity, '#4353bc', 'movimientos'],
    ['Entradas', t.entradas, ArrowDownLeft, '#058a84', 'movimientos'],
    ['Salidas', t.salidas, ArrowUpRight, '#7754db', 'movimientos'],
    ['Eventos críticos', t.eventos_criticos, ShieldAlert, '#c55726', 'eventos'],
  ] as const;
  return (
    <>
      <div className="kpis">
        {tarjetas.map(([titulo, valor, Icon, color, ruta]) => (
          <Link key={titulo} className="bloque" to={CENTRAL + '/' + ruta}>
            <span style={{ color, background: color + '12' }}>
              <Icon />
            </span>
            <div>
              {titulo}
              <strong>{numero(valor)}</strong>
            </div>
          </Link>
        ))}
      </div>
      <div className="graficas">
        <section className="bloque">
          <header>
            <h2>Flujo de movimientos</h2>
            <div className="claves">
              <span>Entradas</span>
              <span>Salidas</span>
            </div>
          </header>
          {dias.data ? (
            <Grafico filas={dias.data} desde={datos.desde} hasta={datos.hasta} />
          ) : (
            <Espera error={dias.error} reintentar={dias.refetch} />
          )}
        </section>
        <Distribucion datos={datos} />
      </div>
      <section className="bloque sin">
        <header>
          <h2>Comparativa por departamento</h2>
          <Link to={CENTRAL + '/turnos'}>
            Ver turnos <ArrowRight />
          </Link>
        </header>
        <Tabla
          columnas={[
            'Departamento',
            'Turnos activos',
            'Movimientos',
            'Entradas',
            'Salidas',
            'Eventos críticos',
          ]}
          vacio={!datos.departamentos.length}
        >
          {datos.departamentos.map((d) => (
            <tr key={d.id}>
              <td>
                <b>{d.codigo}</b>
                <small>{d.nombre}</small>
              </td>
              <td>{numero(d.turnos_activos)}</td>
              <td>
                <b>{numero(d.movimientos)}</b>
              </td>
              <td>{numero(d.entradas)}</td>
              <td>{numero(d.salidas)}</td>
              <td>
                <span className={d.eventos_criticos ? 'marca alerta' : ''}>{numero(d.eventos_criticos)}</span>
              </td>
            </tr>
          ))}
        </Tabla>
      </section>
      <div className="actividad">
        {[
          {
            nombre: 'Últimos movimientos',
            ruta: 'movimientos',
            filas: ultimos?.map((m) => [
              m.departamento + ' · ' + texto(m.tipo) + ' · ' + texto(m.movimiento),
              m.punto_control,
              m.fecha,
              m.hora,
            ]),
          },
          {
            nombre: 'Eventos críticos',
            ruta: 'eventos',
            filas: criticos?.map((e) => [
              (datos.departamentos.find((d) => d.id === e.departamento_id)?.codigo ?? '') +
                ' · ' +
                texto(e.accion),
              e.usuario,
              e.fecha,
              e.hora,
            ]),
          },
        ].map(({ nombre, ruta, filas }) => (
          <section key={ruta} className="bloque">
            <header>
              <h2>{nombre}</h2>
              <Link to={CENTRAL + '/' + ruta}>
                Ver todos <ArrowRight />
              </Link>
            </header>
            {filas?.length ? (
              filas.slice(0, 5).map(([titulo, detalle, dia, hora], i) => (
                <div className="registro" key={i}>
                  <div>
                    <b>{titulo}</b>
                    <small>{detalle}</small>
                  </div>
                  <time>
                    {dia && fecha(dia)} · {hora}
                  </time>
                </div>
              ))
            ) : (
              <p className="vacio">{filas ? 'Sin registros en el período' : 'Esperando conexión en vivo'}</p>
            )}
          </section>
        ))}
      </div>
    </>
  );
}
