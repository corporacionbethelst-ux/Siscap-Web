import { useEffect, useRef, useState, type ReactNode } from 'react';
import { AlertCircle, ChevronDown, ChevronLeft, ChevronRight, Loader2, X } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { mensaje } from '../../services/central';

export const numero = (n: number) => n.toLocaleString('es-VE');
export const fecha = (s: string) => s.slice(0, 10).split('-').reverse().join('/');
export const texto = (s: string) =>
  s
    .toLowerCase()
    .replace(/_/g, ' ')
    .replace(/^./, (c) => c.toUpperCase());

export function Espera({ error, reintentar }: { error?: unknown; reintentar?: () => void }) {
  return (
    <div className="aviso" role={error ? 'alert' : 'status'}>
      {error ? (
        <>
          <AlertCircle />
          {mensaje(error)}{' '}
          {reintentar && (
            <button className="btn" onClick={reintentar}>
              Reintentar
            </button>
          )}
        </>
      ) : (
        <>
          <Loader2 className="animate-spin" />
          Cargando datos…
        </>
      )}
    </div>
  );
}
export function Tabla({
  columnas,
  children,
  vacio,
}: {
  columnas: string[];
  children: ReactNode;
  vacio: boolean;
}) {
  return (
    <div className="tabla">
      <table>
        <thead>
          <tr>
            {columnas.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {vacio ? (
            <tr>
              <td colSpan={columnas.length} className="vacio">
                Sin registros para esta selección
              </td>
            </tr>
          ) : (
            children
          )}
        </tbody>
      </table>
    </div>
  );
}
export function Paginas({
  pagina,
  cambiar,
  mas,
}: {
  pagina: number;
  cambiar: (p: number) => void;
  mas: boolean;
}) {
  if (!pagina && !mas) return null;
  return (
    <div className="paginas">
      <button
        aria-label="Página anterior"
        className="btn"
        disabled={!pagina}
        onClick={() => cambiar(pagina - 1)}
      >
        <ChevronLeft />
      </button>
      Página {pagina + 1}
      <button
        aria-label="Página siguiente"
        className="btn"
        disabled={!mas}
        onClick={() => cambiar(pagina + 1)}
      >
        <ChevronRight />
      </button>
    </div>
  );
}
export function Menu({
  etiqueta,
  children,
  estilo = '',
}: {
  etiqueta: ReactNode;
  children: (cerrar: () => void) => ReactNode;
  estilo?: string;
}) {
  const [abierto, set] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!abierto) return;
    function fuera(e: PointerEvent) {
      if (!ref.current?.contains(e.target as Node)) set(false);
    }
    document.addEventListener('pointerdown', fuera);
    return () => document.removeEventListener('pointerdown', fuera);
  }, [abierto]);
  return (
    <div
      className="menu"
      ref={ref}
      onKeyDown={(e) => {
        if (e.key === 'Escape') set(false);
      }}
      onBlur={(e) => {
        if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) set(false);
      }}
    >
      <button type="button" className={'btn ' + estilo} aria-expanded={abierto} onClick={() => set(!abierto)}>
        {etiqueta}
        <ChevronDown size={14} />
      </button>
      {abierto && <div className="lista">{children(() => set(false))}</div>}
    </div>
  );
}

export type Accion = {
  titulo: string;
  contexto: string;
  confirmar?: string;
  contenido?: ReactNode;
  guardar: (razon: string, form: FormData) => Promise<unknown>;
};
export function Confirmar({ accion, cerrar }: { accion: Accion; cerrar: (guardado: boolean) => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [razon, set] = useState('');
  const [ocupado, bloquear] = useState(false);
  const [error, fallo] = useState('');
  const cache = useQueryClient();
  useEffect(() => {
    const nodo = ref.current!;
    nodo.showModal();
    return () => nodo.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby="accion"
      onCancel={(e) => {
        e.preventDefault();
        if (!ocupado) cerrar(false);
      }}
    >
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (!razon.trim() || ocupado) return;
          const form = new FormData(e.currentTarget);
          bloquear(true);
          fallo('');
          try {
            await accion.guardar(razon.trim(), form);
            void cache.invalidateQueries();
            toast.success('Cambio registrado en auditoría');
            cerrar(true);
          } catch (err) {
            fallo(mensaje(err));
            bloquear(false);
          }
        }}
      >
        <header>
          <h2 id="accion">{accion.titulo}</h2>
          <button type="button" disabled={ocupado} onClick={() => cerrar(false)} aria-label="Cerrar">
            <X />
          </button>
        </header>
        <p>{accion.contexto}</p>
        <fieldset disabled={ocupado}>
          {accion.contenido}
          <label>
            Motivo del cambio
            <textarea
              required
              maxLength={500}
              rows={3}
              placeholder="Indique la razón para la auditoría"
              value={razon}
              onChange={(e) => set(e.target.value)}
            />
          </label>
        </fieldset>
        {error && <p role="alert">{error}</p>}
        <footer>
          <button className="btn" type="button" disabled={ocupado} onClick={() => cerrar(false)}>
            Cancelar
          </button>
          <button className="btn principal" disabled={!razon.trim() || ocupado}>
            {ocupado ? 'Guardando…' : accion.confirmar || 'Guardar cambios'}
          </button>
        </footer>
      </form>
    </dialog>
  );
}
