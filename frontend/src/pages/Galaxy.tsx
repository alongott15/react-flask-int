import { useState } from "react";
import { useSearchParams } from "react-router";
import { useUser } from "../auth/AuthContext";
import { CREW, PLANET_CAST } from "../lib/crew";
import { Portrait } from "../components/Portrait";
import { Ship } from "../components/Ship";
import { CrewView } from "../components/Story";
import { HangarView } from "../components/HangarView";
import { errorMessage } from "../lib/api";
import { clock, dist, distLabel, humanDuration, pace, paceLabel, shortDate } from "../lib/format";
import { useGame, useHangar, useStats } from "../lib/queries";
import type { Achievement, GameState, PlanetState, ShipLoadout } from "../lib/types";
import { Emblem, Planet } from "../components/Art";
import { BladeBar } from "../components/BladeBar";
import { WeekChart } from "../components/Charts";
import { Icon } from "../components/Icon";
import { ErrorPanel, Loading, Modal, PageTitle, Segmented } from "../components/ui";

type Tab = "map" | "crew" | "hangar" | "badges";

const POS: [number, number][] = [[70, 380], [235, 318], [95, 238], [240, 160], [92, 92], [228, 34]];

function GalaxyMap({ planets, onPick, ship }: { planets: PlanetState[]; onPick: (p: PlanetState) => void; ship?: ShipLoadout }) {
  const activeIdx = Math.max(0, planets.findIndex((p) => p.status === "active"));
  const path = POS.map((p, i) => `${i ? "L" : "M"}${p[0]} ${p[1]}`).join(" ");
  const travelled = POS.slice(0, activeIdx + 1).map((p, i) => `${i ? "L" : "M"}${p[0]} ${p[1]}`).join(" ");
  return (
    <svg viewBox="0 0 320 420" width="100%" className="galaxy-map" role="img" aria-label="Galaxy map of your training phases">
      <path d={path} fill="none" stroke="rgba(150,185,255,.22)" strokeWidth="2" strokeDasharray="4 6" />
      {activeIdx > 0 && <path d={travelled} fill="none" stroke="var(--blade)" strokeWidth="2.5" style={{ filter: "drop-shadow(0 0 4px var(--blade))" }} />}
      {planets.map((p, i) => {
        const [x, y] = POS[i];
        const dim = p.status === "locked" || p.status === "bypassed";
        return (
          <g key={p.code} transform={`translate(${x - 30} ${y - 30})`} onClick={() => onPick(p)} style={{ cursor: "pointer" }} role="button"
            tabIndex={0} aria-label={`${p.name}: ${p.status}`} onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onPick(p)}>
            <Planet code={p.code} color={p.color} size={60} dim={dim} glow={p.status === "active"} />
            {p.missions > 0 && (
              <circle cx="30" cy="30" r="33" fill="none" stroke={p.color} strokeWidth="2.5" strokeDasharray={`${2 * Math.PI * 33 * p.progress} 999`} transform="rotate(-90 30 30)" opacity="0.9" />
            )}
            <text x={i % 2 ? -8 : 68} y="26" textAnchor={i % 2 ? "end" : "start"} fontFamily="Oxanium" fontWeight="700" fontSize="12" fill={dim ? "#66729a" : "#e9efff"}>{p.name}</text>
            <text x={i % 2 ? -8 : 68} y="41" textAnchor={i % 2 ? "end" : "start"} fontFamily="Oxanium" fontSize="9.5" fill="#a3afcf" letterSpacing="1">
              {p.status === "bypassed" ? "HYPERSPACE SKIP" : p.missions ? `${Math.round(p.progress * 100)}% · ${p.status.toUpperCase()}` : p.status.toUpperCase()}
            </text>
            {p.status === "active" && (
              <g transform="translate(6 -34)">
                <g className="map-ship"><Ship hull={ship?.hull} engine={ship?.engine} paint={ship?.paint} size={48} glow={false} /></g>
              </g>
            )}
          </g>
        );
      })}
    </svg>
  );
}

