import { useState } from 'react';
import {
  Building2,
  CalendarDays,
  MapPin,
  LocateFixed,
  RotateCcw,
  Download,
  FileText,
  FileSpreadsheet,
} from 'lucide-react';
import { isAxiosError } from 'axios';
import { toast } from 'sonner';
import { BASE, exportar, mensaje, useDatos, type Filtros, type Punto } from '../../services/central';
import type { Area } from '../../config/departamentos';
import { Menu, fecha } from './comun';

const iso = (d: Date) =>
  [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join(
    '-',
  );
export function periodo(dias = 7): Filtros {
  const d = new Date(),
    hasta = iso(d);
  d.setDate(d.getDate() - dias + 1);
  return { ids: [], zona: '', punto: '', desde: iso(d), hasta };
}
export function valido(f: Filtros) {
  const rango = (Date.parse(f.hasta) - Date.parse(f.desde)) / 86400000;
  return rango >= 0 && rango < 366;
}
export function Exportar({ f }: { f: Filtros }) {
  const [ocupado, set] = useState(false);
  return (
    <Menu
      estilo="principal"
      etiqueta={
        <>
          <Download />
          {ocupado ? 'Preparando…' : 'Exportar'}
        </>
      }
    >
      {(cerrar) =>
        (['csv', 'xlsx'] as const).map((formato) => (
          <button
            key={formato}
            disabled={ocupado}
            onClick={async () => {
              cerrar();
              set(true);
              try {
                await exportar(f, formato);
              } catch (err) {
                toast.error(
                  isAxiosError(err) && err.response?.status === 413
                    ? 'La exportación supera 50.000 filas. Reduzca el período.'
                    : mensaje(err),
                );
              } finally {
                set(false);
              }
            }}
          >
            {formato === 'csv' ? <FileText /> : <FileSpreadsheet />}Movimientos · {formato.toUpperCase()}
          </button>
        ))
      }
    </Menu>
  );
}
export function Barra({
  areas,
  f,
  cambiar,
  turnos,
}: {
  areas: Area[];
  f: Filtros;
  cambiar: (f: Filtros) => void;
  turnos: boolean;
}) {
  const puntos = useDatos<(Punto & { departamento_id: number })[]>(BASE + '/puntos');
  const opciones = (puntos.data ?? []).filter((p) => !f.ids.length || f.ids.includes(p.departamento_id));
  const sigla = (id: number) => areas.find((a) => a.id === id)?.codigo;
  const [borrador, editar] = useState(f);
  const zonas = [...new Map(opciones.filter((p) => p.zona_id !== null).map((p) => [p.zona_id, p])).values()];
  const seleccionar = (ids: number[]) => cambiar({ ...f, ids, zona: '', punto: '' });
  return (
    <div className="filtros">
      <Menu
        etiqueta={
          <>
            <Building2 />
            {!f.ids.length
              ? 'Todos los departamentos'
              : f.ids.length === 1
                ? sigla(f.ids[0])
                : f.ids.length + ' departamentos'}
          </>
        }
      >
        {(cerrar) => (
          <>
            <button
              onClick={() => {
                seleccionar([]);
                cerrar();
              }}
            >
              Todos los departamentos
            </button>
            {areas.map((a) => (
              <label key={a.id}>
                <input
                  type="checkbox"
                  checked={f.ids.includes(a.id)}
                  onChange={(e) =>
                    seleccionar(e.target.checked ? [...f.ids, a.id] : f.ids.filter((i) => i !== a.id))
                  }
                />
                {a.codigo} · {a.nombre}
              </label>
            ))}
            <button onClick={cerrar}>Listo</button>
          </>
        )}
      </Menu>
      <div className="selector">
        <MapPin />
        <select
          aria-label="Zona"
          value={f.zona}
          onChange={(e) => cambiar({ ...f, zona: e.target.value, punto: '' })}
        >
          <option value="">Todas las zonas</option>
          {zonas.map((p) => (
            <option key={p.zona_id} value={p.zona_id!}>
              {p.zona} · {sigla(p.departamento_id)}
            </option>
          ))}
        </select>
      </div>
      <div className="selector">
        <LocateFixed />
        <select
          aria-label="Punto de control"
          value={f.punto}
          onChange={(e) => cambiar({ ...f, punto: e.target.value })}
        >
          <option value="">Todos los puntos</option>
          {opciones
            .filter((p) => !f.zona || String(p.zona_id) === f.zona)
            .map((p) => (
              <option key={p.id} value={p.id}>
                {p.nombre} · {sigla(p.departamento_id)}
              </option>
            ))}
        </select>
      </div>
      {!turnos && (
        <Menu
          estilo="fecha"
          etiqueta={
            <>
              <CalendarDays />
              {fecha(f.desde)} – {fecha(f.hasta)}
            </>
          }
        >
          {(cerrar) => (
            <>
              {[1, 7, 30].map((n) => (
                <button
                  key={n}
                  onClick={() => {
                    const rango = { ...periodo(n), ids: f.ids, punto: f.punto, zona: f.zona };
                    editar(rango);
                    cambiar(rango);
                    cerrar();
                  }}
                >
                  {n === 1 ? 'Hoy' : 'Últimos ' + n + ' días'}
                </button>
              ))}
              <div className="rango">
                {(['desde', 'hasta'] as const).map((k) => (
                  <label key={k}>
                    {k === 'desde' ? 'Desde' : 'Hasta'}
                    <input
                      type="date"
                      value={borrador[k]}
                      onChange={(e) => editar({ ...borrador, [k]: e.target.value })}
                    />
                  </label>
                ))}
                {!valido(borrador) && <p role="alert">Seleccione de 1 a 366 días.</p>}
                <button
                  className="btn principal"
                  disabled={!valido(borrador)}
                  onClick={() => {
                    cambiar({ ...f, desde: borrador.desde, hasta: borrador.hasta });
                    cerrar();
                  }}
                >
                  Aplicar período
                </button>
              </div>
            </>
          )}
        </Menu>
      )}
      <button
        className="btn"
        title="Restablecer filtros"
        aria-label="Restablecer filtros"
        onClick={() => {
          editar(periodo());
          cambiar(periodo());
        }}
      >
        <RotateCcw />
      </button>
      {puntos.isError && (
        <button className="enlace" onClick={() => puntos.refetch()}>
          Reintentar carga de puntos
        </button>
      )}
    </div>
  );
}
