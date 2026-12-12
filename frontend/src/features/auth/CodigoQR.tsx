import QRCode from 'qrcode';
import { useEffect, useState } from 'react';

/** Dibuja `texto` como código QR (para registrar la app autenticadora con el celular). */
export default function CodigoQR({ texto }: { texto: string }) {
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    let activo = true;
    QRCode.toDataURL(texto, { width: 176, margin: 1 })
      .then((u) => { if (activo) setUrl(u); })
      .catch(() => { if (activo) setUrl(null); });
    return () => { activo = false; };
  }, [texto]);

  if (!url) return null;
  return <img className="lg-qr" src={url} width={176} height={176} alt="Código QR para tu app autenticadora" />;
}
