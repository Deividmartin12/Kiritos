/**
 * Números de emergencia recomendados para una incidencia, con enlace para llamar.
 * Debajo, el directorio completo (plegado).
 */
import { useId } from 'react';
import { ChevronDown, MessageCircle, Phone, TriangleAlert } from 'lucide-react';
import type { Severidad, TipoIncidencia } from '../../types';
import { directorioPorGrupo, recomendarContactos, type Contacto } from './directorio';
import './contactos.css';

function FilaContacto({ contacto, destacado = false }: { contacto: Contacto; destacado?: boolean }) {
  return (
    <li className={`ct-fila${destacado ? ' ct-fila-destacada' : ''}`}>
      <a className="ct-llamar" href={`tel:${contacto.tel}`} aria-label={`Llamar a ${contacto.nombre}, ${contacto.numero}`}>
        <span className="ct-icono" aria-hidden="true"><Phone size={destacado ? 16 : 14} /></span>
        <span className="ct-texto">
          <span className="ct-nombre">{contacto.nombre}</span>
          {destacado && contacto.descripcion && <span className="ct-desc">{contacto.descripcion}</span>}
        </span>
        <span className="ct-numero">{contacto.numero}</span>
      </a>
      {contacto.whatsapp && (
        <a className="ct-wsp" href={`https://wa.me/${contacto.whatsapp}`} target="_blank" rel="noopener noreferrer"
          aria-label={`Escribir por WhatsApp a ${contacto.nombre}`} title="WhatsApp">
          <MessageCircle size={15} aria-hidden="true" />
        </a>
      )}
    </li>
  );
}

export interface TarjetaContactosProps {
  tipo: TipoIncidencia;
  severidad?: Severidad;
  ubicacion?: { lat: number; lon: number } | null;
  /** Título de la tarjeta. */
  titulo?: string;
  /** Sin el aviso de peligro y con menos espacio (barra lateral del mapa). */
  compacta?: boolean;
}

export default function TarjetaContactos({ tipo, severidad, ubicacion, titulo = 'Números de emergencia', compacta = false }: TarjetaContactosProps) {
  const { principales, enZona, distrito } = recomendarContactos(tipo, severidad, ubicacion);
  const idTitulo = useId();
  return (
    <section className={`ct-tarjeta${compacta ? ' ct-compacta' : ''}`} aria-labelledby={idTitulo}>
      <h3 id={idTitulo} className="ct-titulo">{titulo}</h3>
      {!compacta && (
        <p className="ct-aviso">
          <TriangleAlert size={14} aria-hidden="true" />
          Si hay personas en peligro, llama ahora: el reporte no reemplaza una llamada de emergencia.
        </p>
      )}
      <ul className="ct-lista">
        {principales.map((x) => <FilaContacto key={x.id} contacto={x} destacado />)}
      </ul>
      {distrito && <p className="ct-nota">{distrito.nombre}: elegido por tu ubicación aproximada.</p>}
      {!enZona && <p className="ct-nota">Estás lejos de Chiclayo: se muestran solo los números nacionales.</p>}
      <details className="ct-todos">
        <summary>
          Ver todos los números <ChevronDown size={14} aria-hidden="true" className="ct-chevron" />
        </summary>
        {directorioPorGrupo().map((g) => (
          <div key={g.grupo} className="ct-grupo">
            <h4 className="ct-grupo-titulo">{g.titulo}</h4>
            <ul className="ct-lista">
              {g.contactos.map((x) => <FilaContacto key={x.id} contacto={x} />)}
            </ul>
          </div>
        ))}
        <p className="ct-fuente">
          Fuentes: Municipalidad Provincial de Chiclayo, INDECI y directorios institucionales.
        </p>
      </details>
    </section>
  );
}
