import { useMemo, useState } from "react";
import { decodePolyline, projectRoute } from "../lib/geo";
import { dist, distLabel, shortDate } from "../lib/format";
import type { Heat, Units } from "../lib/types";

/** Holo-map of a route (no third-party map tiles: nothing about your location leaves your device). */
export function RouteMap({ polyline, height = 180, compact = false }: { polyline: string; height?: number; compact?: boolean }) {
  const w = 320;
  const pts = useMemo(() => projectRoute(decodePolyline(polyline), w, height, compact ? 6 : 16), [polyline, height, compact]);
  if (pts.length < 2) return null;
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" ");
  const start = pts[0], end = pts[pts.length - 1];
  return (
    <svg viewBox={`0 0 ${w} ${height}`} width="100%" height={compact ? height : undefined} role="img" aria-label="Route map" preserveAspectRatio="xMidYMid meet">
      {!compact && (
        <g stroke="rgba(var(--blade-rgb), .08)" strokeWidth="1">
          {Array.from({ length: 9 }, (_, i) => <line key={`v${i}`} x1={(i + 1) * 32} y1="0" x2={(i + 1) * 32} y2={height} />)}
          {Array.from({ length: Math.floor(height / 32) }, (_, i) => <line key={`h${i}`} x1="0" y1={(i + 1) * 32} x2={w} y2={(i + 1) * 32} />)}
        </g>
      )}
      <path d={d} fill="none" stroke="rgba(var(--blade-rgb), .35)" strokeWidth={compact ? 5 : 8} strokeLinecap="round" strokeLinejoin="round" />
      <path d={d} fill="none" stroke="var(--blade)" strokeWidth={compact ? 2 : 2.5} strokeLinecap="round" strokeLinejoin="round" />
      {!compact && (
        <>
          <circle cx={start[0]} cy={start[1]} r="5" fill="#4dffa0" stroke="#03040b" strokeWidth="2" />
          <circle cx={end[0]} cy={end[1]} r="5" fill="#ff5d6c" stroke="#03040b" strokeWidth="2" />
        </>
      )}
    </svg>
  );
}

/** Weekly distance: actual (filled, blade colour) vs planned (outline). */
export function WeekChart({ weeks, units }: { weeks: { start: string; km: number; planned_km: number }[]; units: Units }) {
  const [active, setActive] = useState<number | null>(null);
  const W = 320, H = 150, padL = 26, padB = 20, padT = 10;
  const max = Math.max(5, ...weeks.map((w) => Math.max(w.km, w.planned_km)));
  const nice = Math.ceil(max / 10) * 10;
  const slot = (W - padL) / weeks.length;
  const bw = Math.max(6, slot - 6);
  const y = (v: number) => padT + (H - padT - padB) * (1 - v / nice);
  const sel = active !== null ? weeks[active] : null;
  return (
    <div className="stack stack--sm">
      <div className="row row--between tiny dim">
        <div className="row" style={{ gap: 14 }}>
          <span className="row" style={{ gap: 6 }}><i className="legend-swatch legend-swatch--fill" />Run</span>
          <span className="row" style={{ gap: 6 }}><i className="legend-swatch legend-swatch--outline" />Planned</span>
        </div>
        <span className="num" aria-live="polite">
          {sel ? `${shortDate(sel.start)}: ${dist(sel.km, units)} / ${dist(sel.planned_km, units)} ${distLabel(units)}` : `${distLabel(units)} per week`}
        </span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Weekly distance chart" onMouseLeave={() => setActive(null)}>
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line x1={padL} x2={W} y1={y(nice * f)} y2={y(nice * f)} stroke="rgba(255,255,255,.07)" />
            <text x={padL - 5} y={y(nice * f) + 3} textAnchor="end" fontSize="8.5" fill="var(--text-faint)" fontFamily="Oxanium">
              {Math.round((units === "mi" ? nice / 1.609344 : nice) * f)}
            </text>
          </g>
        ))}
        {weeks.map((w, i) => {
          const x = padL + i * slot + (slot - bw) / 2;
          const isActive = active === i;
          const hPlan = H - padB - y(w.planned_km);
          const hAct = H - padB - y(w.km);
          return (
            <g key={w.start} onMouseEnter={() => setActive(i)} onClick={() => setActive(isActive ? null : i)} style={{ cursor: "pointer" }}>
              <rect x={padL + i * slot} y={padT} width={slot} height={H - padT - padB} fill="transparent" />
              {w.planned_km > 0 && (
                <path d={barPath(x + 0.75, y(w.planned_km), bw - 1.5, hPlan)} fill="none" stroke="rgba(160,175,215,.55)" strokeWidth="1.5" strokeDasharray="3 2" />
              )}
              {w.km > 0 && (
                <path d={barPath(x + 2, y(w.km), bw - 4, hAct)} fill="var(--blade)" opacity={active === null || isActive ? 0.95 : 0.45} />
              )}
              {i % 4 === 3 && (
                <text x={x + bw / 2} y={H - 6} textAnchor="middle" fontSize="8" fill="var(--text-faint)" fontFamily="Oxanium">{shortDate(w.start)}</text>
              )}
            </g>
          );
        })}
        <line x1={padL} x2={W} y1={H - padB} y2={H - padB} stroke="rgba(255,255,255,.18)" />
      </svg>
      <details className="tiny dim">
        <summary>Show as table</summary>
        <table className="data-table">
          <thead><tr><th>Week of</th><th>Run</th><th>Planned</th></tr></thead>
          <tbody>
            {weeks.map((w) => (
              <tr key={w.start}><td>{shortDate(w.start)}</td><td>{dist(w.km, units)}</td><td>{dist(w.planned_km, units)}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

function barPath(x: number, top: number, w: number, h: number): string {
  if (h <= 0 || w <= 0) return "";
  const r = Math.min(4, w / 2, h);
  const b = top + h;
  return `M${x} ${b}V${top + r}Q${x} ${top} ${x + r} ${top}H${x + w - r}Q${x + w} ${top} ${x + w} ${top + r}V${b}Z`;
}

const HEAT_INFO: Record<Heat["level"], { label: string; color: string; pos: number; text: string }> = {
  cooling: { label: "Cooling", color: "#8fb7ff", pos: 0.12, text: "Recent load is below your usual. A gentle patrol warms the engines." },
  cool: { label: "Cool", color: "#8fdcff", pos: 0.25, text: "Low load — plenty of capacity. Build gradually." },
  optimal: { label: "Optimal", color: "#4dffa0", pos: 0.5, text: "This week matches your recent training. The sweet spot." },
  warm: { label: "Warm", color: "#ffb547", pos: 0.72, text: "Load is climbing fast. Keep easy days truly easy." },
  hot: { label: "Overheating", color: "#ff5d6c", pos: 0.92, text: "Last 7 days far exceed your 4-week average. High injury risk — ease off." },
};

export function HeatGauge({ heat, units }: { heat: Heat; units: Units }) {
  const info = HEAT_INFO[heat.level];
  return (
    <div className="stack stack--sm">
      <div className="row row--between">
        <span className="label">Reactor heat</span>
        <span className="chip" style={{ color: info.color, borderColor: info.color }}>{info.label}</span>
      </div>
      <div className="heat-track" aria-hidden="true">
        <div className="heat-needle" style={{ left: `${info.pos * 100}%`, background: info.color, boxShadow: `0 0 10px ${info.color}` }} />
      </div>
      <p className="small dim">
        {info.text} <span className="faint">({dist(heat.acute_km, units)} {distLabel(units)} this week · {dist(heat.chronic_km, units)} avg)</span>
      </p>
    </div>
  );
}
