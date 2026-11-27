import { useEffect, useRef } from "react";
import { prefersReducedMotion } from "../lib/platform";

interface Star { x: number; y: number; z: number; r: number; ph: number; tint: string }

const TINTS = ["255,255,255", "255,255,255", "255,255,255", "190,215,255", "255,236,200"];

/** Parallax drifting starfield on a canvas. Pauses when hidden or when `still` is set. */
export function Starfield({ still = false }: { still?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    let w = 0, h = 0, raf = 0, last = 0;
    let stars: Star[] = [];
    const reduced = still || prefersReducedMotion();

    const seed = () => {
      const count = Math.min(420, Math.round((w * h) / 2400));
      stars = Array.from({ length: count }, () => {
        const z = Math.random() ** 1.8;
        return {
          x: Math.random() * w, y: Math.random() * h, z, r: 0.35 + z * 1.25, ph: Math.random() * Math.PI * 2,
          tint: TINTS[Math.floor(Math.random() * TINTS.length)],
        };
      });
    };

    const resize = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      seed();
      draw(0, 0);
    };

    const draw = (t: number, dt: number) => {
      ctx.clearRect(0, 0, w, h);
      for (const s of stars) {
        if (!reduced) {
          s.y += s.z * 0.012 * dt;
          s.x -= s.z * 0.004 * dt;
          if (s.y > h + 2) { s.y = -2; s.x = Math.random() * w; }
          if (s.x < -2) s.x = w + 2;
        }
        const tw = reduced ? 0.8 : 0.55 + 0.45 * Math.sin(t / 900 + s.ph);
        ctx.fillStyle = `rgba(${s.tint},${(0.25 + 0.75 * s.z) * tw})`;
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
        ctx.fill();
      }
    };

    const frame = (t: number) => {
      raf = requestAnimationFrame(frame);
      if (document.visibilityState !== "visible") return;
      const dt = last ? Math.min(64, t - last) : 16;
      if (t - last < 33) return; // ~30 fps is plenty and saves battery
      last = t;
      draw(t, dt);
    };

    resize();
    window.addEventListener("resize", resize);
    if (!reduced) raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
    };
  }, [still]);

  return <canvas ref={ref} className="starfield" aria-hidden="true" />;
}
