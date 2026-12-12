import { Link } from 'react-router-dom';

/** Botón "Acceso municipalidad" de la portada: lleva al login de los trabajadores. */
export default function MenuMunicipalidad() {
  return (
    <Link to="/municipalidad/login" className="km-btn km-btn-secundario">
      <svg className="km-ico" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="3" y="11" width="18" height="10" rx="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" />
      </svg>
      <span className="km-txt-largo">Acceso municipalidad</span>
      <span className="km-txt-corto">Municipalidad</span>
    </Link>
  );
}
