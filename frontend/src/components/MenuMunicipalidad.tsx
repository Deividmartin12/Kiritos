import { useEffect, useId, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

const OPCIONES = [
  { rol: 'operador', titulo: 'Operador', detalle: 'Gestiona incidencias: lista, mapa, estado y prioridad' },
  { rol: 'gerente', titulo: 'Gerente', detalle: 'Dashboard de toda la gestión y alta de operadores' },
] as const;

/**
 * Botón "Acceso municipalidad" que despliega las opciones de ingreso por rol.
 * Cierra al hacer clic fuera o al pulsar Escape.
 */
export default function MenuMunicipalidad() {
  const [abierto, setAbierto] = useState(false);
  const raiz = useRef<HTMLDivElement>(null);
  const idPanel = useId();

  useEffect(() => {
    if (!abierto) return;
    const fuera = (e: MouseEvent) => {
      if (!raiz.current?.contains(e.target as Node)) setAbierto(false);
    };
    const tecla = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setAbierto(false);
    };
    document.addEventListener('mousedown', fuera);
    document.addEventListener('keydown', tecla);
    return () => {
      document.removeEventListener('mousedown', fuera);
      document.removeEventListener('keydown', tecla);
    };
  }, [abierto]);

  return (
    <div className="km-menu" ref={raiz}>
      <button
        type="button"
        className="km-btn km-btn-secundario"
        aria-expanded={abierto}
        aria-controls={idPanel}
        onClick={() => setAbierto((v) => !v)}
      >
        <svg className="km-ico" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="3" y="11" width="18" height="10" rx="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" />
        </svg>
        <span className="km-txt-largo">Acceso municipalidad</span>
        <span className="km-txt-corto">Municipalidad</span>
        <svg className={`km-chevron${abierto ? ' km-chevron-abierto' : ''}`} width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <polyline points="6 9 12 15 18 9" />
        </svg>
      </button>
      {abierto && (
        <div id={idPanel} className="km-menu-panel" role="menu">
          <p className="km-menu-titulo">Ingresar como</p>
          {OPCIONES.map((o) => (
            <Link key={o.rol} role="menuitem" className="km-menu-opcion" to={`/municipalidad/login?rol=${o.rol}`}
              onClick={() => setAbierto(false)}>
              <span className="km-menu-nombre">{o.titulo}</span>
              <span className="km-menu-detalle">{o.detalle}</span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
