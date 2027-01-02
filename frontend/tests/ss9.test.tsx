// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { api } from '../src/services/api';
import Relevos from '../src/pages/sala/gestion/analisis/Relevos';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
const totales = { criticos: 0, vencidos: 0, solicitudes: 0, sin_acuse: 0, casos: 0, hallazgos: 0 };
const parte = { items: [], version: 'primera', totales };
const r = {
  id: '123456789',
  territorio_id: 'n',
  saliente: 'Elena',
  entrega: '2026-04-05T09:00:00Z',
  totales,
  nota: 'Atención al portón',
  parte,
  comparacion: parte,
};
function iniciar(central = false) {
  const abrir = vi.fn();
  const cat = { territorios: [{ nombre: 'Norte', id: 'n', codigo: 'NOR' }], tipos: [] };
  const cliente = new QueryClient();
  const mostrar = (version: number) => (
    <QueryClientProvider client={cliente}>
      <Relevos
        central={central}
        version={version}
        cat={cat}
        base={central ? '/api/central/ss' : '/api/ss'}
        abrir={abrir}
      />
    </QueryClientProvider>
  );
  const { rerender } = render(mostrar(1));
  return { abrir, actualizar: () => rerender(mostrar(2)) };
}
it('Central observa la entrega y el segundo corte sin poder confirmar ni entregar', async () => {
  const lista = { items: [r], hay_mas: false };
  const get = vi.spyOn(api, 'get').mockResolvedValueOnce({ data: lista }).mockResolvedValueOnce({ data: r });
  const post = vi.spyOn(api, 'post');
  const { actualizar } = iniciar(true);
  fireEvent.click(await screen.findByText('Ver parte'));
  await screen.findByText(r.nota);
  expect(screen.queryByText('Preparar parte')).toBeNull();
  expect(screen.queryByText('Confirmar recepción')).toBeNull();
  get.mockResolvedValue({ data: { ...r, entrante: 'Luis', recepcion: '2026-04-05T11:00:00Z' } });
  actualizar();
  await screen.findByText('Recepción · Luis');
  expect(get.mock.calls[0][0]).toContain('/api/central/ss/relevos');
  expect(post).not.toHaveBeenCalled();
});
it('exige el territorio, la nota y la revisión antes de entregar', async () => {
  vi.spyOn(api, 'get').mockImplementation(async (ruta) => ({
    data: ruta.includes('previa') ? parte : { items: [], hay_mas: false },
  }));
  const post = vi.spyOn(api, 'post').mockRejectedValue(new Error('Sin conexión'));
  iniciar();
  await screen.findByText(/No hay relevos/);
  const boton = screen.getByText('Preparar parte') as HTMLButtonElement;
  expect(boton.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Territorio'), { target: { value: 'n' } });
  await waitFor(() => expect(boton.disabled).toBe(false));
  fireEvent.click(boton);
  const enviar = (await screen.findByText('Entregar guardia')) as HTMLButtonElement;
  expect(enviar.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Novedades para la próxima guardia'), {
    target: { value: 'Novedad' },
  });
  expect(enviar.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox'));
  fireEvent.click(enviar);
  await screen.findByRole('alert');
  expect(post.mock.calls[0][1]).toMatchObject({ territorio_id: 'n', nota: 'Novedad', version: 'primera' });
  fireEvent.click(screen.getByRole('checkbox'));
  fireEvent.click(enviar);
  await waitFor(() => expect(post).toHaveBeenCalledTimes(2));
  expect(post.mock.calls[0][1]).toEqual(post.mock.calls[1][1]);
});
it('una novedad posterior invalida la revisión y conserva el parte de entrega', async () => {
  const dato = { ...r, puede_recibir: true };
  const get = vi
    .spyOn(api, 'get')
    .mockResolvedValueOnce({ data: { items: [dato] } })
    .mockResolvedValue({ data: dato });
  const { actualizar } = iniciar();
  fireEvent.click(await screen.findByText('Revisar y recibir'));
  fireEvent.click(await screen.findByRole('checkbox'));
  const boton = screen.getByText('Confirmar recepción') as HTMLButtonElement;
  expect(boton.disabled).toBe(false);
  get.mockResolvedValue({ data: { ...dato, comparacion: { ...parte, version: 'segunda' } } });
  actualizar();
  await screen.findByText('Hubo cambios desde la entrega');
  expect(boton.disabled).toBe(true);
  expect(screen.getByText('Consultar parte original')).toBeTruthy();
});
