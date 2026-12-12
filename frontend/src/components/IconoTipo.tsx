import { Construction, TriangleAlert, Waves, type LucideProps } from 'lucide-react';
import type { TipoIncidencia } from '../types';

const ICONOS = {
  inundacion: Waves,
  atoro:      Construction,
  otro:       TriangleAlert,
} satisfies Record<TipoIncidencia, React.ComponentType<LucideProps>>;

/** Ícono Lucide del tipo de incidencia (hereda el color del texto). */
export default function IconoTipo({ tipo, size = 16, ...resto }: { tipo: TipoIncidencia } & LucideProps) {
  const Icono = ICONOS[tipo];
  return <Icono size={size} aria-hidden="true" {...resto} />;
}
