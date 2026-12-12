/** Gráficos SVG del dashboard (sin librerías). Todos escalan al ancho de su tarjeta. */
import { useState, type MouseEvent } from 'react';
import type { PuntoSerie } from './metricas';

// ─── Área con curva suave y tooltip ───────────────────────────────────────────

const W = 640, H = 230, PAD_L = 30, PAD_R = 14, PAD_T = 30, PAD_B = 26;

function maximoRedondo(max: number): number {
  return Math.max(4, Math.ceil(max / 4) * 4);
}

/** Curva que pasa por todos los puntos sin pasarse de ellos (no inventa picos ni valores negativos). */
function curva(p: [number, number][]): string {
  if (p.length === 0) return '';
  let d = `M${p[0][0]},${p[0][1]}`;
  for (let i = 0; i < p.length - 1; i++) {
    const [x0, y0] = p[i];
    const [x1, y1] = p[i + 1];
    const dx = (x1 - x0) / 3;
    d += ` C${x0 + dx},${y0} ${x1 - dx},${y1} ${x1},${y1}`;
  }
  return d;
}

export function GraficoArea({ serie, unidad }: { serie: PuntoSerie[]; unidad: string }) {
  const [activo, setActivo] = useState<number | null>(null);
  const max = maximoRedondo(Math.max(0, ...serie.map((p) => p.valor)));
  const ancho = W - PAD_L - PAD_R;
  const alto = H - PAD_T - PAD_B;
  const x = (i: number) => PAD_L + (serie.length > 1 ? (i / (serie.length - 1)) * ancho : ancho / 2);
  const y = (v: number) => PAD_T + alto - (v / max) * alto;
  const puntos = serie.map((p, i): [number, number] => [x(i), y(p.valor)]);
  const linea = curva(puntos);
  const area = puntos.length ? `${linea} L${x(serie.length - 1)},${PAD_T + alto} L${x(0)},${PAD_T + alto} Z` : '';
  const marcas = [0, 1, 2, 3, 4].map((k) => (max / 4) * k);
  const cadaEtiqueta = Math.ceil(serie.length / 8);

  function mover(e: MouseEvent<SVGSVGElement>) {
    const caja = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - caja.left) / caja.width) * W;
    const i = Math.round(((px - PAD_L) / ancho) * (serie.length - 1));
    setActivo(Math.min(serie.length - 1, Math.max(0, i)));
  }

  const total = serie.reduce((s, p) => s + p.valor, 0);
  const pa = activo !== null ? serie[activo] : null;

  return (
    <svg
      className="db-area"
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-label={`${total} ${unidad} en el periodo`}
      onMouseMove={mover}
      onMouseLeave={() => setActivo(null)}
    >
      <defs>
        <linearGradient id="db-area-relleno" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#2563EB" stopOpacity=".28" />
          <stop offset="100%" stopColor="#2563EB" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="db-area-guia" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#2563EB" stopOpacity=".22" />
          <stop offset="100%" stopColor="#2563EB" stopOpacity=".02" />
        </linearGradient>
      </defs>

      {marcas.map((m) => (
        <g key={m}>
          <line x1={PAD_L} x2={W - PAD_R} y1={y(m)} y2={y(m)} stroke="#EEF2F7" />
          <text x={PAD_L - 8} y={y(m) + 4} textAnchor="end" className="db-eje">{m}</text>
        </g>
      ))}

      {pa && activo !== null && (
        <rect x={x(activo) - 12} y={y(pa.valor)} width="24" height={PAD_T + alto - y(pa.valor)} rx="12" fill="url(#db-area-guia)" />
      )}

      <path d={area} fill="url(#db-area-relleno)" />
      <path d={linea} fill="none" stroke="#2563EB" strokeWidth="2.5" strokeLinecap="round" />

      {serie.map((p, i) =>
        i % cadaEtiqueta === 0 || i === serie.length - 1 ? (
          <text key={p.inicio} x={x(i)} y={H - 6} textAnchor="middle" className={`db-eje${i === activo ? ' db-eje-activo' : ''}`}>
            {p.etiqueta}
          </text>
        ) : null,
      )}

      {pa && activo !== null && (
        <g pointerEvents="none">
          <circle cx={x(activo)} cy={y(pa.valor)} r="5" fill="#fff" stroke="#2563EB" strokeWidth="2.5" />
          <g transform={`translate(${Math.min(W - PAD_R - 44, Math.max(PAD_L + 44, x(activo)))}, ${Math.max(14, y(pa.valor) - 22)})`}>
            <rect x="-44" y="-14" width="88" height="24" rx="12" fill="#0F172A" />
            <text x="0" y="3" textAnchor="middle" className="db-tooltip">
              {pa.valor} · {pa.etiqueta}
            </text>
          </g>
        </g>
      )}
    </svg>
  );
}

