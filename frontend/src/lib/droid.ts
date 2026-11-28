/** BX-42, your coaching droid: short contextual messages. */
import type { Dashboard } from "./types";

const TIPS = [
  "Easy days easy, hard days hard. Most of your kilometres should feel almost too slow.",
  "If you can't speak in full sentences, you're not on an easy run anymore. Throttle back.",
  "Sleep is the most powerful recovery tech in the galaxy. Aim for 7–9 hours.",
  "New shoes? Break them in on short runs before trusting them on a boss mission.",
  "Practise fuelling on long runs. Race day is no time to test a new gel.",
  "Sore for more than three days, or pain that changes how you run? Rest and get it checked.",
  "Cadence tip: short, quick, light steps are kinder to your knees than long strides.",
  "Hydrate before you're thirsty on warm days, and add salt on runs over 90 minutes.",
  "Strength work twice a week cuts injury risk — that's why Droid Maintenance missions exist.",
  "Consistency beats intensity. Showing up every week is how marathoners are made.",
];

export function dailyTip(todayIso: string): string {
  const n = todayIso.split("-").reduce((a, b) => a + Number(b), 0);
  return TIPS[n % TIPS.length];
}

export function droidMessage(d: Dashboard, name: string): string {
  const first = name.split(" ")[0];
  const g = d.game;
  const scan = d.recovery?.today;
  if (scan && (scan.pain || scan.level === "red")) {
    return `Med-bay scan flagged you, ${first}. ${d.recovery.advice.headline}. Your health outranks any mission.`;
  }
  if (g.heat.level === "hot") {
    return `Reactor temperature critical, ${first}. This week is ${g.heat.ratio.toFixed(1)}× your usual load. Keep today easy — injuries end more campaigns than slow runs ever did.`;
  }
  if (d.plan && d.plan.days_to_race === 0) return `Race day, ${first}. Start slow, fuel early, and enjoy every kilometre. You earned this.`;
  if (d.plan && d.plan.days_to_race > 0 && d.plan.days_to_race <= 7) {
    return `${d.plan.days_to_race} day${d.plan.days_to_race === 1 ? "" : "s"} to the final jump. The hard work is banked — now we rest, sleep and stay calm.`;
  }
  const todayRun = d.today_missions.find((m) => m.kind !== "strength");
  if (todayRun && (todayRun.status === "completed" || todayRun.status === "partial")) {
    return todayRun.status === "completed"
      ? `Mission complete. Excellent flying, ${first}. Refuel with some protein and carbs and let the repairs begin.`
      : `Partial mission logged — that still counts. Every kilometre moves the campaign forward.`;
  }
  const missedRecently = d.week.missions.some((m) => m.status === "missed" && m.kind !== "strength");
  if (todayRun) {
    switch (todayRun.kind) {
      case "long":
        return `Boss detected: ${todayRun.title.replace("Boss: ", "")}. Start slower than feels right — bosses are outlasted, not out-sprinted.`;
      case "runwalk":
        return `Today we cross the dunes in bursts. Walk breaks are a strategy, not a weakness, ${first}.`;
      case "tempo":
      case "intervals":
      case "fartlek":
      case "hills":
        return `Quality mission today. Warm up properly, stay controlled, and stop a rep early if your form breaks.`;
      case "race":
        return `This is it. The capital awaits.`;
      default:
        return missedRecently
          ? `We missed a mission earlier this week. No shame — even the best pilots take detours. Today is a fresh jump.`
          : `Patrol run on the schedule. Keep it conversational and enjoy the ride.`;
    }
  }
  if (missedRecently) return `Even the best pilots take detours. No catch-up heroics — just fly the next mission as planned.`;
  if (g.streak.current >= 2) return `Hyperlane streak: ${g.streak.current} weeks. The galaxy is starting to talk about you, ${first}.`;
  if (g.heat.level === "cooling") return `Engines are cooling — your recent volume dipped. A gentle patrol run will warm them back up.`;
  if (d.today_missions.some((m) => m.kind === "strength")) return `Droid maintenance day. Twenty minutes of strength keeps the hull together for 42 km.`;
  return `Med-bay day. Rest is when your legs rebuild stronger. Hydrate, stretch, and sleep well.`;
}