function RankPanel({ g }: { g: GameState }) {
  const [open, setOpen] = useState(false);
  return (
    <section className="holo holo--hud stack">
      <div className="row">
        <div className="rank-insignia" aria-hidden="true">
          {Array.from({ length: 10 }, (_, i) => <i key={i} className={i <= g.rank.index ? "on" : ""} />)}
        </div>
        <div className="grow">
          <span className="label">Rank {g.rank.index + 1} / {g.ranks.length}</span>
          <h2 className={g.legend ? "gold" : ""}>{g.rank.name}</h2>
          <span className="small dim num">{g.xp.toLocaleString()} XP</span>
        </div>
      </div>
      <BladeBar value={g.rank.progress} gold label="Progress to next rank" />
      {g.rank.next_name && <span className="tiny dim">{(g.rank.next_threshold! - g.xp).toLocaleString()} XP to {g.rank.next_name}</span>}
      <button className="linkish small" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Hide" : "Show"} rank ladder</button>
      {open && (
        <div className="list">
          {g.ranks.map((r, i) => (
            <div key={r.name} className="list-row">
              <span className={`status-dot ${i <= g.rank.index ? "completed" : "upcoming"}`} />
              <span className="grow">{r.name}</span>
              <span className="num small dim">{r.threshold.toLocaleString()} XP</span>
            </div>
          ))}
          <div className="list-row">
            <span className={`status-dot ${g.legend ? "completed" : "upcoming"}`} />
            <span className="grow gold">Legend of the Long Run</span>
            <span className="small dim">Finish the marathon</span>
          </div>
        </div>
      )}
      <div className="grid-3">
        <div className="stat"><span className="stat__value">{g.streak.current}</span><span className="stat__label">Wk streak</span></div>
        <div className="stat"><span className="stat__value">{g.streak.best}</span><span className="stat__label">Best streak</span></div>
        <div className="stat"><span className="stat__value">{g.totals.runs}</span><span className="stat__label">Runs</span></div>
      </div>
    </section>
  );
}

