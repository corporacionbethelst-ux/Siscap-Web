// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { api } from '../src/services/api';
import { vigente, type Kit } from '../src/services/campo';
import { diferencia } from '../src/pages/sala/gestion/analisis/Gerencia';
import Coincidencias from '../src/pages/sala/gestion/Coincidencias';
import Nuevo from '../src/pages/sala/gestion/Nuevo';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  localStorage.clear();
});
it('detiene la sincronización al cambiar de cuenta, salir o caducar la sesión', () => {
  const kit = { token: 'primera', hasta: Date.now() + 60000 } as Kit;
  localStorage.setItem('siscap_token', kit.token);
  expect(vigente(kit)).toBe(true);
  expect(vigente({ ...kit, hasta: Date.now() - 1 })).toBe(false);
  localStorage.setItem('siscap_token', 'otra');
  expect(vigente(kit)).toBe(false);
  localStorage.clear();
  expect(vigente(kit)).toBe(false);
});
it('expresa variaciones de tasas en puntos y mantiene los datos ausentes', () => {
  expect(diferencia(70, 60, '%')).toBe('+10 puntos');
  expect(diferencia(0, null, '%')).toBe('Sin comparación');
  expect(diferencia(180, 240, 's')).toBe('-1 min');
});
it('las coincidencias de Central solo ofrecen consulta', async () => {
  const abrir = vi.fn();
  vi.spyOn(api, 'get').mockResolvedValue({
    data: {
      total: 1,
      items: [
        {
          id: '12345678',
          lugar: 100,
          relato: 70,
          caso_id: 'caso',
          codigo: 'SS-1',
          estado: 'reportado',
          observado: '2026-05-02T00:00:00Z',
        },
      ],
    },
  });
  const enviar = vi.spyOn(api, 'post');
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Coincidencias central id="1" abrir={abrir} />
    </QueryClientProvider>,
  );
  fireEvent.click(await screen.findByText('Ver caso SS-1'));
  expect(abrir).toHaveBeenCalledWith(true, 'caso');
  expect(enviar).not.toHaveBeenCalled();
});
it('mantiene el texto cuando no hay espacio local y abre una nueva captura solo al guardar', async () => {
  const ir = vi.fn();
  const registrar = vi.fn().mockRejectedValueOnce(Error('Sin espacio')).mockResolvedValue(undefined);
  const item = { id: 'n', codigo: 'N', nombre: 'Norte' };
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Nuevo cat={{ territorios: [item], tipos: [item] }} ir={ir} registrar={registrar} />
    </QueryClientProvider>,
  );
  fireEvent.change(screen.getByLabelText(/Tipo/), { target: { value: 'n' } });
  fireEvent.change(screen.getByLabelText('Descripción'), { target: { value: 'Candado roto' } });
  fireEvent.change(screen.getByLabelText('Referencia del lugar'), { target: { value: 'Patio 8' } });
  fireEvent.click(screen.getByText('Registrar hallazgo'));
  await screen.findByText('Sin espacio');
  expect(ir).not.toHaveBeenCalled();
  expect((screen.getByLabelText('Descripción') as HTMLTextAreaElement).value).toBe('Candado roto');
  fireEvent.click(screen.getByText('Registrar hallazgo'));
  await waitFor(() => expect(ir).toHaveBeenCalledWith('nuevo'));
});
