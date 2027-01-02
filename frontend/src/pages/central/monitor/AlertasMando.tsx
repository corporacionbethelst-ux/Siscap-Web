import { useEffect, useRef, useState } from 'react';
import { Bell, Volume2, VolumeX } from 'lucide-react';
import type { DatosMando } from './Mando';

export function avisos(d: DatosMando, todos: boolean) {
  const ids = new Set<string>();
  for (const x of d.eventos) {
    if (x.prioridad === 'critica') ids.add('critica:' + x.id);
    if (todos && x.vencido) ids.add('vencido:' + x.id);
    if (todos && x.prioridad === 'alta') ids.add('alta:' + x.id);
  }
  for (const g of d.guardias) if (todos || g.nivel === 'central') ids.add(g.nivel + ':' + g.id);
  return ids;
}

function sonar(audio: AudioContext) {
  const tono = audio.createOscillator(),
    volumen = audio.createGain();
  tono.frequency.value = 740;
  const t = audio.currentTime;
  volumen.gain.setValueAtTime(0, t);
  volumen.gain.linearRampToValueAtTime(0.1, t + 0.02);
  volumen.gain.exponentialRampToValueAtTime(0.001, t + 0.36);
  tono.connect(volumen);
  volumen.connect(audio.destination);
  tono.start(t);
  tono.stop(t + 0.38);
}

export default function AlertasMando({ datos, ambito }: { datos?: DatosMando; ambito: string }) {
  const [visual, mostrar] = useState(true);
  const [todos, ampliar] = useState(false);
  const [sonido, activar] = useState(false);
  const [error, fallo] = useState(false);
  const [nota, notificar] = useState('');
  const audio = useRef<AudioContext>();
  const prev = useRef<{ filtro: string; ids: Set<string> }>();
  const filtro = ambito + ':' + todos;
  useEffect(
    () => () => {
      void audio.current?.close();
    },
    [],
  );
  async function alternar() {
    fallo(false);
    if (sonido) {
      activar(false);
      return;
    }
    try {
      const a = (audio.current ??= new AudioContext());
      await a.resume();
      sonar(a);
      activar(true);
    } catch {
      fallo(true);
      activar(false);
    }
  }
  useEffect(() => {
    notificar('');
    if (!datos) return;
    const ids = avisos(datos, todos);
    const previo = prev.current;
    prev.current = { filtro, ids };
    if (!previo || previo.filtro !== filtro) return;
    const altas = [...ids].filter((k) => !previo.ids.has(k));
    if (!altas.length) return;
    if (visual)
      notificar(altas.length === 1 ? 'Nueva alerta en Sala' : altas.length + ' alertas nuevas en Sala');
    if (sonido && audio.current) {
      if (audio.current.state === 'running') sonar(audio.current);
      else {
        activar(false);
        fallo(true);
      }
    }
    const id = window.setTimeout(() => notificar(''), 12000);
    return () => clearTimeout(id);
  }, [datos, filtro, sonido, todos, visual]);
  return (
    <>
      <details className="mo-alertas">
        <summary>
          <Bell />
          Alertas {sonido ? <Volume2 /> : <VolumeX />}
        </summary>
        <div className="mo-opciones">
          <label>
            Activar avisos por
            <select value={todos ? 'todos' : 'rojo'} onChange={(e) => ampliar(e.target.value === 'todos')}>
              <option value="rojo">Críticos y escaladas a Central</option>
              <option value="todos">Todas las señales de riesgo</option>
            </select>
          </label>
          <label>
            <input type="checkbox" checked={visual} onChange={(e) => mostrar(e.target.checked)} /> Mostrar
            aviso emergente
          </label>
          <button type="button" aria-pressed={sonido} onClick={alternar}>
            {sonido ? <Volume2 /> : <VolumeX />}
            {sonido ? 'Silenciar sonido' : 'Activar y probar sonido'}
          </button>
          <small>Solo para novedades en esta vista. Al activar el sonido se emite un tono de prueba.</small>
        </div>
      </details>
      {error && <span role="alert">El navegador bloqueó el audio. Vuelve a activarlo.</span>}
      {visual && nota && datos && (
        <button className="mo-nota" role="alert" onClick={() => notificar('')}>
          {nota} · Cerrar
        </button>
      )}
    </>
  );
}
