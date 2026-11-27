import type { Structure } from "./types";

export interface Phase {
  kind: string;
  label: string;
  start: number; // seconds of moving time
  end: number | null; // null = open-ended
  rep?: number;
  reps?: number;
}

const LABELS: Record<string, string> = {
  run: "Run",
  walk: "Walk",
  fast: "Push",
  jog: "Recover",
  easy: "Cruise",
  hill: "Climb",
  warmup: "Warm-up",
  cooldown: "Cool-down",
  free: "Free flight",
};

const SPOKEN: Record<string, string> = {
  run: "Run",
  walk: "Walk",
  fast: "Push hard",
  jog: "Easy jog",
  easy: "Ease off",
  hill: "Climb",
  warmup: "Warm up",
  cooldown: "Cool down",
  free: "Free flight. Keep going as long as the mission needs",
};

export function buildTimeline(structure: Structure | null | undefined): Phase[] {
  if (!structure || structure.type !== "intervals" || !structure.segments?.length) return [];
  const out: Phase[] = [];
  let t = 0;
  const walkWarmup = structure.segments.some((s) => s.kind === "walk");
  if (structure.warmup_sec) {
    out.push({ kind: "warmup", label: walkWarmup ? "Warm-up walk" : "Warm-up", start: t, end: t + structure.warmup_sec });
    t += structure.warmup_sec;
  }
  const reps = structure.reps ?? 1;
  for (let r = 1; r <= reps; r++) {
    structure.segments.forEach((seg, i) => {
      // Skip the trailing recovery after the last rep.
      if (r === reps && i === structure.segments!.length - 1 && structure.segments!.length > 1) return;
      out.push({ kind: seg.kind, label: LABELS[seg.kind] ?? seg.kind, start: t, end: t + seg.sec, rep: r, reps });
      t += seg.sec;
    });
  }
  if (structure.cooldown_sec) {
    out.push({ kind: "cooldown", label: walkWarmup ? "Cool-down walk" : "Cool-down", start: t, end: t + structure.cooldown_sec });
    t += structure.cooldown_sec;
  }
  out.push({ kind: "free", label: LABELS.free, start: t, end: null });
  return out;
}

export function phaseAt(timeline: Phase[], t: number): { index: number; phase: Phase; remaining: number | null } | null {
  if (!timeline.length) return null;
  for (let i = 0; i < timeline.length; i++) {
    const p = timeline[i];
    if (p.end === null || t < p.end) return { index: i, phase: p, remaining: p.end === null ? null : p.end - t };
  }
  const last = timeline[timeline.length - 1];
  return { index: timeline.length - 1, phase: last, remaining: null };
}

function spokenDuration(sec: number): string {
  if (sec < 60) return `${sec} seconds`;
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  const mm = m === 1 ? "1 minute" : `${m} minutes`;
  return s ? `${mm} ${s} seconds` : mm;
}

export function cueFor(phase: Phase): string {
  const base = SPOKEN[phase.kind] ?? phase.label;
  if (phase.end === null) return base;
  const dur = spokenDuration(phase.end - phase.start);
  const rep = phase.rep && phase.reps && phase.reps > 1 && ["run", "fast", "hill"].includes(phase.kind)
    ? `. Rep ${phase.rep} of ${phase.reps}` : "";
  return `${base} for ${dur}${rep}`;
}
