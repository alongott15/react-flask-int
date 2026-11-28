import { useEffect, useRef, useState } from "react";
import { prefersReducedMotion } from "../lib/platform";
import { chirp } from "../lib/audio";
import { longDate } from "../lib/format";
import type { Ability, Reward } from "../lib/types";
import { Emblem } from "./Art";
import { BladeBar } from "./BladeBar";
import { Icon } from "./Icon";
import { Modal } from "./ui";
import { CREW, pick } from "../lib/crew";
import { Portrait } from "./Portrait";

/* ------------------------------------------------------------------ opening crawl */

const ORIGIN: Record<Ability, string> = {
  couch: "Never having run more than a few steps, an unlikely hero",
  returning: "After years away from the trails, a returning runner",
  base: "Armed with a modest base and a big dream, a determined runner",
  trained: "Already battle-hardened by many kilometres, a seasoned runner",
};

export function Crawl({ name, ability, raceDate, raceName, weeks, onDone }: {
  name: string; ability: Ability; raceDate: string; raceName: string | null; weeks: number; onDone: () => void;
}) {
  const reduced = prefersReducedMotion();
  const [stage, setStage] = useState<"intro" | "logo" | "crawl">(reduced ? "crawl" : "intro");
  useEffect(() => {
    if (reduced) return;
    const t1 = setTimeout(() => setStage("logo"), 4200);
    const t2 = setTimeout(() => setStage("crawl"), 7600);
    const t3 = setTimeout(onDone, 7600 + 52000);
    return () => [t1, t2, t3].forEach(clearTimeout);
  }, [reduced, onDone]);

  const race = raceName ? `the ${raceName}` : "the Marathon";
  return (
    <div className="crawl" role="dialog" aria-label="Opening crawl" onClick={() => !reduced && onDone()}>
      {stage === "intro" && (
        <p className="crawl__intro">A short time ago, on a couch not so far away....</p>
      )}
      {stage === "logo" && <div className="crawl__logo">REBEL<br />RUN</div>}
      {stage === "crawl" && (
        <div className={reduced ? "crawl__static" : "crawl__stage"}>
          <div className="crawl__text">
            <p className="crawl__episode">Episode I</p>
            <h2 className="crawl__title">THE RETURN OF THE RUNNER</h2>
            <p>
              The galaxy lies frozen under the DOMINION OF STILLNESS. From his throne on Aurelia Prime, REGENT VANE has
              jammed every transmission, so that no world can speak to another.
            </p>
            <p>
              But the REBELLION has found a way: its messages travel on foot, carried by couriers who refuse to stand
              still. {ORIGIN[ability]} — {name.toUpperCase()} — has answered Commander Vela Tor's call.
            </p>
            <p>
              With the loyal droid BX-42, our courier must cross {weeks} weeks of Dominion space — the dunes of Dunerra,
              the ice of Glacivar, the forests of Verdalis, the fires of Pyrrhos and the clouds of Nimbara — to deliver
              the final message on {longDate(raceDate)}: {race}, all 42.195 kilometres of it....
            </p>
          </div>
        </div>
      )}
      <button className="btn btn--ghost btn--sm crawl__skip" onClick={(e) => { e.stopPropagation(); onDone(); }}>
        {reduced ? "Begin" : "Skip"}
      </button>
    </div>
  );
}

/* ------------------------------------------------------------------ hyperspace jump */

export function Hyperspace({ onDone, duration = 1500 }: { onDone: () => void; duration?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  // Keep the latest callback without restarting the animation on every parent re-render.
  const doneRef = useRef(onDone);
  doneRef.current = onDone;
  useEffect(() => {
    const finish = () => doneRef.current();
    if (prefersReducedMotion()) {
      const t = setTimeout(finish, 250);
      return () => clearTimeout(t);
    }
    const c = ref.current!;
    const ctx = c.getContext("2d")!;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = window.innerWidth, h = window.innerHeight;
    c.width = w * dpr; c.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const cx = w / 2, cy = h / 2;
    const stars = Array.from({ length: 260 }, () => ({ a: Math.random() * Math.PI * 2, r: Math.random() * 40 + 4, s: Math.random() * 0.8 + 0.4 }));
    const blade = getComputedStyle(document.documentElement).getPropertyValue("--blade-rgb").trim() || "73,230,255";
    const t0 = performance.now();
    let raf = 0;
    const frame = (t: number) => {
      const p = Math.min(1, (t - t0) / duration);
      const accel = p * p * 2.2;
      ctx.fillStyle = `rgba(3,4,11,${0.35 - p * 0.2})`;
      ctx.fillRect(0, 0, w, h);
      for (const s of stars) {
        const r1 = s.r * (1 + accel * 18 * s.s);
        const r0 = r1 * (1 - Math.min(0.85, 0.1 + accel * 0.35));
        ctx.strokeStyle = Math.random() < 0.25 ? `rgba(${blade},0.9)` : "rgba(235,242,255,0.9)";
        ctx.lineWidth = 1 + p * 1.6;
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(s.a) * r0, cy + Math.sin(s.a) * r0);
        ctx.lineTo(cx + Math.cos(s.a) * r1, cy + Math.sin(s.a) * r1);
        ctx.stroke();
      }
      if (p > 0.82) {
        ctx.fillStyle = `rgba(255,255,255,${(p - 0.82) / 0.18})`;
        ctx.fillRect(0, 0, w, h);
      }
      if (p < 1) raf = requestAnimationFrame(frame);
      else finish();
    };
    raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(raf);
  }, [duration]);
  return <canvas ref={ref} className="hyperspace" aria-hidden="true" />;
}

