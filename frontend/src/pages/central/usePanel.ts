import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { BASE, conectar, Fin, type Panel } from '../../services/central';
import { useAuthStore } from '../../store/authStore';

export function usePanel(query: string) {
  const cache = useQueryClient();
  const [panel, setPanel] = useState<Panel>();
  const [estado, cambiar] = useState<'Conectando' | 'En vivo' | 'Reconectando' | 'Sin acceso'>('Conectando');
  const [hora, setHora] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number,
      espera = 1000;
    async function iniciar() {
      try {
        await conectar(query, signal, (datos) => {
          if (signal.aborted) return;
          setPanel(datos);
          cambiar('En vivo');
          espera = 1000;
          setHora(new Date().toLocaleTimeString('es-VE', { hour12: false }));
          void cache.invalidateQueries({ predicate: (q) => String(q.queryKey[1]).startsWith(BASE + '/') });
        });
      } catch (error) {
        if (signal.aborted) return;
        if (error instanceof Fin && [401, 403, 404, 422].includes(error.estado)) {
          setPanel(undefined);
          cambiar('Sin acceso');
          if ([401, 403].includes(error.estado)) useAuthStore.getState().logout();
          return;
        }
      }
      if (!signal.aborted) {
        cambiar('Reconectando');
        timer = window.setTimeout(iniciar, espera);
        espera = Math.min(espera * 2, 30000);
      }
    }
    void iniciar();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [query, cache]);
  return { panel, estado, hora };
}
