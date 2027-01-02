// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, fireEvent, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../src/services/api';
import Seguimiento, { recuperar } from '../src/pages/sala/gestion/analisis/Seguimiento';

const cat = { territorios: [{ nombre: 'Norte', id: 'N', codigo: 'NOR' }], tipos: [] };
const solicitud = {
  id: 'origen',
  caso_id: 'caso',
  codigo: 'SS-2',
  territorio_id: 'N',
  tipo_id: 'T',
  prioridad: 'alta',
  ciclo: 1,
  estado: 'sin_acuse',
  pasos: [{ autor: 9, fecha: '2026-05-30T10:00:00Z', nota: 'Comprobar acceso', accion: 'escalar' }],
};
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  localStorage.clear();
});
function montar(central: boolean, estado = 'sin_acuse') {
  const abrir = vi.fn();
  vi.spyOn(api, 'get').mockResolvedValue({
    data: {
      totales: { activas: 1 },
      ahora: 1,
      nombres: { 9: 'Gestión Central' },
      items: [{ ...solicitud, estado }],
    },
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Seguimiento base={central ? '/api/central/ss' : '/api/ss'} central={central} cat={cat} abrir={abrir} />
    </QueryClientProvider>,
  );
  return abrir;
}
it('descarta una vista de un territorio retirado', () => {
  const f = { territorio_id: 'N', tipo_id: '', prioridad: 'alta', grupo: 'vencidos', minutos: '30' };
  localStorage.setItem('clave', JSON.stringify(f));
  expect(recuperar('clave', cat)).toEqual(f);
  expect(recuperar('clave', { territorios: [], tipos: [] }).territorio_id).toBe('');
});
it('Central puede consultar sin confirmar en nombre de Sala', async () => {
  const abrir = montar(true);
  await screen.findByText('Comprobar acceso');
  expect(screen.queryByText('Confirmar recepción')).toBeNull();
  fireEvent.click(screen.getByText('Ver caso'));
  expect(abrir).toHaveBeenCalledWith(true, 'caso');
});
it('Sala debe confirmar y reutiliza la clave tras un corte', async () => {
  const post = vi.spyOn(api, 'post').mockRejectedValue(new Error('Corte'));
  montar(false);
  fireEvent.click(await screen.findByText('Confirmar recepción'));
  await screen.findByRole('alert');
  fireEvent.click(screen.getByText('Confirmar recepción'));
  await waitFor(() => expect(post).toHaveBeenCalledTimes(2));
  expect(post.mock.calls[0][0]).toBe('/api/ss/casos/caso/solicitudes/origen');
  expect(post.mock.calls[0][1]).toEqual(post.mock.calls[1][1]);
});
it('una respuesta en blanco no se envía', async () => {
  montar(false, 'recibidas');
  const boton = (await screen.findByText('Enviar respuesta')) as HTMLButtonElement;
  expect(boton.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Respuesta a Central'), { target: { value: 'Área revisada' } });
  expect(boton.disabled).toBe(false);
});
