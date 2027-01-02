// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { api } from '../src/services/api';
import ControlGuardias, { SeguimientoGuardia } from '../src/pages/sala/gestion/analisis/ControlGuardias';
import Comunicaciones from '../src/pages/sala/gestion/analisis/Comunicaciones';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
const base = '/api/central/ss';
const cat = { territorios: [{ nombre: 'Norte', id: '1', codigo: 'NOR' }], tipos: [] };
const props = { central: true, base, cat };
const accion = { etapa: 'accion' as const, fecha: '2026-01-01T14:00:00Z', texto: 'Recuperado el acceso' };
it('Central requiere una acción previa y permiso para verificarla', async () => {
  const p = { ...props, id: 'x', actualizar: vi.fn(), tarde: true, verificar: true };
  const post = vi.spyOn(api, 'post').mockResolvedValue({ data: {} });
  const { rerender } = render(<SeguimientoGuardia {...p} hitos={[]} />);
  expect(screen.queryByText('Verificar acción')).toBeNull();
  rerender(<SeguimientoGuardia {...p} verificar={false} hitos={[accion]} />);
  expect(screen.getByText(accion.texto)).toBeTruthy();
  expect(screen.queryByText('Verificar acción')).toBeNull();
  rerender(<SeguimientoGuardia {...p} hitos={[accion]} />);
  const btn = screen.getByText('Verificar acción') as HTMLButtonElement;
  expect(btn.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Resultado de la verificación'), {
    target: { value: 'Acceso comprobado' },
  });
  fireEvent.click(btn);
  await waitFor(() => expect(p.actualizar).toHaveBeenCalled());
  expect(post).toHaveBeenCalledWith(
    base + '/relevos/x/verificar',
    expect.objectContaining({ texto: 'Acceso comprobado' }),
  );
});
it('oculta la edición y la descarga mensual sin permisos', async () => {
  vi.spyOn(api, 'get').mockImplementation(async (ruta) => ({
    data: ruta.endsWith('/regla')
      ? { minutos: 12, adicional: 8, editable: false }
      : {
          total: { total: 0, recibidos: 0, tarde: 0, verificadas: 0, escalados: 0 },
          reincidencias: 0,
          exportar: false,
          territorios: [],
        },
  }));
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ControlGuardias {...props} zona="1" volver={vi.fn()} />
    </QueryClientProvider>,
  );
  await screen.findByText(/Se necesita el permiso/);
  expect(await screen.findByText(/Cumplimiento mensual/)).toBeTruthy();
  expect(screen.queryByText('Guardar plazos')).toBeNull();
  expect(screen.queryByText('PDF mensual')).toBeNull();
});
it('requiere activar los avisos de guardia de manera expresa y admite la agenda mensual', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({
    data: {
      territorios: ['1'],
      exportar: ['1'],
      modo: 'simulado',
      destinos: { correo: 'd***@example.invalid' },
      suscripciones: [],
      envios: [],
    },
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Comunicaciones {...props} />
    </QueryClientProvider>,
  );
  const select = (await screen.findByLabelText('Demoras de guardia')) as HTMLSelectElement;
  expect(select.value).toBe('false');
  fireEvent.change(select, { target: { value: 'true' } });
  fireEvent.change(screen.getByLabelText('Informe programado'), { target: { value: 'mensual' } });
  expect(screen.getByText(/el día 1/)).toBeTruthy();
  expect(screen.getByText('Excel')).toBeTruthy();
});
