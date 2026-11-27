import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { useUser } from "../auth/AuthContext";
import { errorMessage } from "../lib/api";
import { addDays, clock, DAY_NAMES, DAY_NAMES_LONG, dist, distLabel, isoDate, longDate, pace, paceLabel } from "../lib/format";
import { useCreatePlan, usePlan, usePreviewPlan, useUpdateProfile } from "../lib/queries";
import type { Ability, BladeColor, PlanInput, PlanSummary, Units } from "../lib/types";
import { DroidBot, Planet } from "../components/Art";
import { Hyperspace } from "../components/Cinematics";
import { Icon } from "../components/Icon";
import { Field, Segmented, useToast } from "../components/ui";

const BLADES: { value: BladeColor; label: string }[] = [
  { value: "cyan", label: "Cyan" },
  { value: "emerald", label: "Emerald" },
  { value: "violet", label: "Violet" },
  { value: "amber", label: "Amber" },
  { value: "crimson", label: "Crimson" },
];

const ABILITIES: { value: Ability; title: string; desc: string }[] = [
  { value: "couch", title: "Starting from zero", desc: "Running 10 minutes non-stop sounds hard right now." },
  { value: "returning", title: "Returning runner", desc: "I used to run but stopped. I can jog 10–20 minutes slowly." },
  { value: "base", title: "Running a little", desc: "2–3 runs a week; 5 km feels comfortable." },
  { value: "trained", title: "Running regularly", desc: "25+ km a week and a long run of 12 km or more." },
];

const PLANET_COLORS: Record<string, string> = {
  dunerra: "#f2b25c", glacivar: "#8fdcff", verdalis: "#6be08a", pyrrhos: "#ff7a45", nimbara: "#e7b8ff", aurelia: "#ffd95a",
};
const PLANET_NAMES: Record<string, string> = {
  dunerra: "Dunerra", glacivar: "Glacivar", verdalis: "Verdalis", pyrrhos: "Pyrrhos", nimbara: "Nimbara", aurelia: "Aurelia Prime",
};

function nextSundayAfterWeeks(weeks: number): string {
  const d = new Date();
  d.setDate(d.getDate() + weeks * 7);
  d.setDate(d.getDate() + ((7 - d.getDay()) % 7));
  return isoDate(d);
}

function parseClock(v: string): number | null {
  const parts = v.trim().split(":").map((p) => Number(p));
  if (!v.trim() || parts.some((p) => !Number.isFinite(p) || p < 0)) return null;
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  return null;
}

