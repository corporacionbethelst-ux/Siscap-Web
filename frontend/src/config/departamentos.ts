import { useParams } from 'react-router-dom';
import type { User } from '../store/authStore';

export type Estado = 'activo' | 'proximamente' | 'inactivo';
export interface Area {
  id: number;
  nombre: string;
  codigo: string;
  descripcion: string | null;
  color: string | null;
  estado: Estado;
  orden: number;
  tipo: 'operativo' | 'observacion' | 'central';
}

export const DPP = '/dept/proteccion-prevencion';
export const SALA = '/dept/sala-situacional';
export const GESTION_SS = SALA + '/gestion';
export const gestionaSala = (u: User) =>
  u.departamento.codigo === 'SS' && ['REPORTANTE_SS', 'OPERADOR_SS', 'SUPERVISOR_SS'].includes(u.rol);
export const CENTRAL = '/dept/central';

export const modulos = [
  {
    codigo: 'DPP',
    nombre: 'Departamento de Protección y Prevención',
    tipo: 'operativo',
    ruta: DPP,
    descripcion:
      'Gestione los turnos y registre los accesos de personal, materiales y visitantes en cada punto de control.',
  },
  {
    codigo: 'SS',
    nombre: 'Departamento de Sala Situacional',
    tipo: 'observacion',
    ruta: SALA,
    descripcion:
      'Supervise los puntos, turnos y movimientos de las áreas autorizadas en una vista de solo lectura.',
  },
  {
    codigo: 'CENTRAL',
    nombre: 'Departamento Central',
    tipo: 'central',
    ruta: CENTRAL,
    descripcion:
      'Compare la actividad de los departamentos en tiempo real, gestione permisos y consulte la auditoría.',
  },
] as const;

export function rutaArea(area: Area) {
  return modulos.find((m) => m.codigo === area.codigo)?.ruta ?? '/dept/' + area.id;
}

export const esCentral = (rol?: string) => rol === 'ADMIN' || rol === 'GESTOR_CENTRAL';

export function inicio(user: User) {
  if (gestionaSala(user)) return GESTION_SS;
  if (user.rol === 'GESTOR_CENTRAL') return CENTRAL;
  if (user.rol === 'OBSERVADOR_SALA') return SALA;
  return rutaArea(user.departamento);
}

export function permite(user: User, ruta: string) {
  const [, prefijo, id, pagina] = ruta.split('/');
  if (prefijo !== 'dept') return false;
  const raiz = '/dept/' + id;
  if (raiz === CENTRAL && pagina === 'sala' && user.rol !== 'GESTOR_CENTRAL') return false;
  if (raiz === CENTRAL && pagina === 'usuarios' && user.rol !== 'ADMIN') return false;
  if (raiz === CENTRAL) return esCentral(user.rol) && !ruta.slice(CENTRAL.length + 1).includes('/');
  if (ruta === GESTION_SS) return gestionaSala(user);
  if (raiz === SALA) return !pagina && (user.rol === 'ADMIN' || user.rol === 'OBSERVADOR_SALA');
  if (user.rol !== 'ADMIN' && user.rol !== 'OPERADOR') return false;
  if (pagina && !/^[a-z-]+$/.test(pagina)) return false;
  if ((pagina === 'admin' || pagina === 'importacion') && user.rol !== 'ADMIN') return false;
  return raiz === rutaArea(user.departamento);
}

export function useRutaOperativa() {
  const { deptoId } = useParams();
  return '/dept/' + deptoId;
}
