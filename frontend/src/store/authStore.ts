import { create } from 'zustand';
import { login as apiLogin, getMe, logout as apiLogout } from '../services/api';
import type { Area } from '../config/departamentos';
import type { Sesion } from '../services/sesion';
import { toast } from 'sonner';
import { isAxiosError } from 'axios';

export interface User {
  id: number;
  usuario: string;
  nombre_completo: string;
  rol:
    | 'ADMIN'
    | 'OPERADOR'
    | 'OBSERVADOR_SALA'
    | 'GESTOR_CENTRAL'
    | 'REPORTANTE_SS'
    | 'OPERADOR_SS'
    | 'SUPERVISOR_SS';
  estatus: string;
  departamento_id: number;
  departamento: Area;
}

interface AuthState {
  user: User | null;
  sesionActiva: Sesion | null;
  isLoading: boolean;
  isChecking: boolean;
  login: (username: string, password: string, nueva?: string) => Promise<User>;
  logout: () => void;
  checkAuth: () => Promise<void>;
  setSesionActiva: (sesion: Sesion) => void;
  cerrarSesion: () => void;
}

let revision = 0;
const desconectado = { user: null, sesionActiva: null, isChecking: false, isLoading: false };
export const useAuthStore = create<AuthState>((set, get) => ({
  ...desconectado,
  isChecking: true,
  login: async (username, password, nueva) => {
    const actual = ++revision;
    set({ isLoading: true });
    try {
      await apiLogin(username, password, nueva);
      const user: User = await getMe();
      if (actual !== revision) throw new Error('Sesión reemplazada');
      set({ ...desconectado, user });
      toast.success(`Bienvenido, ${user.nombre_completo}`);
      return user;
    } catch (error) {
      if (actual === revision) {
        apiLogout();
        set(desconectado);
        const detalle = isAxiosError(error) && error.response?.data?.detail;
        toast.error(typeof detalle === 'string' ? detalle : 'Error al iniciar sesión');
      }
      throw error;
    }
  },
  logout: () => {
    revision++;
    apiLogout();
    set(desconectado);
    toast.info('Sesión cerrada correctamente');
  },
  checkAuth: async () => {
    const actual = ++revision;
    if (!localStorage.getItem('siscap_token')) return set(desconectado);
    try {
      const user: User = await getMe();
      if (actual !== revision) return;
      const anterior = get().user;
      const misma =
        anterior?.id === user.id &&
        anterior.departamento_id === user.departamento_id &&
        anterior.rol === user.rol;
      set({ user, isChecking: false, sesionActiva: misma ? get().sesionActiva : null });
    } catch {
      if (actual !== revision) return;
      apiLogout();
      set(desconectado);
    }
  },
  setSesionActiva: (sesion) => {
    set({ sesionActiva: sesion });
    toast.success(`Turno abierto: ${sesion.turno_nombre}`);
  },
  cerrarSesion: () => {
    set({ sesionActiva: null });
    toast.info('Turno cerrado');
  },
}));
