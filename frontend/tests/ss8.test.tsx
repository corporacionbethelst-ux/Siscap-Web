// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { api } from '../src/services/api';
import Historico from '../src/pages/sala/gestion/analisis/Historico';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
const registro = {
  clase: 'hallazgos',
  id: '12345678',
  estado: 'vinculado',
  prioridad: 'alta',
  territorio_id: 'n',
  tipo_id: 't',
  caso_id: 'abc',
  titulo: 'Acceso',
  codigo: 'SS-ABC',
  fecha: '2026-05-02T14:00:00Z',
};
const respuesta = {
  fecha: registro.fecha,
  casos: 0,
  hallazgos: 1,
  items: [registro],
  responsables: { 7: 'Ana' },
};
function abrirVista(operador = false, datos = respuesta) {
  const abrir = vi.fn();
  const post = vi.spyOn(api, 'post').mockResolvedValue({ data: datos });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Historico
        cat={{ territorios: [{ id: 'n', nombre: 'Norte', codigo: 'N' }], tipos: [] }}
        base={operador ? '/api/ss' : '/api/central/ss'}
        operador={operador}
        inicial={{ desde: '2026-05-01', hasta: '2026-05-07', territorio_id: 'n' }}
        abrir={abrir}
      />
    </QueryClientProvider>,
  );
  return { post, abrir };
}
it('conserva período y zona del tablero, abre el expediente o su reporte', async () => {
  const { post, abrir } = abrirVista();
  fireEvent.click(await screen.findByText('SS-ABC'));
  expect(abrir).toHaveBeenCalledWith(true, 'abc');
  fireEvent.click(screen.getByText('Ver hallazgo'));
  expect(abrir).toHaveBeenCalledWith(false, '12345678');
  expect(post.mock.calls[0].slice(0, 2)).toEqual([
    '/api/central/ss/buscar',
    { clase: 'todos', desde: '2026-05-01', hasta: '2026-05-07', territorio_id: 'n', offset: 0 },
  ]);
});
it('no ofrece el filtro de responsables al operador y valida el período antes de consultar', async () => {
  const { post } = abrirVista(true);
  await screen.findByText('SS-ABC');
  expect(screen.queryByLabelText('Último responsable')).toBeNull();
  fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2023-01-01' } });
  expect(screen.getByRole('alert').textContent).toContain('366');
  expect(screen.queryByText('SS-ABC')).toBeNull();
  expect(post).toHaveBeenCalledTimes(1);
});
it('oculta resultados anteriores si se pierde el acceso al buscar por texto', async () => {
  const { post } = abrirVista();
  await screen.findByText('SS-ABC');
  post.mockRejectedValueOnce(new Error('403'));
  fireEvent.change(screen.getByLabelText('Buscar en el historial'), {
    target: { value: 'texto de ejemplo' },
  });
  await screen.findByRole('alert');
  expect(screen.queryByText('SS-ABC')).toBeNull();
  expect(post.mock.lastCall?.[1]).toMatchObject({ texto: 'texto de ejemplo' });
});
it('reinicia la paginación al elegir otro filtro', async () => {
  const { post } = abrirVista(false, { ...respuesta, hallazgos: 21 });
  fireEvent.click(await screen.findByText('Siguiente'));
  await waitFor(() => expect(post.mock.lastCall?.[1]).toMatchObject({ offset: 20 }));
  fireEvent.change(screen.getByLabelText('Registro'), { target: { value: 'casos' } });
  await waitFor(() => expect(post.mock.lastCall?.[1]).toMatchObject({ clase: 'casos', offset: 0 }));
});
