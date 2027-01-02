import { useQuery } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import type { Area } from '../config/departamentos';
import { api } from './api';

export const BASE = '/api/consolidacion';
export const AREAS = '/api/departamentos';
export type Filtros = { ids: number[]; zona: string; punto: string; desde: string; hasta: string };
export type Volumen = { entradas: number; salidas: number; movimientos: number };
type Totales = Volumen & { turnos_activos: number; eventos_criticos: number };
export type Indicador = Totales &
  Pick<Area, 'id' | 'codigo' | 'nombre' | 'estado'> & {
    personal: number;
    materiales: number;
    visitantes: number;
  };
export type Resumen = { desde: string; hasta: string; departamentos: Indicador[]; totales: Totales };
export type Dia = Volumen & { departamento_id: number; fecha: string };
export type Punto = { id: number; nombre: string; zona: string | null; zona_id: number | null };
export type Cuenta = { id: number; usuario: string; rol: string; estatus: string };
export type Configuracion = { puntos: Punto[]; usuarios: Cuenta[]; salas: number[] };
export type Permiso = { id: number; identificador: string; acceso: 'lectura' | 'edicion' | null };
type Registro = {
  id: number;
  departamento_id: number;
  fecha: string;
  hora: string;
  sesion_id: number | null;
};
export type Evento = Registro & {
  actor_id: number | null;
  usuario: string | null;
  accion: string;
  tipo_evento: string;
  razon: string | null;
  detalle: string | null;
};
export type Movimiento = Registro & {
  departamento: string;
  tipo: string;
  movimiento: string;
  detalle: string | null;
  punto_control: string;
  zona: string | null;
};
export type Activa = {
  id: number;
  departamento_id: number;
  zona: string | null;
  punto_control: string;
  usuario_nombre: string;
  hora_inicio: string;
  turno_codigo: string;
};
export type Panel = Resumen & { ultimos_movimientos: Movimiento[]; eventos_criticos: Evento[] };

export function mensaje(error: unknown) {
  const detalle = isAxiosError(error) && error.response?.data?.detail;
  if (typeof detalle === 'string') return detalle;
  if (Array.isArray(detalle)) return 'Revise los campos y el intervalo de fechas.';
  return 'No se pudo completar la solicitud. Revise la conexión.';
}

export function parametros(f: Filtros) {
  const p = new URLSearchParams();
  for (const id of f.ids) p.append('departamento_id', String(id));
  if (f.zona) p.set('zona_id', f.zona);
  if (f.punto) p.set('punto_id', f.punto);
  if (f.desde) p.set('desde', f.desde);
  if (f.hasta) p.set('hasta', f.hasta);
  return p.toString();
}

export function useDatos<T>(ruta: string, activo = true, intervalo: number | false = false) {
  return useQuery({
    queryKey: ['central', ruta],
    queryFn: async ({ signal }) => (await api.get<T>(ruta, { signal })).data,
    enabled: activo,
    retry: false,
    refetchInterval: intervalo,
    gcTime: 0,
  });
}

export async function exportar(f: Filtros, formato: 'csv' | 'xlsx') {
  const { data } = await api.get<Blob>(BASE + '/exportar?' + parametros(f) + '&formato=' + formato, {
    responseType: 'blob',
  });
  const link = document.createElement('a');
  link.href = URL.createObjectURL(data);
  link.download = 'movimientos-' + f.desde + '-' + f.hasta + '.' + formato;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

export class Fin extends Error {
  constructor(readonly estado: number) {
    super('Se cerró la conexión');
  }
}

// Los fragmentos de red pueden partir tanto una línea como un carácter UTF-8.
export async function leerFlujo<T = Panel>(
  body: ReadableStream<Uint8Array>,
  recibir: (panel: T) => void,
  pulso?: () => void,
) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let pendiente = '';
  try {
    while (true) {
      // PostgreSQL sin novedades envía un pulso cada 15 s. Reconectar si el proxy se queda en silencio.
      const timer = window.setTimeout(() => {
        void reader.cancel().catch(() => {});
      }, 45000);
      const { value, done } = await reader.read().finally(() => window.clearTimeout(timer));
      if (done) return;
      pendiente += decoder.decode(value, { stream: true });
      const bloques = pendiente.split(/\r?\n\r?\n/);
      pendiente = bloques.pop()!;
      for (const bloque of bloques) {
        const lineas = bloque.split(/\r?\n/);
        const tipo = lineas
          .find((l) => l.startsWith('event:'))
          ?.slice(6)
          .trim();
        const datos = lineas
          .filter((l) => l.startsWith('data:'))
          .map((l) => l.slice(5))
          .join('\n');
        if (tipo === 'fin') throw new Fin(JSON.parse(datos).estado);
        if (tipo === 'panel') recibir(JSON.parse(datos));
        else if (bloque.startsWith(': conectado')) pulso?.();
      }
    }
  } finally {
    await reader.cancel();
  }
}

export async function conectar<T = Panel>(
  query: string,
  signal: AbortSignal,
  recibir: (panel: T) => void,
  base = BASE,
  pulso?: () => void,
) {
  const token = localStorage.getItem('siscap_token');
  if (!token) throw new Fin(401);
  const response = await fetch(api.getUri({ url: base + '/stream?' + query }), {
    signal,
    headers: { Authorization: 'Bearer ' + token, Accept: 'text/event-stream' },
    cache: 'no-store',
  });
  if (!response.ok || !response.body || !response.headers.get('content-type')?.includes('text/event-stream'))
    throw new Fin(response.status);
  await leerFlujo(response.body, recibir, pulso);
}