export function Onboarding({ recalibrate = false }: { recalibrate?: boolean }) {
  const user = useUser();
  const nav = useNavigate();
  const toast = useToast();
  const plan = usePlan(recalibrate);
  const preview = usePreviewPlan();
  const createPlan = useCreatePlan();
  const updateProfile = useUpdateProfile();
  const p = user.profile;

  const [step, setStep] = useState(recalibrate ? 1 : 0);
  const [name, setName] = useState(user.display_name);
  const [blade, setBlade] = useState<BladeColor>(p.blade_color);
  const [units, setUnits] = useState<Units>(p.units);
  const [ability, setAbility] = useState<Ability>(p.ability ?? "returning");
  const [raceName, setRaceName] = useState(p.race_name ?? "");
  const [raceDate, setRaceDate] = useState(p.race_date && recalibrate ? p.race_date : nextSundayAfterWeeks(28));
  const [goal, setGoal] = useState(p.goal_time_sec ? clock(p.goal_time_sec) : "");
  const [fiveK, setFiveK] = useState(p.recent_5k_sec ? clock(p.recent_5k_sec) : "");
  const [days, setDays] = useState(p.days_per_week || 4);
  const [lrDay, setLrDay] = useState(p.long_run_day ?? 5);
  const [strength, setStrength] = useState(plan.data?.params?.strength ?? true);
  const [reminder, setReminder] = useState(p.reminder_time || "07:00");
  const [jumping, setJumping] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.dataset.blade = blade;
  }, [blade]);

  const input: PlanInput = useMemo(() => ({
    race_date: raceDate,
    race_name: raceName.trim() || null,
    ability,
    days_per_week: days,
    long_run_day: lrDay,
    recent_5k_sec: parseClock(fiveK),
    goal_time_sec: parseClock(goal.split(":").length === 2 ? `${goal}:00` : goal),
    strength,
  }), [raceDate, raceName, ability, days, lrDay, fiveK, goal, strength]);

  const steps = ["Pilot", "Origin", "Target", "Schedule", "Briefing"];
  const goNext = () => {
    setError(null);
    if (step === 3) preview.mutate(input, { onError: (e) => setError(errorMessage(e)) });
    setStep((s) => Math.min(4, s + 1));
  };

  async function engage() {
    setError(null);
    try {
      await updateProfile.mutateAsync({ display_name: name.trim() || user.display_name, blade_color: blade, units, reminder_time: reminder });
      await createPlan.mutateAsync(input);
      setJumping(true);
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  const fiveKInvalid = fiveK.trim() !== "" && input.recent_5k_sec === null;
  const goalInvalid = goal.trim() !== "" && input.goal_time_sec === null;

  return (
    <main className="page page--bare onboarding">
      {jumping && (
        <Hyperspace
          onDone={() => {
            if (recalibrate) {
              toast("New flight plan locked in.");
              nav("/missions", { replace: true });
            } else nav("/", { replace: true });
          }}
        />
      )}
      <div className="row row--between">
        {step > (recalibrate ? 1 : 0) ? (
          <button className="topbar__back" onClick={() => setStep(step - 1)}><Icon name="chevronLeft" size={18} /> Back</button>
        ) : recalibrate ? (
          <button className="topbar__back" onClick={() => nav(-1)}><Icon name="chevronLeft" size={18} /> Cancel</button>
        ) : <span />}
        <div className="steps" aria-label={`Step ${step + 1} of ${steps.length}`}>
          {steps.map((s, i) => <i key={s} className={i <= step ? "on" : ""} />)}
        </div>
      </div>

      {step === 0 && (
        <section className="stack stack--lg">
          <div className="droid">
            <DroidBot mood="happy" />
            <div className="droid__bubble">
              <div className="droid__name">BX-42</div>
              Greetings, pilot. I'm BX-42, your coaching droid. Let's plot your course to 42.195 kilometres.
            </div>
          </div>
          <Field label="Pilot name">
            <input className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={40} />
          </Field>
          <div className="field">
            <span>Choose your blade</span>
            <div className="blade-picker" role="radiogroup" aria-label="Blade colour">
              {BLADES.map((b) => (
                <button key={b.value} type="button" role="radio" aria-checked={blade === b.value} data-blade={b.value}
                  className={`blade-swatch${blade === b.value ? " on" : ""}`} onClick={() => setBlade(b.value)}>
                  <i />
                  <span>{b.label}</span>
                </button>
              ))}
            </div>
            <span className="field-hint">Your blade colour lights up the whole interface. Change it any time.</span>
          </div>
          <div className="field">
            <span>Units</span>
            <Segmented label="Units" value={units} onChange={setUnits} options={[{ value: "km", label: "Kilometres" }, { value: "mi", label: "Miles" }]} />
          </div>
        </section>
      )}

      {step === 1 && (
        <section className="stack">
          <h1>Where does your journey start?</h1>
          <p className="dim">Be honest — the plan protects you from doing too much too soon.</p>
          {ABILITIES.map((a) => (
            <button key={a.value} type="button" className="choice" aria-pressed={ability === a.value} onClick={() => setAbility(a.value)}>
              <Icon name={a.value === "couch" ? "k_runwalk" : a.value === "returning" ? "k_easy" : a.value === "base" ? "k_strides" : "k_tempo"} size={26} className="blade-text" />
              <div>
                <h3>{a.title}</h3>
                <p className="small dim">{a.desc}</p>
              </div>
            </button>
          ))}
        </section>
      )}

      {step === 2 && (
        <section className="stack">
          <h1>Lock in your target</h1>
          <Field label="Race (optional)">
            <input className="input" value={raceName} onChange={(e) => setRaceName(e.target.value)} placeholder="e.g. Tel Aviv Marathon" maxLength={80} />
          </Field>
          <Field label="Race date" hint={ability === "couch" || ability === "returning" ? "We recommend at least 6–8 months for your starting point." : undefined}>
            <input className="input" type="date" value={raceDate} min={addDays(isoDate(new Date()), 56)} onChange={(e) => setRaceDate(e.target.value)} required />
          </Field>
          <div className="row row--wrap" style={{ gap: 8 }}>
            {[24, 28, 32, 36].map((w) => (
              <button key={w} type="button" className="chip" aria-pressed={raceDate === nextSundayAfterWeeks(w)} onClick={() => setRaceDate(nextSundayAfterWeeks(w))}>
                ~{Math.round(w / 4.345)} months
              </button>
            ))}
          </div>
          <Field label="Goal time (optional)" hint="h:mm — leave empty if the goal is simply to finish strong." error={goalInvalid ? "Use h:mm, e.g. 4:45" : undefined}>
            <input className="input" inputMode="numeric" value={goal} onChange={(e) => setGoal(e.target.value)} placeholder="e.g. 4:45" />
          </Field>
          <Field label="Recent 5K time (optional)" hint="mm:ss — unlocks personal pace targets. Skip it if you haven't run one lately." error={fiveKInvalid ? "Use mm:ss, e.g. 32:30" : undefined}>
            <input className="input" inputMode="numeric" value={fiveK} onChange={(e) => setFiveK(e.target.value)} placeholder="e.g. 32:30" />
          </Field>
        </section>
      )}

      {step === 3 && (
        <section className="stack stack--lg">
          <h1>Flight schedule</h1>
          <div className="field">
            <span>Running days per week</span>
            <Segmented label="Running days per week" value={days} onChange={setDays} options={[3, 4, 5, 6].map((d) => ({ value: d, label: String(d) }))} />
            <span className="field-hint">{days === 3 ? "Minimal but effective — great for busy weeks." : days === 4 ? "The sweet spot for most first marathons." : "More volume — only if your body is used to it."}</span>
          </div>
          <div className="field">
            <span>Long-run day (boss battles)</span>
            <div className="day-picker">
              {DAY_NAMES.map((d, i) => (
                <button key={d} type="button" aria-pressed={lrDay === i} aria-label={DAY_NAMES_LONG[i]} onClick={() => setLrDay(i)}>{d}</button>
              ))}
            </div>
          </div>
          <label className="toggle-row">
            <div>
              <b>Droid maintenance</b>
              <p className="small dim">Short strength sessions on rest days. Strongly recommended for injury prevention.</p>
            </div>
            <input type="checkbox" className="toggle" checked={strength} onChange={(e) => setStrength(e.target.checked)} />
          </label>
          <Field label="Mission reminder time" hint="Used for your iPhone Calendar subscription (Settings).">
            <input className="input" type="time" value={reminder} onChange={(e) => setReminder(e.target.value)} />
          </Field>
        </section>
      )}

      {step === 4 && (
        <section className="stack">
          <h1>Mission briefing</h1>
          {preview.isPending && <div className="holo empty"><div className="spinner" /><p>BX-42 is plotting your course…</p></div>}
          {preview.data && <Briefing s={preview.data.summary} units={units} />}
        </section>
      )}

      {error && <div className="form-error" role="alert">{error}</div>}

      <div className="onboarding__cta">
        {step < 4 ? (
          <button className="btn btn--primary btn--block" onClick={goNext} disabled={(step === 2 && (fiveKInvalid || goalInvalid || !raceDate)) || (step === 0 && !name.trim())}>
            Continue <Icon name="chevronRight" size={18} />
          </button>
        ) : (
          <button className="btn btn--primary btn--block" onClick={engage} disabled={!preview.data || createPlan.isPending || updateProfile.isPending}>
            <Icon name="launch" /> {createPlan.isPending ? "Plotting…" : recalibrate ? "Lock in new plan" : "Engage hyperdrive"}
          </button>
        )}
      </div>
    </main>
  );
}

function Briefing({ s, units }: { s: PlanSummary; units: Units }) {
  return (
    <div className="stack">
      <div className="holo holo--hud stack">
        <div className="grid-3">
          <div className="stat"><span className="stat__value">{s.weeks}</span><span className="stat__label">Weeks</span></div>
          <div className="stat"><span className="stat__value">{dist(s.peak_long_run_km, units, 0)}<small>{distLabel(units)}</small></span><span className="stat__label">Longest run</span></div>
          <div className="stat"><span className="stat__value">{dist(s.total_km, units, 0)}<small>{distLabel(units)}</small></span><span className="stat__label">Total</span></div>
        </div>
        <p className="small dim">Race day: <b className="gold">{longDate(s.race_date)}</b></p>
      </div>
      <div className="holo stack">
        <span className="label">Your route through the galaxy</span>
        {s.phases.map((ph) => (
          <div key={ph.phase} className="row">
            <Planet code={ph.planet} color={PLANET_COLORS[ph.planet]} size={40} />
            <div className="grow">
              <b>{PLANET_NAMES[ph.planet]}</b>
              <div className="small dim">
                {ph.phase === "race" ? "Race week" : `Weeks ${ph.start_week}–${ph.end_week}`} · {phaseBlurb(ph.phase)}
              </div>
            </div>
          </div>
        ))}
      </div>
      {s.paces && (
        <div className="holo stack stack--sm">
          <span className="label">Your pace zones</span>
          <div className="row row--between small"><span>Easy</span><b className="num">{pace(s.paces.easy[0], units)}–{pace(s.paces.easy[1], units)} {paceLabel(units)}</b></div>
          <div className="row row--between small"><span>Tempo</span><b className="num">{pace(s.paces.tempo[0], units)}–{pace(s.paces.tempo[1], units)} {paceLabel(units)}</b></div>
          <div className="row row--between small"><span>Marathon</span><b className="num">{pace(s.paces.marathon, units)} {paceLabel(units)}</b></div>
          <p className="tiny faint">Projection: {clock(s.paces.projected_marathon_sec)} — optimistic until your long runs catch up.</p>
        </div>
      )}
      {s.warnings.map((w) => (
        <div key={w} className="holo holo--flat row" style={{ alignItems: "flex-start", borderColor: "rgba(255,181,71,.4)" }}>
          <Icon name="warning" className="gold" />
          <p className="small">{w}</p>
        </div>
      ))}
      <p className="small dim">
        Every 4th week is a lighter "cutback" week, and the last three weeks taper so you arrive fresh. Missions are
        flexible — move or skip them when life happens.
      </p>
    </div>
  );
}

function phaseBlurb(phase: string): string {
  return ({
    foundation: "run/walk foundation",
    base: "easy aerobic base",
    build: "longer runs, first tempo work",
    peak: "the toughest boss fights",
    taper: "recover and sharpen",
    race: "the final jump",
  } as Record<string, string>)[phase] ?? phase;
}
