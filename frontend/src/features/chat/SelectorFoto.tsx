/**
 * SelectorFoto — permite elegir una imagen del dispositivo,
 * muestra vista previa y permite quitarla antes de enviar.
 */
import { useRef } from 'react';

interface Props {
  fotoPrevia: string | null;
  fotoNombre: string | null;
  onSeleccionar: (dataUrl: string, nombre: string) => void;
  onQuitar: () => void;
}

export default function SelectorFoto({ fotoPrevia, fotoNombre, onSeleccionar, onQuitar }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);

  function abrirSelector() {
    inputRef.current?.click();
  }

  function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
    const archivo = e.target.files?.[0];
    if (!archivo) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      const result = ev.target?.result;
      if (typeof result === 'string') {
        onSeleccionar(result, archivo.name);
      }
    };
    reader.readAsDataURL(archivo);
    // Limpiar el input para permitir seleccionar el mismo archivo de nuevo
    e.target.value = '';
  }

  return (
    <>
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        style={{ display: 'none' }}
        onChange={handleChange}
        aria-label="Seleccionar fotografía"
      />

      {fotoPrevia ? (
        <div className="foto-previa-contenedor">
          <img src={fotoPrevia} alt={fotoNombre ?? 'Vista previa'} className="foto-previa-img" />
          <button
            type="button"
            className="foto-previa-quitar"
            onClick={onQuitar}
            aria-label="Quitar fotografía seleccionada"
            title="Quitar fotografía"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
          <span className="foto-previa-nombre">{fotoNombre}</span>
        </div>
      ) : (
        <button
          type="button"
          className="btn-accion-chat"
          onClick={abrirSelector}
          aria-label="Adjuntar fotografía"
          title="Adjuntar fotografía"
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <rect x="3" y="3" width="18" height="18" rx="3" ry="3" />
            <circle cx="8.5" cy="8.5" r="1.5" />
            <polyline points="21 15 16 10 5 21" />
          </svg>
        </button>
      )}
    </>
  );
}