export function Galaxy() {
  const user = useUser();
  const units = user.profile.units;
  const { data: g, isLoading, error, refetch } = useGame();
  const stats = useStats();
  const hangar = useHangar();
  const [planet, setPlanet] = useState<PlanetState | null>(null);
  const [badge, setBadge] = useState<Achievement | null>(null);
  const [params, setParams] = useSearchParams();
  const tab = (["map", "crew", "hangar", "badges"].includes(params.get("tab") ?? "") ? params.get("tab") : "map") as Tab;
  const setTab = (t: Tab) => setParams(t === "map" ? {} : { tab: t }, { replace: true });

  if (isLoading) return <Loading />;
  if (error || !g) return <main className="page"><ErrorPanel message={errorMessage(error)} onRetry={() => refetch()} /></main>;
  const unlocked = g.achievements.filter((a) => a.unlocked_at);
  const locked = g.achievements.filter((a) => !a.unlocked_at);

  return (
    <main className="page">
      <PageTitle kicker="Campaign" title="Galaxy" />
      <RankPanel g={g} />
      <Segmented label="Galaxy sections" value={tab} onChange={setTab}
        options={[{ value: "map", label: "Map" }, { value: "crew", label: "Crew" }, { value: "hangar", label: "Hangar" }, { value: "badges", label: "Badges" }]} />

      {tab === "map" && (
        <section className="holo stack">
          <div className="row row--between">
            <span className="label">Route to Aurelia Prime</span>
            <span className="tiny dim">Tap a planet</span>
          </div>
          <GalaxyMap planets={g.planets} onPick={setPlanet} ship={hangar.data?.loadout} />
        </section>
      )}

      {tab === "crew" && <CrewView planets={g.planets} seen={user.profile.story_seen} />}
      {tab === "hangar" && <HangarView />}

      {tab === "badges" && <>
      <section className="holo stack">
        <div className="row row--between">
          <span className="label">Achievements</span>
          <span className="small dim num">{unlocked.length}/{g.achievements.length}</span>
        </div>
        <div className="badge-grid">
          {[...unlocked, ...locked].map((a) => (
            <button key={a.code} className={`badge-cell${a.unlocked_at ? "" : " is-locked"}`} onClick={() => setBadge(a)}>
              <Emblem a={a} size={56} locked={!a.unlocked_at} />
              <span className="tiny">{a.name}</span>
            </button>
          ))}
        </div>
      </section>

      <section className="holo stack">
        <span className="label">Weekly distance</span>
        {stats.data ? <WeekChart weeks={stats.data.weeks} units={units} /> : <div className="spinner" />}
      </section>

      <section className="holo stack">
        <span className="label">Records</span>
        <div className="grid-2">
          <div className="stat"><span className="stat__value">{dist(g.totals.km, units, 0)}<small>{distLabel(units)}</small></span><span className="stat__label">Total distance</span></div>
          <div className="stat"><span className="stat__value">{dist(g.totals.longest_km, units)}<small>{distLabel(units)}</small></span><span className="stat__label">Longest run</span></div>
          <div className="stat"><span className="stat__value">{humanDuration(g.totals.seconds)}</span><span className="stat__label">Time running</span></div>
        </div>
        {stats.data && (
          <div className="list">
            {(["5k", "10k", "half", "marathon"] as const).map((k) => {
              const b = stats.data!.bests[k];
              return (
                <div key={k} className="list-row">
                  <Icon name="trophy" size={18} className={b ? "gold" : "faint"} />
                  <span className="grow">{{ "5k": "5K", "10k": "10K", half: "Half marathon", marathon: "Marathon" }[k]}</span>
                  {b ? (
                    <span className="num small">{clock(b.estimated_sec)} <span className="faint">· {pace(b.pace_sec_per_km, units)}{paceLabel(units)} · {shortDate(b.date)}</span></span>
                  ) : <span className="small faint">Not yet</span>}
                </div>
              );
            })}
          </div>
        )}
        <p className="tiny faint">Records use the average pace of runs at least that long.</p>
      </section>
      </>}

      <Modal open={!!planet} onClose={() => setPlanet(null)} label="Planet details">
        {planet && (
          <div className="stack">
            <div className="row">
              <Planet code={planet.code} color={planet.color} size={72} glow />
              <div className="grow">
                <span className="label">{planet.biome}</span>
                <h2>{planet.name}</h2>
                <span className="small dim">{planet.start ? `${shortDate(planet.start)} – ${shortDate(planet.end!)}` : "Not part of your route"}</span>
              </div>
            </div>
            <p className="briefing">{planet.lore}</p>
            {PLANET_CAST[planet.code] && (
              <div className="grid-2">
                {[PLANET_CAST[planet.code].ally, PLANET_CAST[planet.code].boss].map((code) => (
                  <div key={code} className="row cast-chip">
                    <Portrait c={CREW[code]} size={40} dim={planet.status === "locked" && code !== "vela" && code !== "vane"} />
                    <div className="tiny">
                      <b>{planet.status === "locked" && code !== "vela" && code !== "vane" ? "???" : CREW[code].name}</b>
                      <div className="dim">{CREW[code].faction === "dominion" ? "Boss" : "Ally"}</div>
                    </div>
                  </div>
                ))}
              </div>
            )}
            {planet.missions > 0 && (
              <>
                <BladeBar value={planet.progress} label={`${planet.name} progress`} />
                <p className="small dim">{Math.round(planet.progress * 100)}% of {planet.missions} missions · boss: <b>{planet.boss}</b>. Reach 75% to liberate this world.</p>
              </>
            )}
          </div>
        )}
      </Modal>
      <Modal open={!!badge} onClose={() => setBadge(null)} label="Achievement" center>
        {badge && (
          <div className="stack center" style={{ alignItems: "center" }}>
            <Emblem a={badge} size={96} locked={!badge.unlocked_at} />
            <h2>{badge.name}</h2>
            <p className="dim">{badge.desc}</p>
            <span className="chip chip--gold">+{badge.xp} XP · {badge.tier}</span>
            {badge.unlocked_at && <span className="small faint">Unlocked {shortDate(badge.unlocked_at.slice(0, 10))}</span>}
            <button className="btn btn--ghost btn--block" onClick={() => setBadge(null)}>Close</button>
          </div>
        )}
      </Modal>
    </main>
  );
}
