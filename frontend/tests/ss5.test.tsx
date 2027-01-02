// @vitest-environment jsdom
import { afterEach, it, expect, vi } from 'vitest';
import { render, screen, cleanup, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import Comunicaciones from '../src/pages/sala/gestion/analisis/Comunicaciones';
import { api } from '../src/services/api';
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function mostrar(exportar: string[], territorios = ['1']) {
  vi.spyOn(api, 'get').mockResolvedValue({
    data: {
      territorios,
      exportar,
      modo: 'simulado',
      destinos: { correo: 'c***@example.invalid', whatsapp: '•••• 0000' },
      suscripciones: [],
      envios: [],
      hay_mas: false,
    },
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Comunicaciones
        base="/api/central/ss"
        central
        cat={{ territorios: [{ id: '1', nombre: 'Norte', codigo: 'N' }], tipos: [] }}
      />
    </QueryClientProvider>,
  );
}
it('restringe la agenda y la suscripción según el territorio', async () => {
  mostrar([], []);
  expect(await screen.findByText(/Necesita el permiso/)).toBeTruthy();
  expect(screen.queryByText('Activar suscripción')).toBeNull();
});
it('requiere permiso de exportación para programar un informe', async () => {
  mostrar([]);
  expect(await screen.findByText(/requiere permiso de exportación/)).toBeTruthy();
  expect(screen.queryByText('Semanal')).toBeNull();
});
it('permite Excel por correo y limita WhatsApp a PDF', async () => {
  mostrar(['1']);
  fireEvent.change(await screen.findByLabelText(/Informe programado/), { target: { value: 'semanal' } });
  expect(screen.getByText('Excel')).toBeTruthy();
  fireEvent.change(screen.getByLabelText(/Canal/), { target: { value: 'whatsapp' } });
  expect(screen.queryByText('Excel')).toBeNull();
  expect(screen.getByText('PDF')).toBeTruthy();
  expect((screen.getByRole('checkbox') as HTMLInputElement).checkValidity()).toBe(false);
});
