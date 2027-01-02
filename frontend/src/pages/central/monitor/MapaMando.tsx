import { useState } from 'react';
import { Minus, Plus, LocateFixed } from 'lucide-react';
import tierra from '../../sala/gestion/analisis/tierra.json';
import type { Incidente } from './Mando';

export function agrupar(eventos: Incidente[]) {
  const grupos = new Map<string, Incidente[]>();
  for (const x of eventos) {
    if (!x.punto) continue;
    const clave = x.punto.join(',');
    const bloque = grupos.get(clave) ?? [];
    bloque.push(x);
    grupos.set(clave, bloque);
  }
  return grupos;
}

export default function MapaMando({
  eventos,
  celda,
  elegir,
}: {
  eventos: Incidente[];
  celda: string;
  elegir: (k: string) => void;
}) {
  const [zoom, cambiar] = useState(1);
  const grupos = agrupar(eventos);
  const puntos = [...grupos.entries()];
  const seleccionado = grupos.get(celda)?.[0].punto;
  let oeste = 180,
    este = -180,
    norte = -90,
    sur = 90,
    n = 0;
  for (const [, lista] of puntos) {
    const [lat, lon] = lista[0].punto!;
    oeste = Math.min(oeste, lon);
    este = Math.max(este, lon);
    norte = Math.max(norte, lat);
    sur = Math.min(sur, lat);
    n += lista.length;
  }
  const ancho = Math.max(16, (este - oeste) * 1.42, (norte - sur) * 2.6) / (seleccionado ? zoom : 1);
  const alto = ancho * 0.55;
  const cx = seleccionado?.[1] ?? (oeste + este) / 2;
  const cy = -(seleccionado?.[0] ?? (norte + sur) / 2);
  function enfocar(k: string) {
    elegir(k);
    cambiar(k ? 2 : 1);
  }
  return (
    <section className="mo-caja mo-mapa">
      <div className="mo-linea">
        <h2>Incidencias activas</h2>
        <div className="mo-linea">
          <button
            aria-label="Alejar mapa"
            disabled={!seleccionado || zoom <= 1}
            onClick={() => cambiar(zoom / 2)}
          >
            <Minus />
          </button>
          <button
            title="Selecciona un punto para acercar"
            aria-label="Acercar mapa"
            disabled={!seleccionado || zoom >= 64}
            onClick={() => cambiar(zoom * 2)}
          >
            <Plus />
          </button>
          <button aria-label="Vista general del mapa" onClick={() => enfocar('')}>
            <LocateFixed />
          </button>
        </div>
      </div>
      {!grupos.size ? (
        <p className="mo-vacio">Sin ubicaciones GPS autorizadas para los incidentes activos.</p>
      ) : (
        <>
          <svg
            className="mo-geo"
            aria-label="Mapa de incidencias por ubicación aproximada"
            role="group"
            viewBox={[cx - ancho / 2, cy - alto / 2, ancho, alto].join(' ')}
          >
            {tierra.map(([ven, d], i) => (
              <path
                key={i}
                d={String(d)}
                fill={ven ? '#275569' : '#1b394d'}
                stroke="#538095"
                strokeWidth={ancho / 980}
              />
            ))}
            {[1, 2, 3, 4, 5].map((i) => (
              <g key={i} stroke="#8cb3bf" opacity=".16" strokeWidth={ancho / 1100}>
                <line
                  x1={cx - ancho / 2 + (ancho * i) / 6}
                  x2={cx - ancho / 2 + (ancho * i) / 6}
                  y1={cy - alto / 2}
                  y2={cy + alto / 2}
                />
                <line
                  y1={cy - alto / 2 + (alto * i) / 6}
                  y2={cy - alto / 2 + (alto * i) / 6}
                  x1={cx - ancho / 2}
                  x2={cx + ancho / 2}
                />
              </g>
            ))}
            {puntos.map(([k, x]) => {
              const [lat, lon] = x[0].punto!;
              if (Math.abs(lon - cx) > ancho / 2 || Math.abs(-lat - cy) > alto / 2) return null;
              const color = x.some((y) => y.prioridad === 'critica')
                ? '#ff7876'
                : x.some((y) => y.vencido || y.prioridad === 'alta')
                  ? '#ffc36a'
                  : '#53e1c6';
              const titulo = x.length + ' en esta celda · ' + lat.toFixed(3) + '°, ' + lon.toFixed(3) + '°';
              return (
                <g
                  role="button"
                  tabIndex={0}
                  key={k}
                  aria-label={titulo}
                  aria-pressed={celda === k}
                  transform={'translate(' + lon + ' ' + -lat + ') scale(' + ancho / 600 + ')'}
                  onClick={() => enfocar(k)}
                  onKeyDown={(e) => {
                    if (['Enter', ' '].includes(e.key)) {
                      e.preventDefault();
                      enfocar(k);
                    }
                  }}
                >
                  <title>{titulo}</title>
                  <circle r="21" fill={color} opacity=".19" />
                  <circle r="11" fill={color} stroke={celda === k ? 'white' : '#0f2439'} strokeWidth="2" />
                  <text textAnchor="middle" y="4" fontSize="12" fontWeight="800" fill="#0d2034">
                    {x.length}
                  </text>
                </g>
              );
            })}
          </svg>
          <div className="mo-linea">
            <small>
              {n} de {eventos.length} con GPS · Celdas de 0,05°
            </small>
            <select
              value={seleccionado ? celda : ''}
              onChange={(e) => enfocar(e.target.value)}
              aria-label="Ubicación del mapa"
            >
              <option value="">Todas las ubicaciones</option>
              {puntos.map(([k, lista]) => (
                <option key={k} value={k}>
                  {k.replace(',', '°, ')}° · {lista.length}
                </option>
              ))}
            </select>
          </div>
          <small>Natural Earth · Límites orientativos. Selecciona un punto para ver sus registros.</small>
        </>
      )}
    </section>
  );
}