// ─── Dona ─────────────────────────────────────────────────────────────────────

export interface Segmento {
  etiqueta: string;
  valor: number;
  color: string;
}

export function GraficoDona({ segmentos, centro, subtitulo }: { segmentos: Segmento[]; centro: string; subtitulo: string }) {
  const R = 52, GROSOR = 16, C = 2 * Math.PI * R, HUECO = 4;
  const total = segmentos.reduce((s, d) => s + d.valor, 0);
  const visibles = segmentos.filter((s) => s.valor > 0);
  // Inicio acumulado de cada segmento (en longitud de arco), sin reasignar variables en el render.
  const inicios = visibles.map((_, i) => visibles.slice(0, i).reduce((s, d) => s + (d.valor / total) * C, 0));
  return (
    <svg viewBox="0 0 140 140" className="db-dona" role="img" aria-label={`${centro} ${subtitulo}`}>
      <circle cx="70" cy="70" r={R} fill="none" stroke="#EEF2F7" strokeWidth={GROSOR} />
      {total > 0 && visibles.map((s, i) => {
        const largo = (s.valor / total) * C;
        const hueco = visibles.length > 1 ? HUECO : 0;
        return (
          <circle
            key={s.etiqueta}
            cx="70" cy="70" r={R} fill="none" stroke={s.color} strokeWidth={GROSOR}
            strokeDasharray={`${Math.max(0, largo - hueco)} ${C}`}
            strokeDashoffset={-inicios[i]}
            transform="rotate(-90 70 70)"
          />
        );
      })}
      <text x="70" y="70" textAnchor="middle" className="db-dona-centro">{centro}</text>
      <text x="70" y="88" textAnchor="middle" className="db-dona-sub">{subtitulo}</text>
    </svg>
  );
}

// ─── Medidor semicircular por segmentos ───────────────────────────────────────

export function Medidor({ porcentaje, etiqueta }: { porcentaje: number; etiqueta: string }) {
  const N = 22, CX = 120, CY = 118, R1 = 74, R2 = 104;
  const llenos = Math.round((porcentaje / 100) * N);
  return (
    <svg viewBox="0 0 240 140" className="db-medidor" role="img" aria-label={`${porcentaje}% ${etiqueta}`}>
      {Array.from({ length: N }, (_, i) => {
        const a = Math.PI - (i / (N - 1)) * Math.PI;
        const cos = Math.cos(a), sin = Math.sin(a);
        return (
          <line
            key={i}
            x1={CX + R1 * cos} y1={CY - R1 * sin} x2={CX + R2 * cos} y2={CY - R2 * sin}
            stroke={i < llenos ? '#2563EB' : '#E5EAF2'}
            strokeOpacity={i < llenos ? 0.45 + (0.55 * i) / N : 1}
            strokeWidth="9" strokeLinecap="round"
          />
        );
      })}
      <text x={CX} y={CY - 16} textAnchor="middle" className="db-medidor-valor">{porcentaje}%</text>
      <text x={CX} y={CY + 4} textAnchor="middle" className="db-medidor-sub">{etiqueta}</text>
    </svg>
  );
}

// ─── Columna de barras apiladas (proporción en 10 bloques) ─────────────────────

export function Bloques({ valor, total, color }: { valor: number; total: number; color: string }) {
  const llenos = total > 0 ? Math.round((valor / total) * 10) : 0;
  return (
    <div className="db-bloques" aria-hidden="true">
      {Array.from({ length: 10 }, (_, i) => (
        <span key={i} className="db-bloque" style={10 - i <= llenos ? { background: color } : undefined} />
      ))}
    </div>
  );
}
