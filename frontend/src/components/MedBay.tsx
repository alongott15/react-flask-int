import { useState } from "react";
import { addDays, shortDate } from "../lib/format";
import { errorMessage } from "../lib/api";
import { usePatchMission, useSaveCheckin } from "../lib/queries";
import type { Mission, Recovery } from "../lib/types";
import { DroidBot } from "./Art";
import { Icon } from "./Icon";
import { Modal, useToast } from "./ui";

const SCALES = [
  { key: "sleep", label: "How did you sleep?", options: ["Terrible", "Poor", "OK", "Good", "Great"] },
  { key: "soreness", label: "Muscle soreness", options: ["None", "Light", "Some", "Sore", "Very sore"] },
  { key: "energy", label: "Energy right now", options: ["Drained", "Low", "OK", "Good", "Charged"] },
] as const;

const LEVEL_COLOR = { green: "var(--ok)", amber: "var(--warn)", red: "var(--danger)" } as const;

function Ring({ value, level }: { value: number; level: "green" | "amber" | "red" }) {
  const r = 26, c = 2 * Math.PI * r;
  return (
    <svg width="68" height="68" viewBox="0 0 68 68" role="img" aria-label={`Readiness ${value} of 100`}>
      <circle cx="34" cy="34" r={r} fill="none" stroke="rgba(255,255,255,.08)" strokeWidth="7" />
      <circle cx="34" cy="34" r={r} fill="none" stroke={LEVEL_COLOR[level]} strokeWidth="7" strokeLinecap="round"
        strokeDasharray={`${(c * value) / 100} ${c}`} transform="rotate(-90 34 34)" style={{ filter: `drop-shadow(0 0 5px ${LEVEL_COLOR[level]})` }} />
      <text x="34" y="39" textAnchor="middle" fontFamily="Oxanium" fontWeight="700" fontSize="17" fill="var(--text)">{value}</text>
    </svg>
  );
}

export function CheckInModal({ open, onClose, initial }: { open: boolean; onClose: () => void; initial?: Recovery["today"] }) {
  const save = useSaveCheckin();
  const toast = useToast();
  const [vals, setVals] = useState<Record<string, number>>({
    sleep: initial?.sleep ?? 0, soreness: initial?.soreness ?? 0, energy: initial?.energy ?? 0,
  });
  const [pain, setPain] = useState(initial?.pain ?? false);
  const [note, setNote] = useState(initial?.note ?? "");
  const ready = vals.sleep && vals.soreness && vals.energy;
  const submit = () =>
    save.mutate({ sleep: vals.sleep, soreness: vals.soreness, energy: vals.energy, pain, note: note.trim() || null }, {
      onSuccess: (r) => {
        const extra = r.reward.unlocked.length ? ` · Unlocked: ${r.reward.unlocked.map((a) => a.name).join(", ")}` : "";
        toast(`Med-bay scan logged${r.reward.xp_gained ? ` · +${r.reward.xp_gained} XP` : ""}${extra}`);
        onClose();
      },
      onError: (e) => toast(errorMessage(e), "error"),
    });
  return (
    <Modal open={open} onClose={onClose} label="Med-bay scan">
      <div className="stack">
        <div className="row">
          <DroidBot size={44} />
          <div><h2>Med-bay scan</h2><span className="small dim">30 seconds. Honest answers keep you training.</span></div>
        </div>
        {SCALES.map((s) => (
          <div key={s.key} className="field">
            <span>{s.label}</span>
            <div className="scale" role="radiogroup" aria-label={s.label}>
              {s.options.map((o, i) => (
                <button key={o} type="button" role="radio" aria-checked={vals[s.key] === i + 1}
                  className={`scale__opt scale--${s.key}-${i + 1}`} onClick={() => setVals({ ...vals, [s.key]: i + 1 })}>
                  <b>{i + 1}</b><span>{o}</span>
                </button>
              ))}
            </div>
          </div>
        ))}
        <label className="toggle-row holo holo--flat">
          <div>
            <b>Any pain that changes how you move?</b>
            <p className="small dim">Sharp, localised or getting worse — not normal muscle tiredness.</p>
          </div>
          <input type="checkbox" className="toggle" checked={pain} onChange={(e) => setPain(e.target.checked)} />
        </label>
        <label className="field">
          <span>Note (optional)</span>
          <input className="input" value={note} maxLength={280} onChange={(e) => setNote(e.target.value)} placeholder="e.g. left calf tight" />
        </label>
        <button className="btn btn--primary btn--block" disabled={!ready || save.isPending} onClick={submit}>
          <Icon name="heart" size={18} /> {save.isPending ? "Scanning…" : "Complete scan"}
        </button>
      </div>
    </Modal>
  );
}

export function MedBayCard({ recovery, todayRun }: { recovery: Recovery; todayRun?: Mission }) {
  const [open, setOpen] = useState(false);
  const patch = usePatchMission();
  const toast = useToast();
  const t = recovery.today;
  const a = recovery.advice;
  const runOpen = todayRun && todayRun.status === "today";
  const suggestRest = a.suggest === "rest" || a.suggest === "easy";
  const last7 = [...recovery.recent].reverse().slice(-7);
  return (
    <section className={`holo stack medbay${t ? ` medbay--${t.level}` : ""}`}>
      <div className="row row--between">
        <span className="label">Med-bay</span>
        {t && <button className="linkish small" onClick={() => setOpen(true)}>Edit scan</button>}
      </div>
      {t ? (
        <div className="row" style={{ alignItems: "flex-start" }}>
          <Ring value={t.readiness} level={t.level} />
          <div className="grow">
            <b>{a.headline}</b>
            <p className="small dim">{a.text}</p>
          </div>
        </div>
      ) : (
        <div className="row">
          <DroidBot size={44} />
          <div className="grow">
            <b>{a.headline}</b>
            <p className="small dim">{a.text}</p>
          </div>
        </div>
      )}
      {!t && <button className="btn btn--ghost btn--block" onClick={() => setOpen(true)}><Icon name="heart" size={18} /> Start scan · +10 XP</button>}
      {t && suggestRest && runOpen && todayRun && (
        <div className="grid-2">
          <button className="btn btn--ghost btn--sm" disabled={patch.isPending}
            onClick={() => patch.mutate({ id: todayRun.id, status: "skipped" }, { onSuccess: () => toast("Mission skipped — rest well, courier."), onError: (e) => toast(errorMessage(e), "error") })}>
            Skip today
          </button>
          <button className="btn btn--ghost btn--sm" disabled={patch.isPending}
            onClick={() => patch.mutate({ id: todayRun.id, date: addDays(todayRun.date, 1) }, { onSuccess: () => toast("Moved to tomorrow."), onError: (e) => toast(errorMessage(e), "error") })}>
            Move to tomorrow
          </button>
        </div>
      )}
      {last7.length > 1 && (
        <div className="readiness-bars" aria-label="Readiness over the last scans">
          {last7.map((c) => (
            <div key={c.date} className="readiness-bar" title={`${shortDate(c.date)}: ${c.readiness}`}>
              <i style={{ height: `${Math.max(8, c.readiness)}%`, background: LEVEL_COLOR[c.level] }} />
              <span>{shortDate(c.date).split(" ")[0]}</span>
            </div>
          ))}
        </div>
      )}
      {open && <CheckInModal open onClose={() => setOpen(false)} initial={t} />}
    </section>
  );
}
