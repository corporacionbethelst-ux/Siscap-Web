import { useState } from 'react';
import tierra from './tierra.json';

export type Punto = { lat: number; lon: number; zona: string; n: number };
export default function Mapa({ puntos }: { puntos: Punto[] }) {
  const [foco, elegir] = useState<Punto>();
  const [zoom, acercar] = useState(1);
  const actual = puntos.find((x) => x.lat === foco?.lat && x.lon === foco.lon && x.zona === foco.zona);
  if (!puntos.length)
    return (
      <section className="ss4-panel">
        <h3>Mapa de concentración</h3>
        <p>Sin ubicaciones GPS autorizadas para esta selección.</p>
      </section>
    );
  let izq = 180,
    der = -180,
    arriba = 90,
    abajo = -90,
    max = 1;
  for (const x of puntos) {
    izq = Math.min(izq, x.lon);
    der = Math.max(der, x.lon);
    arriba = Math.min(arriba, -x.lat);
    abajo = Math.max(abajo, -x.lat);
    max = Math.max(max, x.n);
  }
  const cx = actual ? actual.lon : (izq + der) / 2,
    cy = actual ? -actual.lat : (arriba + abajo) / 2;
  const w = Math.max(19, (der - izq) * 1.3, (abajo - arriba) * 2.3) / zoom;
  const h = w * 0.6;
  const elegirPunto = (x: Punto) => {
    elegir(x);
    acercar(4);
  };
  return (
    <section className="ss4-panel">
      <div className="ss4-linea">
        <h3>Mapa de concentración</h3>
        <button
          onClick={() => acercar(Math.min(zoom * 2, 128))}
          disabled={zoom >= 128}
          aria-label="Acercar mapa"
        >
          +
        </button>
        <button onClick={() => acercar(Math.max(zoom / 2, 1))} disabled={zoom <= 1} aria-label="Alejar mapa">
          −
        </button>
        <button
          onClick={() => {
            acercar(1);
            elegir(undefined);
          }}
        >
          Vista general
        </button>
      </div>
      <div className="ss4-mapa">
        <svg
          role="img"
          aria-label="Distribución geográfica de hallazgos agrupados"
          viewBox={`${cx - w / 2} ${cy - h / 2} ${w} ${h}`}
        >
          <defs>
            <radialGradient id="ss4-calor">
              <stop stopColor="#e33a27" stopOpacity=".92" />
              <stop offset="60%" stopColor="#ff9521" stopOpacity=".7" />
              <stop offset="100%" stopColor="#ffd04e" stopOpacity="0" />
            </radialGradient>
          </defs>
          {tierra.map(([ven, path], i) => (
            <path
              key={i}
              d={String(path)}
              stroke="#9fbbba"
              strokeWidth={w / 1400}
              fill={ven ? '#eaf3df' : '#f9f8f2'}
            />
          ))}
          {[1, 2, 3, 4].map((i) => (
            <g key={i} stroke="#3c748c" opacity=".13" strokeWidth={w / 1100}>
              <path
                d={`M${cx - w / 2 + (w * i) / 5} ${cy - h / 2}v${h} M${cx - w / 2} ${cy - h / 2 + (h * i) / 5}h${w}`}
              />
            </g>
          ))}
          {puntos.map((p, i) => (
            <g
              key={i}
              style={{ cursor: 'pointer' }}
              transform={`translate(${p.lon} ${-p.lat})`}
              onClick={() => elegirPunto(p)}
            >
              <title>
                {p.zona} · {p.n} hallazgos
              </title>
              <circle r={w * (0.014 + 0.031 * Math.sqrt(p.n / max))} fill="url(#ss4-calor)" />
              <circle
                r={w * 0.005}
                fill={actual === p ? '#062a4b' : '#bc3315'}
                stroke="white"
                strokeWidth={w * 0.0018}
              />
            </g>
          ))}
        </svg>
        <div>
          <b>{actual ? actual.zona + ' · ' + actual.n + ' hallazgos' : 'Celdas de mayor incidencia'}</b>
          <p>Selecciona una celda para acercar el mapa. Cada punto agrupa una cuadrícula de 0,05°.</p>
          <div className="ss4-zonas">
            {puntos.map((p, i) => (
              <button key={i} aria-pressed={actual === p} onClick={() => elegirPunto(p)}>
                <span>
                  {p.zona}
                  <small>
                    {p.lat.toFixed(3)}°, {p.lon.toFixed(3)}°
                  </small>
                </span>
                <b>{p.n}</b>
              </button>
            ))}
          </div>
        </div>
      </div>
      <small>
        El tamaño representa la cantidad de hallazgos. Solo se incluyen territorios con permiso de GPS.
        Cartografía de Natural Earth, escala 1:50 M. Límites orientativos.
      </small>
    </section>
  );
}
