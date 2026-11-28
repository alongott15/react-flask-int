import { useMemo, useRef, useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useUser } from "../auth/AuthContext";
import { api, ApiError, errorMessage, NetworkError } from "../lib/api";
import { distLabel, isoDate, missionTarget, toKm, uuid } from "../lib/format";
import { enqueueRun } from "../lib/offline";
import { useInvalidateGame, useMission, usePlan } from "../lib/queries";
import { rewardTitle, type Reward, type RunSaveResponse } from "../lib/types";
import { RewardModal } from "../components/Cinematics";
import { PLANET_CAST } from "../lib/crew";
import { Icon } from "../components/Icon";
import { Field, Segmented, TopBar, useToast } from "../components/ui";

function nowLocalInput(): string {
  const d = new Date();
  d.setSeconds(0, 0);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export function LogRun() {
  const user = useUser();
  const units = user.profile.units;
  const nav = useNavigate();
  const toast = useToast();
  const invalidate = useInvalidateGame();
  const [params] = useSearchParams();
  const plan = usePlan();
  const preselected = params.get("mission");
  const presetMission = useMission(preselected ?? "");

  const [mode, setMode] = useState<"manual" | "gpx">("manual");
  const [started, setStarted] = useState(() => {
    const md = presetMission.data?.date;
    return md && md < isoDate(new Date()) ? `${md}T08:00` : nowLocalInput();
  });
  const [distance, setDistance] = useState("");
  const [h, setH] = useState("");
  const [m, setM] = useState("");
  const [s, setS] = useState("");
  const [rpe, setRpe] = useState<number | null>(null);
  const [notes, setNotes] = useState("");
  const [missionId, setMissionId] = useState<string>(preselected ?? "auto");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reward, setReward] = useState<{ reward: Reward; runId: string; title: string; boss?: string } | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const clientId = useMemo(uuid, []);

  const day = started.slice(0, 10);
  const candidates = useMemo(() => {
    const ws = plan.data?.workouts ?? [];
    return ws.filter((w) => w.kind !== "strength" && !w.run && w.status !== "skipped" && Math.abs(new Date(w.date).getTime() - new Date(day).getTime()) <= 3 * 86400000);
  }, [plan.data, day]);

  const durationSec = (Number(h) || 0) * 3600 + (Number(m) || 0) * 60 + (Number(s) || 0);
  const km = toKm(Number(distance.replace(",", ".")) || 0, units);

  const handleResult = async (res: RunSaveResponse) => {
    await invalidate();
    if (res.duplicate) {
      toast("That run was already in your logbook.");
      nav(`/logbook/${res.run.id}`, { replace: true });
    } else if (res.reward) {
      const linked = plan.data?.workouts.find((w) => w.id === res.run.workout_id) ?? presetMission.data;
      const boss = res.mission_status === "completed" && linked && (linked.kind === "long" || linked.kind === "race")
        ? PLANET_CAST[linked.planet]?.boss : undefined;
      setReward({ reward: res.reward, runId: res.run.id, title: rewardTitle(res.mission_status), boss });
    }
  };

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (km <= 0.05) return setError("Enter the distance you ran.");
    if (durationSec < 30) return setError("Enter how long the run took.");
    const body: Record<string, unknown> = {
      client_id: clientId,
      started_at: new Date(started).toISOString(),
      distance_km: Math.round(km * 1000) / 1000,
      duration_sec: durationSec,
      source: "manual",
      rpe,
      notes: notes.trim() || null,
      workout_id: missionId === "auto" || missionId === "none" ? null : missionId,
    };
    setBusy(true);
    try {
      await handleResult(await api<RunSaveResponse>("/runs", { method: "POST", body }));
    } catch (err) {
      if (err instanceof NetworkError) {
        await enqueueRun(body);
        toast("Offline — saved locally, will sync when you're back in range.");
        nav("/", { replace: true });
      } else setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function importGpx(file: File) {
    setError(null);
    if (file.size > 5 * 1024 * 1024) return setError("That file is larger than 5 MB.");
    const form = new FormData();
    form.append("file", file);
    if (missionId !== "auto" && missionId !== "none") form.append("workout_id", missionId);
    setBusy(true);
    try {
      await handleResult(await api<RunSaveResponse>("/runs/import", { method: "POST", form }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : errorMessage(err));
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  const missionSelect = (
    <Field label="Mission">
      <select className="select" value={missionId} onChange={(e) => setMissionId(e.target.value)}>
        <option value="auto">Auto-match that day's mission</option>
        {presetMission.data && !candidates.some((c) => c.id === presetMission.data!.id) && (
          <option value={presetMission.data.id}>{presetMission.data.title}</option>
        )}
        {candidates.map((c) => <option key={c.id} value={c.id}>{c.title} · {c.date.slice(5)} · {missionTarget(c, units)}</option>)}
      </select>
    </Field>
  );

  return (
    <main className="page">
      <TopBar back={true} title="Log a run" />
      <Segmented label="Log method" value={mode} onChange={setMode} options={[{ value: "manual", label: "Manual" }, { value: "gpx", label: "Import GPX" }]} />

      {mode === "manual" ? (
        <form className="stack" onSubmit={submit}>
          <Field label="Start">
            <input className="input" type="datetime-local" value={started} max={nowLocalInput()} onChange={(e) => setStarted(e.target.value)} required />
          </Field>
          <Field label={`Distance (${distLabel(units)})`}>
            <input className="input" inputMode="decimal" placeholder="e.g. 5.2" value={distance} onChange={(e) => setDistance(e.target.value)} required />
          </Field>
          <div className="field">
            <span>Duration</span>
            <div className="grid-3">
              <input className="input" inputMode="numeric" placeholder="h" aria-label="Hours" value={h} onChange={(e) => setH(e.target.value.replace(/\D/g, ""))} />
              <input className="input" inputMode="numeric" placeholder="min" aria-label="Minutes" value={m} onChange={(e) => setM(e.target.value.replace(/\D/g, ""))} />
              <input className="input" inputMode="numeric" placeholder="sec" aria-label="Seconds" value={s} onChange={(e) => setS(e.target.value.replace(/\D/g, ""))} />
            </div>
          </div>
          <div className="field">
            <span>Effort (RPE 1–10)</span>
            <div className="rpe-grid" role="radiogroup" aria-label="Effort">
              {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => (
                <button key={n} type="button" role="radio" aria-checked={rpe === n} className={`rpe rpe--${n}`} onClick={() => setRpe(n)}>{n}</button>
              ))}
            </div>
          </div>
          {missionSelect}
          <Field label="Captain's log (optional)">
            <textarea className="textarea" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} />
          </Field>
          {error && <div className="form-error" role="alert">{error}</div>}
          <button className="btn btn--primary btn--block" disabled={busy}><Icon name="check" /> {busy ? "Saving…" : "Save run"}</button>
        </form>
      ) : (
        <div className="stack">
          <section className="holo stack">
            <h3>Import from Apple Watch, Strava & co.</h3>
            <p className="small dim">
              Export the workout as a <b>.gpx</b> file (e.g. with the HealthFit or RunGap apps, or from Strava's website),
              save it to Files, then pick it here. Distance, time, route, elevation and heart rate are read automatically.
            </p>
          </section>
          {missionSelect}
          {error && <div className="form-error" role="alert">{error}</div>}
          <input ref={fileRef} type="file" accept=".gpx,application/gpx+xml,application/xml,text/xml" className="sr-only" id="gpx-file"
            onChange={(e) => e.target.files?.[0] && importGpx(e.target.files[0])} />
          <label htmlFor="gpx-file" className={`btn btn--primary btn--block${busy ? " is-busy" : ""}`}>
            <Icon name="upload" /> {busy ? "Importing…" : "Choose GPX file"}
          </label>
        </div>
      )}

      <RewardModal reward={reward?.reward ?? null} title={reward?.title ?? "Run logged"} boss={reward?.boss}
        onClose={() => nav(reward ? `/logbook/${reward.runId}` : "/", { replace: true })} />
    </main>
  );
}
