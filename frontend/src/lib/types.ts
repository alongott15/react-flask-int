export type Units = "km" | "mi";
export type BladeColor = "cyan" | "emerald" | "violet" | "amber" | "crimson" | "solar" | "nebula" | "frost";
export interface ShipLoadout { hull: string; engine: string; paint: string }
export type Ability = "couch" | "returning" | "base" | "trained";

export interface Profile {
  units: Units;
  blade_color: BladeColor;
  ability: Ability;
  days_per_week: number;
  long_run_day: number;
  race_date: string | null;
  race_name: string | null;
  goal_time_sec: number | null;
  recent_5k_sec: number | null;
  timezone: string;
  reminder_time: string;
  onboarded: boolean;
  intro_seen: boolean;
  droid_skin: string;
  title: string;
  ship: ShipLoadout;
  story_seen: string[];
}

export interface User {
  id: string;
  email: string;
  display_name: string;
  created_at: string;
  has_password: boolean;
  passkey_count: number;
  calendar_enabled: boolean;
  profile: Profile;
}

export type MissionKind =
  | "runwalk" | "easy" | "strides" | "long" | "tempo" | "intervals" | "fartlek" | "hills" | "shakeout" | "race" | "strength";

export type MissionStatus =
  | "completed" | "partial" | "attempted" | "done" | "skipped" | "missed" | "today" | "upcoming";

export interface Segment { kind: string; sec: number }
export interface Structure {
  type?: "intervals" | "tempo";
  zone?: string;
  warmup_sec?: number;
  cooldown_sec?: number;
  reps?: number;
  segments?: Segment[];
  warmup_km?: number;
  main_km?: number;
  cooldown_km?: number;
  mp_km?: number;
}

export interface Mission {
  id: string;
  date: string;
  week_index: number;
  phase: string;
  planet: string;
  kind: MissionKind;
  title: string;
  briefing: string;
  instructions: string;
  intensity: string;
  target_distance_km: number | null;
  target_duration_sec: number | null;
  structure: Structure | null;
  status: MissionStatus;
  xp: number;
  run: { id: string; distance_km: number; duration_sec: number } | null;
}

export interface Paces {
  easy: [number, number];
  long: [number, number];
  marathon: number;
  tempo: [number, number];
  interval: [number, number];
  projected_marathon_sec: number;
}

export interface WeekSummary { week: number; phase: string; planet: string; start: string; km: number; long_run_km: number; cutback: boolean }
export interface PhaseSpan { phase: string; planet: string; start_week: number; end_week: number }

export interface PlanSummary {
  weeks: number;
  start_date: string;
  race_date: string;
  ability: Ability;
  recommended_weeks: number;
  total_km: number;
  peak_long_run_km: number;
  peak_week_km: number;
  foundation_weeks: number;
  phases: PhaseSpan[];
  weekly: WeekSummary[];
  warnings: string[];
  paces: Paces | null;
  goal_time_sec: number | null;
}

export interface Plan {
  id: string;
  created_at: string;
  start_date: string;
  race_date: string;
  weeks: number;
  params: PlanInput;
  summary: PlanSummary;
  workouts: Mission[];
}

export interface PlanInput {
  race_date: string;
  race_name?: string | null;
  ability: Ability;
  days_per_week: number;
  long_run_day: number;
  recent_5k_sec?: number | null;
  goal_time_sec?: number | null;
  strength?: boolean;
}

export interface Achievement {
  code: string;
  name: string;
  desc: string;
  xp: number;
  tier: "bronze" | "silver" | "gold" | "legendary";
  glyph: string;
  planet?: string;
  unlocked_at: string | null;
}

export interface Rank {
  index: number;
  name: string;
  base_name: string;
  threshold: number;
  next_threshold: number | null;
  next_name: string | null;
  progress: number;
}

export interface Heat { level: "cool" | "optimal" | "warm" | "hot" | "cooling"; acute_km: number; chronic_km: number; ratio: number }

export interface XpEvent { amount: number; reason: string; label: string; at: string; ref: string | null }

export interface PlanetState {
  code: string; name: string; phase: string; biome: string; color: string; boss: string; lore: string;
  missions: number; progress: number; status: "locked" | "active" | "liberated" | "visited" | "bypassed";
  start: string | null; end: string | null;
}

