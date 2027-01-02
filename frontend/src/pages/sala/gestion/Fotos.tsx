import { useEffect, useRef, useState } from 'react';
import { Camera, ImagePlus, Lock, X } from 'lucide-react';
import { api } from '../../../services/api';
import { mensaje, type Fotos } from '../../../services/gestionSala';

async function reducir(archivo: File) {
  if (archivo.size > 15 * 1024 ** 2 || !['image/jpeg', 'image/png', 'image/webp'].includes(archivo.type))
    throw Error('Elige una imagen JPEG, PNG o WebP de hasta 15 MB.');
  const url = URL.createObjectURL(archivo);
  try {
    const imagen = new Image();
    imagen.src = url;
    await imagen.decode();
    const escala = Math.min(1, 1600 / Math.max(imagen.width, imagen.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(imagen.width * escala));
    canvas.height = Math.max(1, Math.round(imagen.height * escala));
    const ctx = canvas.getContext('2d')!;
    ctx.fillStyle = 'white';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(imagen, 0, 0, canvas.width, canvas.height);
    for (const calidad of [0.85, 0.7, 0.55]) {
      const foto = canvas.toDataURL('image/jpeg', calidad).split(',')[1];
      if (foto && foto.length <= 2000000) return foto;
    }
    throw Error('Elige una imagen más pequeña.');
  } finally {
    URL.revokeObjectURL(url);
  }
}
export function Adjuntar({
  fotos,
  cambiar,
  procesando,
}: {
  fotos: string[];
  cambiar: (valor: string[]) => void;
  procesando: (v: boolean) => void;
}) {
  const [error, fallo] = useState('');
  const [ocupado, set] = useState(false);
  const camara = useRef<HTMLInputElement>(null);
  const archivos = useRef<HTMLInputElement>(null);
  async function cargar(input: HTMLInputElement) {
    const lista = Array.from(input.files ?? []);
    input.value = '';
    if (!lista.length || ocupado) return;
    if (lista.length + fotos.length > 3) {
      fallo('Admite hasta tres fotos por registro.');
      return;
    }
    set(true);
    procesando(true);
    fallo('');
    try {
      const nuevas = [];
      for (const a of lista) nuevas.push(await reducir(a));
      cambiar([...fotos, ...nuevas]);
    } catch (e) {
      fallo(e instanceof Error ? e.message : 'No se pudo leer la foto.');
    } finally {
      set(false);
      procesando(false);
    }
  }
  return (
    <section className="adjuntos">
      <h3>Fotografías privadas · {fotos.length}/3</h3>
      <p>Opcionales. JPEG, PNG o WebP de hasta 15 MB por foto.</p>
      <input
        hidden
        ref={camara}
        type="file"
        accept="image/*"
        capture="environment"
        onChange={(e) => cargar(e.target)}
      />
      <input
        hidden
        multiple
        ref={archivos}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        onChange={(e) => cargar(e.target)}
      />
      <div className="linea">
        <button
          type="button"
          disabled={ocupado || fotos.length === 3}
          onClick={() => camara.current?.click()}
        >
          <Camera />
          Tomar foto
        </button>
        <button
          type="button"
          disabled={ocupado || fotos.length === 3}
          onClick={() => archivos.current?.click()}
        >
          <ImagePlus />
          Elegir fotos
        </button>
      </div>
      {ocupado && <small role="status">Preparando fotografía…</small>}
      {error && <p role="alert">{error}</p>}
      <div className="linea">
        {fotos.map((f, i) => (
          <button
            key={i}
            type="button"
            className="mini"
            aria-label={'Quitar foto ' + (i + 1)}
            disabled={ocupado}
            onClick={() => cambiar(fotos.filter((_, j) => i !== j))}
          >
            <img src={'data:image/jpeg;base64,' + f} alt="Vista previa" />
            <X />
          </button>
        ))}
      </div>
    </section>
  );
}
export function Galeria({ datos, central = false }: { datos: Fotos; central?: boolean }) {
  const [foto, ver] = useState('');
  const [error, fallo] = useState('');
  const [espera, set] = useState(false);
  const dialogo = useRef<HTMLDialogElement>(null);
  const peticion = useRef<AbortController>();
  useEffect(
    () => () => {
      peticion.current?.abort();
    },
    [],
  );
  useEffect(() => {
    if (foto) dialogo.current?.showModal();
    return () => {
      if (foto) URL.revokeObjectURL(foto);
    };
  }, [foto]);
  async function abrir(id: string) {
    set(true);
    fallo('');
    const control = new AbortController();
    peticion.current = control;
    try {
      const r = await api.get<Blob>((central ? '/api/central/ss' : '/api/ss') + '/evidencias/' + id, {
        responseType: 'blob',
        signal: control.signal,
        timeout: 15000,
      });
      if (!control.signal.aborted) ver(URL.createObjectURL(r.data));
    } catch (e) {
      fallo(mensaje(e));
    } finally {
      set(false);
    }
  }
  return (
    <div className="linea">
      {datos.evidencias?.map((f, i) => (
        <button key={f.id} type="button" disabled={espera} onClick={() => abrir(f.id)}>
          <Lock />
          Ver foto {i + 1}
        </button>
      ))}
      {datos.evidencias_restringidas && <small>Fotografías de acceso restringido</small>}
      {error && <p role="alert">{error}</p>}
      {foto && (
        <dialog ref={dialogo} onClose={() => ver('')} aria-label="Evidencia privada">
          <button autoFocus onClick={() => dialogo.current?.close()}>
            <X />
            Cerrar
          </button>
          <img src={foto} alt="Evidencia privada" />
        </dialog>
      )}
    </div>
  );
}
