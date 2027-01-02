import { useEffect, useState } from 'react';
import { isAxiosError } from 'axios';
import { api } from '../../../services/api';
import { conectar, Fin } from '../../../services/central';
import type { Item, Panel, Cambio } from '../../../services/gestionSala';
import { useAuthStore } from '../../../store/authStore';

export const SS = '/api/central/ss';
export type Zona = Item & { escalar: boolean; gps: boolean; evidencias: boolean };
export type Tablero = Omit<Required<Panel>, 'ultimos_cambios'> & {
  guardias_central?: number;
  alertas_relevos?: { demora: number; proximo: number };
  relevos?: { pendientes: number; version: number };
  alcance: { territorios: Zona[]; tipos: Item[] };
  rendimiento: { atenciones: number; reaperturas: number; mediana_s: number | null; p90_s: number | null };
  ultimos_cambios: (Cambio & { evento_id: number; codigo?: string })[];
};
type Estado = 'Conectando' | 'En vivo' | 'Reconectando' | 'Sin conexión' | 'Sin acceso';
type Vista<T> = { estado: Estado; datos?: T; hora?: number };
export function useMonitor<T = Tablero>(query: string, base = SS, intento = 0) {
  const ruta = base + '?' + query + '#' + intento;
  const [vista, cambiar] = useState<Vista<T> & { ruta?: string }>({ estado: 'Conectando' });
  useEffect(() => {
    const vida = new AbortController();
    const { signal } = vida;
    let timer: number;
    let demora = 1500;
    function denegado(error: unknown) {
      const codigo =
        error instanceof Fin ? error.estado : isAxiosError(error) ? error.response?.status : undefined;
      if (!codigo || ![401, 403, 404, 422].includes(codigo)) return false;
      cambiar({ ruta, estado: 'Sin acceso' });
      if (codigo === 401) useAuthStore.getState().logout();
      return true;
    }
    async function escuchar() {
      if (signal.aborted) return;
      const canal = new AbortController();
      const cerrar = () => canal.abort();
      signal.addEventListener('abort', cerrar);
      const inicio = window.setTimeout(cerrar, 12000);
      try {
        await conectar<T>(
          query,
          canal.signal,
          (datos) => {
            if (signal.aborted || canal.signal.aborted) return;
            window.clearTimeout(inicio);
            demora = 1500;
            cambiar({ ruta, estado: 'En vivo', datos, hora: Date.now() });
          },
          base,
          () => {
            if (!signal.aborted) cambiar((v) => ({ ...v, hora: Date.now() }));
          },
        );
      } catch (error) {
        if (signal.aborted || denegado(error)) return;
      } finally {
        window.clearTimeout(inicio);
        signal.removeEventListener('abort', cerrar);
        cerrar();
      }
      if (signal.aborted) return;
      // Una sola lectura de respaldo entre intentos. Nunca se mezcla con un flujo nuevo.
      cambiar((v) => ({ ruta, estado: 'Reconectando', hora: v.hora }));
      try {
        const { data } = await api.get<T>(base + '/panel?' + query, { signal, timeout: 9000 });
        if (!signal.aborted) cambiar({ ruta, estado: 'Reconectando', datos: data, hora: Date.now() });
      } catch (error) {
        if (signal.aborted || denegado(error)) return;
        cambiar((v) => ({ ruta, estado: 'Sin conexión', hora: v.hora }));
      }
      if (!signal.aborted) {
        timer = window.setTimeout(escuchar, demora);
        demora = Math.min(demora * 2, 15000);
      }
    }
    void escuchar();
    return () => {
      vida.abort();
      window.clearTimeout(timer);
    };
  }, [query, base, ruta]);
  const actual: Vista<T> = vista.ruta === ruta ? vista : { estado: 'Conectando' };
  return actual;
}
