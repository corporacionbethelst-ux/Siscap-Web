import { useQuery, useQueryClient } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import { useRef, useState } from 'react';
import { toast } from 'sonner';
import { api } from './api';

export type Item = { id: string; codigo: string; nombre: string };
export type Catalogos = { territorios: Item[]; tipos: Item[]; publicar?: string[]; exportar?: string[] };
export type Campo = {
  etiqueta: string;
  tipo: 'texto' | 'numero' | 'fecha' | 'lista' | 'booleano';
  requerido: boolean;
  opciones: string[];
  minimo: number | null;
  maximo: number | null;
};
export type Formato = { id: string; numero: number; publicada: string; campos: Campo[]; foto: boolean };
export type Foto = { id: string; bytes: number };
export type Fotos = { evidencias?: Foto[]; evidencias_restringidas?: boolean };
export type Base = {
  id: string;
  territorio_id: string;
  tipo_id: string;
  estado: string;
  prioridad: string;
  limite_atencion?: string;
};
export type Hallazgo = Base &
  Fotos & {
    recibido: string;
    observado: string;
    resumen: string;
    relato: string;
    ubicacion: string;
    caso_id?: string;
    latitud?: number;
    longitud?: number;
    precision_m?: number;
    historial?: Cambio[];
  };
export type Ciclo = {
  id: string;
  numero: number;
  inicio: string;
  primera_atencion?: string;
  resolucion?: string;
  cierre?: string;
  limite_atencion: string;
  limite_resolucion: string;
};
export type Caso = Base & { titulo: string; codigo: string; revision: number };
export type Fila = Caso & Ciclo & { responsable_id?: number };
export type Cambio = {
  accion: string;
  instante: string;
  actor_id?: number;
  caso_id?: string;
  hallazgo_id?: string;
  motivo?: string;
  cambio?: { prioridad?: string; responsable_id?: number; estado?: string };
};
export type Expediente = Caso & {
  formato?: Formato;
  ciclos: Ciclo[];
  hallazgos: Hallazgo[];
  historial: Cambio[];
  nombres: Record<number, string>;
  asignaciones: { ciclo_id: string; responsable_id: number; fin?: string; aceptada?: string }[];
  respuestas: (Fotos & {
    id: string;
    ciclo_id: string;
    version: number;
    campos?: Campo[];
    fecha: string;
    autor_id: number;
    contenido: Record<string, string>;
  })[];
};
export type Panel = {
  hallazgos: Hallazgo[];
  casos?: Fila[];
  totales?: Record<string, number>;
  hay_mas: boolean;
  ultimos_cambios?: Cambio[];
  nombres?: Record<number, string>;
};
export type Vista = 'bandeja' | 'nuevo' | 'caso' | 'hallazgo';
export type Ir = (vista: Vista, id?: string) => void;
export const prioridad = ['critica', 'alta', 'media', 'baja'];
export const nombres: Record<string, string> = {
  critica: 'Crítica',
  alta: 'Alta',
  media: 'Media',
  baja: 'Baja',
  reportado: 'Reportado',
  en_verificacion: 'En verificación',
  en_atencion: 'En atención',
  resuelto: 'Resuelto',
  cerrado: 'Cerrado',
  pendiente: 'Por verificar',
  vinculado: 'Vinculado',
  descartado: 'Descartado',
  reportar: 'Hallazgo recibido',
  abrir: 'Caso abierto',
  verificar: 'Verificación iniciada',
  vincular: 'Reporte vinculado',
  desvincular: 'Vínculo corregido',
  asignar: 'Responsable asignado',
  aceptar: 'Atención aceptada',
  resolver: 'Solución registrada',
  devolver: 'Devuelto a atención',
  cerrar: 'Cierre validado',
  reabrir: 'Caso reabierto',
  descartar: 'Reporte descartado',
  escalar: 'Solicitud de Central',
  acusar: 'Recepción confirmada',
  responder: 'Respuesta de Sala',
  REPORTANTE_SS: 'Reportante',
  OPERADOR_SS: 'Operador',
  SUPERVISOR_SS: 'Supervisor',
};
export const corto = (id: string) => 'H-' + id.slice(0, 8).toUpperCase();
export const nombre = (lista: Item[], id: string) =>
  lista.find((x) => x.id === id)?.nombre ?? 'Sin clasificar';
export const fecha = (t: string) =>
  new Date(t).toLocaleString('es-VE', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
export function plazo(limite?: string, ahora = Date.now()) {
  if (!limite) return null;
  const delta = new Date(limite).getTime() - ahora;
  const mins = Math.ceil(Math.abs(delta) / 60000);
  const texto = mins < 60 ? mins + ' min' : Math.floor(mins / 60) + ' h ' + (mins % 60) + ' min';
  return { vencido: delta < 0, texto: delta < 0 ? 'Vencido hace ' + texto : 'Restan ' + texto };
}
export function mensaje(e: unknown) {
  if (isAxiosError(e)) {
    if (!e.response) return 'No hay conexión. Conserva el formulario y vuelve a intentarlo.';
    if (e.response.status === 413) return 'Las fotos superan el tamaño permitido.';
    const d = e.response.data?.detail;
    if (typeof d === 'string') return d;
  }
  return 'No se pudo completar la operación. Intenta nuevamente.';
}
export function useSala<T>(ruta: string, intervalo = 0) {
  return useQuery({
    queryKey: ['ss', ruta],
    queryFn: async ({ signal }) => (await api.get<T>('/api/ss/' + ruta, { signal, timeout: 15000 })).data,
    enabled: !!ruta,
    refetchInterval: intervalo || false,
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: intervalo > 0,
  });
}
export function uuid() {
  const datos = crypto.getRandomValues(new Uint8Array(16));
  datos[6] = (datos[6] & 15) | 64;
  datos[8] = (datos[8] & 63) | 128;
  return Array.from(
    datos,
    (b, i) => ([4, 6, 8, 10].includes(i) ? '-' : '') + b.toString(16).padStart(2, '0'),
  ).join('');
}
export function useEnviar(ir: Ir) {
  const cache = useQueryClient();
  const anterior = useRef({ firma: '', clave: '' });
  const enviando = useRef(false);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const [conflicto, setConflicto] = useState(false);
  async function enviar(ruta: string, datos: Record<string, unknown>, destino: Vista) {
    if (enviando.current || conflicto) return;
    enviando.current = true;
    setOcupado(true);
    setError('');
    try {
      const firma = JSON.stringify([ruta, datos]);
      if (anterior.current.firma !== firma) anterior.current = { firma, clave: uuid() };
      const { data } = await api.post<{ id: string; codigo?: string }>(
        '/api/ss/' + ruta,
        { ...datos, clave: anterior.current.clave },
        { timeout: 35000 },
      );
      toast.success((data.codigo ?? corto(data.id)) + ' · Cambios guardados');
      await cache.invalidateQueries({ queryKey: ['ss'] });
      ir(destino, data.id);
    } catch (e) {
      setError(mensaje(e));
      setConflicto(isAxiosError(e) && e.response?.status === 409);
    } finally {
      enviando.current = false;
      setOcupado(false);
    }
  }
  return { enviar, ocupado, error, conflicto };
}