export interface GameState {
  xp: number;
  rank: Rank;
  legend: boolean;
  streak: { current: number; best: number };
  weeks: { start: string; score: number; cleared: boolean; flawless: boolean; evaluated: boolean; missions: number }[];
  planets: PlanetState[];
  achievements: Achievement[];
  unlocked_codes: string[];
  totals: { km: number; runs: number; seconds: number; longest_km: number };
  heat: Heat;
  recent_xp: XpEvent[];
  ranks: { threshold: number; name: string }[];
}

export interface Dashboard {
  today: string;
  plan: null | {
    id: string; weeks: number; week_index: number; race_date: string; race_name: string | null; days_to_race: number;
    phase: string;
    planet: { code: string; name: string; biome: string; color: string; boss: string; boss_code: string; ally: string; lore: string };
    warnings: string[]; paces: Paces | null;
  };
  today_missions: Mission[];
  next_mission: Mission | null;
  week: { start: string; missions: Mission[]; km_done: number; km_planned: number; score: number; run_missions: number };
  game: {
    xp: number; rank: Rank; legend: boolean; streak: { current: number; best: number }; heat: Heat;
    totals: GameState["totals"]; recent_unlocks: Achievement[]; recent_xp: XpEvent[];
    achievements_unlocked: number; achievements_total: number;
    unlocked_codes: string[]; credits: Credits;
  };
  loadout: Loadout;
  recovery: Recovery;
}

export interface Credits { earned: number; spent: number; balance: number }
export interface Loadout { hull: string; engine: string; paint: string; droid: string; blade: string; title: string; title_name: string }

export interface CheckIn {
  date: string; sleep: number; soreness: number; energy: number; pain: boolean; note: string | null;
  readiness: number; level: "green" | "amber" | "red";
}
export interface Advice { level: "green" | "amber" | "red" | null; suggest: "go" | "go-easy" | "easy" | "rest" | null; headline: string; text: string }
export interface Recovery { today: CheckIn | null; advice: Advice; recent: CheckIn[] }

export interface HangarItem {
  code: string; category: "hull" | "engine" | "paint" | "droid" | "blade" | "title"; value: string; name: string;
  cost: number; desc: string; owned: boolean; purchased: boolean; equipped: boolean; locked_reason: string | null;
}
export interface Hangar { credits: Credits; items: HangarItem[]; loadout: Loadout }

export interface RunSummary {
  id: string;
  started_at: string;
  local_date: string;
  distance_km: number;
  duration_sec: number;
  source: "manual" | "gps" | "gpx";
  rpe: number | null;
  workout_id: string | null;
  workout_title: string | null;
  workout_kind: MissionKind | null;
  has_route: boolean;
  route_preview: string | null;
}

export interface RunDetail extends RunSummary {
  elapsed_sec: number | null;
  notes: string | null;
  elevation_gain_m: number | null;
  avg_hr: number | null;
  splits: number[];
  route: string | null;
  created_at: string;
}

export interface Reward {
  xp_gained: number;
  credits_gained: number;
  xp_total: number;
  rank_up: boolean;
  rank: Rank;
  unlocked: Achievement[];
  streak: { current: number; best: number };
}

export interface RunSaveResponse {
  run: RunDetail;
  reward: Reward | null;
  duplicate: boolean;
  mission_status: "completed" | "partial" | "attempted" | null;
}

export function rewardTitle(status: RunSaveResponse["mission_status"]): string {
  return status === "completed" ? "Mission complete" : status === "partial" ? "Partial mission" : "Run logged";
}

export interface Stats {
  weeks: { start: string; km: number; planned_km: number; runs: number }[];
  bests: Record<"5k" | "10k" | "half" | "marathon", null | { run_id: string; date: string; pace_sec_per_km: number; estimated_sec: number }>;
  rpe: { date: string; rpe: number; km: number }[];
}

export interface SessionInfo { id: string; current: boolean; created_at: string; last_seen_at: string; user_agent: string | null; ip: string | null; method: string }
export interface PasskeyInfo { id: string; name: string; created_at: string; last_used_at: string | null; backed_up: boolean }
