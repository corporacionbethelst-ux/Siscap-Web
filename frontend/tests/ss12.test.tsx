// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, fireEvent, waitFor } from '@testing-library/react';
import Mando, { type DatosMando, type Incidente } from '../src/pages/central/monitor/Mando';
import AlertasMando, { avisos } from '../src/pages/central/monitor/AlertasMando';
import { agrupar } from '../src/pages/central/monitor/MapaMando';
import * as monitor from '../src/pages/central/monitor/useMonitor';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
const totales = {
  activos: 1,
  criticos: 1,
  altos: 0,
  vencidos: 0,
  demoras: 0,
  escaladas: 0,
  proximas: 0,
  incumplimientos: 0,
};
const incidente: Incidente = {
  tipo: 'hallazgos',
  territorio_id: 'n',
  codigo: 'H-0001',
  tipo_id: 't',
  prioridad: 'critica',
  estado: 'pendiente',
  vencido: false,
  id: '1',
  punto: [8, -62],
};
const cero = { hallazgos: 0, casos: 0, cierres: 0, recepciones: 0 };
const datos: DatosMando = {
  alcance: {
    territorios: [{ nombre: 'Norte', id: 'n', codigo: 'N', gps: true, escalar: false, evidencias: false }],
    tipos: [{ nombre: 'Falla', id: 't', codigo: 't' }],
  },
  riesgo: 'rojo',
  total: totales,
  ranking: [{ nombre: 'Norte', id: 'n', riesgo: 'rojo', ...totales }],
  exportar: false,
  eventos: [incidente],
  guardias: [],
  comparacion: ['Día', 'Semana', 'Mes'].map((periodo, i) => ({
    periodo,
    desde: '2027-01-02T04:00:00Z',
    anterior: '2027-01-01T04:00:00Z',
    actual: { ...cero, casos: i + 10 },
    previo: cero,
  })),
};
it('agrupa posiciones coincidentes sin inventar puntos para registros sin GPS', () => {
  const grupos = agrupar([incidente, { ...incidente, id: '2' }, { ...incidente, id: '3', punto: undefined }]);
  expect(grupos.size).toBe(1);
  expect(grupos.get('8,-62')?.length).toBe(2);
});
it('separa las señales críticas de los otros avisos', () => {
  const d = { ...datos, eventos: [incidente, { ...incidente, id: '2', prioridad: 'media', vencido: true }] };
  expect([...avisos(d, false)]).toEqual(['critica:1']);
  expect(avisos(d, true).has('vencido:2')).toBe(true);
});
it('solo avisa por novedades del mismo ámbito y silencia el audio al entrar', () => {
  const audio = vi.fn();
  vi.stubGlobal('AudioContext', audio);
  const { rerender } = render(<AlertasMando ambito="" datos={datos} />);
  expect(screen.queryByRole('alert')).toBeNull();
  rerender(<AlertasMando ambito="Norte" datos={{ ...datos, eventos: [] }} />);
  expect(screen.queryByRole('alert')).toBeNull();
  rerender(<AlertasMando ambito="Norte" datos={datos} />);
  expect(screen.getByText(/Nueva alerta/)).toBeTruthy();
  rerender(<AlertasMando ambito="Norte" datos={{ ...datos }} />);
  expect(screen.queryByRole('alert')).toBeNull();
  expect(audio).not.toHaveBeenCalled();
});
it('permite explorar el mapa y comparar sin mostrar descargas sin permiso', async () => {
  const hook = vi.spyOn(monitor, 'useMonitor').mockReturnValue({ datos, estado: 'En vivo' });
  const vista = <Mando inicial="" volver={vi.fn()} />;
  const { rerender } = render(vista);
  expect(screen.queryByText('PDF')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: /en esta celda/ }));
  expect(screen.getByText('Quitar filtro del mapa')).toBeTruthy();
  fireEvent.click(screen.getByText('Mes'));
  expect(screen.getByText('+12')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: /Norte.*por guardias/ }));
  await waitFor(() => expect(hook).toHaveBeenLastCalledWith('territorio_id=n', '/api/central/ss/mando', 0));
  hook.mockReturnValue({ estado: 'Sin acceso' });
  rerender(<QueryClientProvider client={new QueryClient()}>{vista}</QueryClientProvider>);
  expect(screen.queryByText(/H-0001/)).toBeNull();
  expect(screen.getByText(/Acceso al centro de mando/)).toBeTruthy();
});
