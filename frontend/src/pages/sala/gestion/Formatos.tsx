import { useState } from 'react';
import { ArrowUp, ArrowDown, Plus, Trash2 } from 'lucide-react';
import { toast } from 'sonner';
import { api } from '../../../services/api';
import {
  useSala,
  mensaje,
  fecha,
  type Campo,
  type Formato,
  type Expediente,
  type Catalogos,
} from '../../../services/gestionSala';

export function Valores({ respuesta: r }: { respuesta: Expediente['respuestas'][number] }) {
  return (
    <>
      {r.campos?.map(
        (c, i) =>
          r.contenido['extra_' + i] && (
            <p key={i}>
              <b>{c.etiqueta}</b> · {r.contenido['extra_' + i]}
            </p>
          ),
      )}
    </>
  );
}
export function Campos({ campos }: { campos: Campo[] }) {
  return (
    <>
      {campos.map((c, i) => {
        const props = { name: 'extra_' + i, required: c.requerido };
        return (
          <label key={i}>
            {c.etiqueta}
            {c.requerido ? ' *' : ' · opcional'}
            {c.tipo === 'lista' || c.tipo === 'booleano' ? (
              <select {...props} defaultValue="">
                <option value="">Selecciona una opción</option>
                {(c.tipo === 'lista' ? c.opciones : ['Sí', 'No']).map((v, j) => (
                  <option key={j}>{v}</option>
                ))}
              </select>
            ) : c.tipo === 'numero' ? (
              <input
                {...props}
                type="number"
                step="any"
                min={c.minimo ?? undefined}
                max={c.maximo ?? undefined}
              />
            ) : (
              <input {...props} type={c.tipo === 'fecha' ? 'date' : 'text'} maxLength={500} />
            )}
          </label>
        );
      })}
    </>
  );
}
const nuevo: Campo = {
  etiqueta: '',
  tipo: 'texto',
  requerido: true,
  minimo: null,
  maximo: null,
  opciones: [],
};
function Editor({ actual, ruta, refrescar }: { actual: Formato; ruta: string; refrescar: () => void }) {
  const [lista, set] = useState(actual.campos);
  const [foto, exigir] = useState(actual.foto);
  const [error, fallo] = useState('');
  const [guardando, guardar] = useState(false);
  const actualizar = (i: number, d: Partial<Campo>) =>
    set(lista.map((c, j) => (j === i ? { ...c, ...d } : c)));
  function mover(i: number, d: number) {
    const l = [...lista];
    l.splice(i + d, 0, ...l.splice(i, 1));
    set(l);
  }
  const campos = lista.map((c) => ({
    ...c,
    etiqueta: c.etiqueta.trim(),
    opciones: c.opciones.map((x) => x.trim()).filter(Boolean),
  }));
  return (
    <div className="ss4-editor">
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (guardando) return;
          const motivo = String(new FormData(e.currentTarget).get('motivo') || '').trim();
          if (!motivo || campos.some((c) => !c.etiqueta))
            return fallo('Completa todas las etiquetas y el motivo.');
          if (
            campos.some(
              (c) =>
                c.tipo === 'lista' &&
                (c.opciones.length < 2 ||
                  new Set(c.opciones.map((x) => x.toLowerCase())).size !== c.opciones.length),
            )
          )
            return fallo('Indica al menos dos opciones diferentes por lista.');
          if (campos.some((c) => c.minimo != null && c.maximo != null && c.minimo > c.maximo))
            return fallo('El máximo debe ser mayor o igual que el mínimo.');
          guardar(true);
          fallo('');
          try {
            const { data } = await api.post<Formato>('/api/ss/' + ruta, {
              anterior: actual.id,
              campos,
              foto,
              motivo,
            });
            toast.success('Versión ' + data.numero + ' publicada');
            refrescar();
          } catch (err) {
            fallo(mensaje(err));
          } finally {
            guardar(false);
          }
        }}
      >
        <h3>Versión vigente · v{actual.numero}</h3>
        <small>Publicada el {fecha(actual.publicada)}</small>
        <fieldset disabled={guardando}>
          {lista.map((c, i) => (
            <article key={i}>
              <div className="ss4-linea">
                <b>Campo {i + 1}</b>
                <button type="button" aria-label="Subir campo" disabled={!i} onClick={() => mover(i, -1)}>
                  <ArrowUp />
                </button>
                <button
                  type="button"
                  aria-label="Bajar campo"
                  disabled={i === lista.length - 1}
                  onClick={() => mover(i, 1)}
                >
                  <ArrowDown />
                </button>
                <button
                  type="button"
                  aria-label="Quitar campo"
                  onClick={() => set(lista.filter((_, j) => i !== j))}
                >
                  <Trash2 />
                </button>
              </div>
              <label>
                Etiqueta
                <input
                  required
                  value={c.etiqueta}
                  maxLength={70}
                  onChange={(e) => actualizar(i, { etiqueta: e.target.value })}
                />
              </label>
              <label>
                Clase de dato
                <select
                  value={c.tipo}
                  onChange={(e) =>
                    actualizar(i, {
                      tipo: e.target.value as Campo['tipo'],
                      opciones: [],
                      minimo: null,
                      maximo: null,
                    })
                  }
                >
                  <option value="texto">Texto</option>
                  <option value="numero">Número</option>
                  <option value="fecha">Fecha</option>
                  <option value="lista">Lista</option>
                  <option value="booleano">Sí o no</option>
                </select>
              </label>
              {c.tipo === 'lista' && (
                <label>
                  Opciones, una por línea
                  <textarea
                    required
                    value={c.opciones.join('\n')}
                    onChange={(e) => actualizar(i, { opciones: e.target.value.split('\n') })}
                  />
                </label>
              )}
              {c.tipo === 'numero' && (
                <div className="ss4-linea">
                  {(['minimo', 'maximo'] as const).map((k) => (
                    <label key={k}>
                      {k === 'minimo' ? 'Mínimo' : 'Máximo'}
                      <input
                        type="number"
                        step="any"
                        value={c[k] ?? ''}
                        onChange={(e) =>
                          actualizar(i, { [k]: e.target.value === '' ? null : e.target.valueAsNumber })
                        }
                      />
                    </label>
                  ))}
                </div>
              )}
              <label className="ss4-check">
                <input
                  type="checkbox"
                  checked={c.requerido}
                  onChange={(e) => actualizar(i, { requerido: e.target.checked })}
                />
                Obligatorio
              </label>
            </article>
          ))}
          <button type="button" onClick={() => set([...lista, nuevo])} disabled={lista.length >= 25}>
            <Plus />
            Añadir campo
          </button>
          <label className="ss4-check">
            <input type="checkbox" checked={foto} onChange={(e) => exigir(e.target.checked)} />
            Exigir fotografía al resolver
          </label>
          <label>
            Motivo de publicación
            <textarea name="motivo" required maxLength={500} />
          </label>
          <p>
            La nueva versión se aplicará a las próximas respuestas del territorio y tipo seleccionados. Las
            anteriores conservarán su formato.
          </p>
          {error && <p role="alert">{error}</p>}
          <button className="principal" disabled={guardando}>
            {guardando ? 'Publicando…' : 'Publicar versión'}
          </button>
        </fieldset>
      </form>
      <article>
        <h3>Vista previa</h3>
        <p>Prueba los campos antes de publicar.</p>
        {['Actuación', 'Resultado', 'Observaciones'].map((t) => (
          <label key={t}>
            {t} *<input placeholder="Campo base" />
          </label>
        ))}
        <Campos campos={campos} />
        {foto && <p>Fotografía obligatoria</p>}
      </article>
    </div>
  );
}
export function Formatos({ cat }: { cat: Catalogos }) {
  const zonas = cat.territorios.filter((x) => cat.publicar?.includes(x.id));
  const [z, zona] = useState(zonas[0]?.id ?? '');
  const [t, tipo] = useState(cat.tipos[0]?.id ?? '');
  const ruta = z && t ? 'formatos/' + z + '/' + t : '';
  const q = useSala<Formato>(ruta);
  return (
    <>
      <div className="ss4-filtros">
        <label>
          Territorio
          <select value={z} onChange={(e) => zona(e.target.value)}>
            {zonas.map((x) => (
              <option key={x.id} value={x.id}>
                {x.nombre}
              </option>
            ))}
          </select>
        </label>
        <label>
          Tipo de hallazgo
          <select value={t} onChange={(e) => tipo(e.target.value)}>
            {cat.tipos.map((x) => (
              <option key={x.id} value={x.id}>
                {x.nombre}
              </option>
            ))}
          </select>
        </label>
      </div>
      {!ruta ? (
        <p>Crea los tipos y permisos desde Central.</p>
      ) : q.error ? (
        <p role="alert">{mensaje(q.error)}</p>
      ) : q.data ? (
        <Editor key={q.data.id + ruta} actual={q.data} ruta={ruta} refrescar={q.refetch} />
      ) : (
        <p>Consultando formato…</p>
      )}
    </>
  );
}