/* ------------------------------------------------------------------ rewards */

function useCountUp(target: number, ms = 1200) {
  const [v, setV] = useState(0);
  useEffect(() => {
    if (prefersReducedMotion()) { setV(target); return; }
    const t0 = performance.now();
    let raf = 0;
    const tick = (t: number) => {
      const p = Math.min(1, (t - t0) / ms);
      setV(Math.round(target * (1 - (1 - p) ** 3)));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return v;
}

export function RewardModal({ reward, title, boss, onClose }: { reward: Reward | null; title: string; boss?: string; onClose: () => void }) {
  const xp = useCountUp(reward?.xp_gained ?? 0);
  useEffect(() => {
    if (reward) chirp();
  }, [reward]);
  if (!reward) return null;
  const r = reward.rank;
  return (
    <Modal open label="Mission rewards" onClose={onClose}>
      <div className="reward">
        <div className="burst" aria-hidden="true">
          {Array.from({ length: 18 }, (_, i) => (
            <i key={i} style={{ transform: `rotate(${i * 20}deg) translateY(-${60 + (i % 3) * 18}px)`, animationDelay: `${(i % 6) * 40}ms` }} />
          ))}
        </div>
        <span className="label">{title}</span>
        <div className="reward__xp num">+{xp}<small> XP</small></div>
        {reward.credits_gained > 0 && (
          <span className="credits"><Icon name="star" size={15} /> +{reward.credits_gained.toLocaleString()} credits</span>
        )}
        {boss && CREW[boss] && (
          <div className="boss-defeat">
            <Portrait c={CREW[boss]} size={56} />
            <div className="grow" style={{ textAlign: "left" }}>
              <span className="label" style={{ color: "var(--ok)" }}>Boss defeated · {CREW[boss].name}</span>
              <p className="small">“{pick(CREW[boss].defeat, reward.xp_total)}”</p>
            </div>
          </div>
        )}
        {reward.rank_up && (
          <div className="reward__promo">
            <Icon name="star" size={18} /> Promoted to <b>{r.name}</b>
          </div>
        )}
        <div className="stack stack--sm" style={{ width: "100%" }}>
          <div className="row row--between small">
            <span><b>{r.name}</b></span>
            <span className="dim num">{r.next_threshold ? `${reward.xp_total.toLocaleString()} / ${r.next_threshold.toLocaleString()} XP` : `${reward.xp_total.toLocaleString()} XP`}</span>
          </div>
          <BladeBar value={r.progress} gold label="Rank progress" />
          {r.next_name && <span className="tiny faint">Next rank: {r.next_name}</span>}
        </div>
        {reward.unlocked.length > 0 && (
          <div className="stack" style={{ width: "100%" }}>
            <span className="label">Achievements unlocked</span>
            {reward.unlocked.map((a, i) => (
              <div key={a.code} className="unlock-row" style={{ animationDelay: `${300 + i * 180}ms` }}>
                <Emblem a={a} size={52} />
                <div className="grow">
                  <div style={{ fontWeight: 700 }}>{a.name}</div>
                  <div className="small dim">{a.desc}</div>
                </div>
                <span className="chip chip--gold">+{a.xp}</span>
              </div>
            ))}
          </div>
        )}
        {reward.streak.current >= 2 && (
          <div className="row small dim"><Icon name="flame" size={18} className="gold" /> Hyperlane streak: {reward.streak.current} weeks</div>
        )}
        <button className="btn btn--primary btn--block" onClick={onClose}>Continue</button>
      </div>
    </Modal>
  );
}
