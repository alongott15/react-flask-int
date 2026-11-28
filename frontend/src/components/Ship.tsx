/** The pilot's courier ship — original designs, assembled from hangar parts. */
import { useId } from "react";

const PAINT: Record<string, { body: string; stripe: string; dark: string }> = {
  rebel: { body: "#e9eef8", stripe: "#ff8a3d", dark: "#9aa4c4" },
  sand: { body: "#dcb683", stripe: "#8a5a2b", dark: "#9c7748" },
  midnight: { body: "#2c3456", stripe: "#8fa2ff", dark: "#161b33" },
  crimson: { body: "#eef0f6", stripe: "#ff4d64", dark: "#9aa0b4" },
};

const ENGINE: Record<string, { color: string; core: string; scale: number }> = {
  standard: { color: "var(--blade)", core: "#ffffff", scale: 1 },
  ion: { color: "#7fd4ff", core: "#e8f8ff", scale: 1.15 },
  hyper: { color: "#d29bff", core: "#ffffff", scale: 1.5 },
};

interface HullSpec {
  body: string;
  stripe: string;
  canopy: [number, number, number, number]; // cx, cy, rx, ry
  engines: [number, number][]; // exhaust positions
  extra?: string;
}

const HULLS: Record<string, HullSpec> = {
  scout: {
    body: "M60 10 L73 54 L66 60 L60 56 L54 60 L47 54 Z",
    stripe: "M60 22 L64 44 L56 44 Z",
    canopy: [60, 32, 3.5, 6],
    engines: [[60, 61]],
    extra: "M47 50 L38 60 L48 56 Z M73 50 L82 60 L72 56 Z",
  },
  interceptor: {
    body: "M60 6 L66 38 L94 60 L92 64 L66 58 L62 66 L58 66 L54 58 L28 64 L26 60 L54 38 Z",
    stripe: "M66 44 L88 60 L66 55 Z M54 44 L32 60 L54 55 Z",
    canopy: [60, 26, 3.5, 7],
    engines: [[56.5, 67], [63.5, 67]],
  },
  cruiser: {
    body: "M60 6 L70 28 L70 62 L64 68 L56 68 L50 62 L50 28 Z",
    stripe: "M54 36 L66 36 L66 42 L54 42 Z",
    canopy: [60, 22, 4, 6.5],
    engines: [[34, 66], [86, 66], [60, 69]],
    extra: "M30 30 L38 30 L38 64 L30 64 Z M82 30 L90 30 L90 64 L82 64 Z M38 42 L50 40 L50 46 L38 48 Z M82 42 L70 40 L70 46 L82 48 Z",
  },
  flagship: {
    body: "M60 4 L80 46 L100 56 L98 62 L80 66 L64 72 L56 72 L40 66 L22 62 L20 56 L40 46 Z",
    stripe: "M60 16 L68 40 L52 40 Z M80 50 L96 58 L80 61 Z M40 50 L24 58 L40 61 Z",
    canopy: [60, 46, 6, 5],
    engines: [[50, 72], [60, 74], [70, 72]],
    extra: "M54 30 L66 30 L66 38 L54 38 Z",
  },
};

export function Ship({ hull = "scout", engine = "standard", paint = "rebel", size = 120, glow = true, flame = true }: {
  hull?: string; engine?: string; paint?: string; size?: number; glow?: boolean; flame?: boolean;
}) {
  const id = useId().replace(/:/g, "");
  const h = HULLS[hull] ?? HULLS.scout;
  const p = PAINT[paint] ?? PAINT.rebel;
  const e = ENGINE[engine] ?? ENGINE.standard;
  return (
    <svg width={size} height={size * (80 / 120)} viewBox="0 0 120 80" role="img" aria-label={`${hull} starship`} className="ship">
      <defs>
        <linearGradient id={`hull${id}`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor={p.dark} />
          <stop offset="0.5" stopColor={p.body} />
          <stop offset="1" stopColor={p.dark} />
        </linearGradient>
        <radialGradient id={`flame${id}`} cx="0.5" cy="0" r="1">
          <stop offset="0" stopColor={e.core} />
          <stop offset="0.35" stopColor={e.color} />
          <stop offset="1" stopColor={e.color} stopOpacity="0" />
        </radialGradient>
      </defs>
      {flame && h.engines.map(([x, y], i) => (
        <ellipse key={i} cx={x} cy={y + 4 * e.scale} rx={3.2 * e.scale} ry={8 * e.scale} fill={`url(#flame${id})`} className="ship__flame"
          style={glow ? { filter: `drop-shadow(0 0 4px ${e.color})` } : undefined} />
      ))}
      {h.extra && <path d={h.extra} fill={`url(#hull${id})`} stroke={p.dark} strokeWidth="0.8" />}
      <path d={h.body} fill={`url(#hull${id})`} stroke={p.dark} strokeWidth="0.9" strokeLinejoin="round" />
      <path d={h.stripe} fill={p.stripe} opacity="0.95" />
      <ellipse cx={h.canopy[0]} cy={h.canopy[1]} rx={h.canopy[2]} ry={h.canopy[3]} fill="#0b1630" stroke="#7fd4ff" strokeWidth="0.8" />
      <ellipse cx={h.canopy[0] - 1} cy={h.canopy[1] - 2} rx={h.canopy[2] * 0.4} ry={h.canopy[3] * 0.35} fill="#bfe9ff" opacity="0.7" />
    </svg>
  );
}
