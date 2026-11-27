import { useEffect, useState } from "react";

function Hilt() {
  return (
    <svg className="blade__hilt" viewBox="0 0 38 16" aria-hidden="true">
      <defs>
        <linearGradient id="hilt-metal" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#f2f5ff" />
          <stop offset="0.45" stopColor="#8d97b3" />
          <stop offset="1" stopColor="#3b4258" />
        </linearGradient>
      </defs>
      <rect x="1" y="4" width="30" height="8" rx="2" fill="url(#hilt-metal)" />
      {[6, 9, 12, 15, 18].map((x) => (
        <rect key={x} x={x} y="4" width="1.4" height="8" fill="#2a3044" opacity="0.8" />
      ))}
      <rect x="22" y="5.5" width="3.5" height="2.2" rx="0.8" fill="var(--blade)" />
      <rect x="30" y="2.5" width="7" height="11" rx="1.6" fill="url(#hilt-metal)" />
      <rect x="35.5" y="3.5" width="1.5" height="9" fill="#1d2232" />
    </svg>
  );
}

export function BladeBar({ value, gold = false, thin = false, label }: { value: number; gold?: boolean; thin?: boolean; label: string }) {
  const clamped = Math.max(0, Math.min(1, value || 0));
  const [shown, setShown] = useState(0);
  useEffect(() => {
    const id = requestAnimationFrame(() => setShown(clamped));
    return () => cancelAnimationFrame(id);
  }, [clamped]);
  return (
    <div
      className={`blade${gold ? " blade--gold" : ""}${thin ? " blade--thin" : ""}`}
      role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(clamped * 100)}
    >
      <Hilt />
      <div className="blade__track">
        <div className="blade__fill" style={{ width: `${shown > 0 ? Math.max(4, shown * 100) : 0}%` }} />
      </div>
    </div>
  );
}
