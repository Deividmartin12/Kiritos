/** Conecta el panel a los avisos en vivo mientras el componente esté montado. */
import { useEffect, useRef, useState } from 'react';
import { conectarAvisosPanel, hayAvisos, type AvisoIncidencia, type EstadoAvisos } from '../../services/avisosPanel';

export function useAvisosPanel(onAviso: (a: AvisoIncidencia) => void, onReconectado: () => void) {
  const [estado, setEstado] = useState<EstadoAvisos | null>(hayAvisos ? 'conectando' : null);
  // Refs: los callbacks cambian en cada render y no deben reabrir el socket.
  const avisoRef = useRef(onAviso);
  const reconRef = useRef(onReconectado);
  useEffect(() => {
    avisoRef.current = onAviso;
    reconRef.current = onReconectado;
  });

  useEffect(() => {
    if (!hayAvisos) return;
    return conectarAvisosPanel({
      onAviso: (a) => avisoRef.current(a),
      onConectado: (reconexion) => { if (reconexion) reconRef.current(); },
      onEstado: setEstado,
    });
  }, []);

  return estado;
}
