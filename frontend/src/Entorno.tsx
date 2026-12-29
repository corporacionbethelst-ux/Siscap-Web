import { useQuery } from '@tanstack/react-query';
import { api } from './services/api';

const entornos = {
  production: ['Producción', '#9a3412'],
  development: ['Desarrollo', '#334155'],
  test: ['Pruebas', '#075985'],
  copia: ['Pruebas · Copia restaurada', '#075985'],
} as const;

export function Entorno() {
  const { data } = useQuery({
    queryKey: ['entorno'],
    queryFn: async () => (await api.get<{ entorno: keyof typeof entornos }>('/api/auth/entorno')).data,
    staleTime: Infinity,
  });
  const [nombre, color] = (data && entornos[data.entorno]) || ['Entorno sin verificar', '#475569'];
  return (
    <div
      style={{ background: color }}
      className="text-center text-xs font-semibold py-1 text-white tracking-wide"
    >
      {nombre}
    </div>
  );
}
