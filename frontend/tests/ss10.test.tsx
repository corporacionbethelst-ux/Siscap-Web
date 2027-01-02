// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState } from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { api } from '../src/services/api';
import BalanceGuardias, { duracion, inicial } from '../src/pages/sala/gestion/analisis/BalanceGuardias';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
const fecha = '2026-04-03T04:02:00Z';
const datos = {
  fecha,
  minutos: 15,
  exportar: false,
  total: {
    total: 1,
    pendientes: 1,
    demora: 1,
    recibidos: 0,
    a_tiempo: 0,
    proximo: 0,
    media_s: null,
    cumplimiento: null,
  },
  territorios: [],
  cantidad: 1,
  items: [
    {
      id: '1',
      codigo: 'RG-12345678',
      territorio: 'Norte',
      entrega: fecha,
      limite: fecha,
      estado: 'demora',
      demora_s: 90,
    },
  ],
};
function abrirVista(exportar = false) {
  const get = vi.spyOn(api, 'get').mockResolvedValue({ data: { ...datos, exportar } });
  const abrir = vi.fn();
  function Vista() {
    const [f, set] = useState(inicial(''));
    return (
      <BalanceGuardias
        base="/api/central/ss"
        cat={{ territorios: [], tipos: [] }}
        f={f}
        set={set}
        volver={vi.fn()}
        abrir={abrir}
      />
    );
  }
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Vista />
    </QueryClientProvider>,
  );
  return { get, abrir };
}
it('separa la falta de recepciones de una duración cero', () => {
  expect(duracion(null)).toBe('—');
  expect(duracion(0)).toBe('0 s');
  expect(duracion(3670)).toBe('1 h 1 min 10 s');
});
it('sin permiso no se ofrecen exportaciones y el parte se abre por su identificador', async () => {
  const { abrir } = abrirVista();
  await screen.findByText('Exceso · 1 min 30 s');
  expect(screen.queryByText('PDF')).toBeNull();
  expect(screen.queryByText('Excel')).toBeNull();
  fireEvent.click(screen.getByText('Ver parte'));
  expect(abrir).toHaveBeenCalledWith('1');
});
it('filtra el detalle y descarga sin paginar, notificando errores del servidor', async () => {
  const { get } = abrirVista(true);
  await screen.findByText('PDF');
  fireEvent.change(screen.getByLabelText('Estado del detalle'), { target: { value: 'demora' } });
  await waitFor(() => expect(get.mock.lastCall?.[1]?.params).toMatchObject({ estado: 'demora', offset: 0 }));
  get.mockRejectedValueOnce(Error('Sin acceso'));
  fireEvent.click(await screen.findByText('Excel'));
  await screen.findByRole('alert');
  expect(get.mock.lastCall?.[0]).toBe('/api/central/ss/relevos/informe/xlsx');
  expect(get.mock.lastCall?.[1]?.params).not.toHaveProperty('offset');
  expect(get.mock.lastCall?.[1]?.params).toMatchObject({ estado: 'demora' });
});
it('oculta resultados y bloquea descargas al introducir fechas inválidas', async () => {
  const { get } = abrirVista(true);
  await screen.findByText('RG-12345678');
  fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '' } });
  expect(screen.queryByText('RG-12345678')).toBeNull();
  expect(screen.queryByText('Excel')).toBeNull();
  expect(get).toHaveBeenCalledTimes(1);
});
