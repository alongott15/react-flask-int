/**
 * GPS run tracker.
 *
 * - Wall-clock based timing (robust against throttled timers / backgrounding).
 * - Each pause starts a new track segment, so distance is never counted while paused.
 * - Filters inaccurate fixes, sub-accuracy jitter and impossible speed spikes.
 * - Checkpoints its state so an interrupted run (iOS reloads) can be resumed.
 */
import { haversine } from "./geo";
import { uuid } from "./format";

export type TrackPoint = [number, number, number]; // lat, lon, ms since start
export type TrackerState = "idle" | "running" | "paused" | "finished";

export interface TrackerSnapshot {
  version: 1;
  clientId: string;
  missionId: string | null;
  startedAt: number;
  state: TrackerState;
  segments: TrackPoint[][];
  distanceM: number;
  pausedMs: number;
  pauseStartedAt: number | null;
  finishedAt: number | null;
  gpsEnabled: boolean;
}

export interface GpsStatus {
  status: "off" | "searching" | "weak" | "good" | "denied" | "unavailable";
  accuracy: number | null;
}

const MAX_ACCURACY_M = 30;
const MAX_SPEED_MPS = 9; // ~32 km/h, far beyond running speed
const MAX_POINTS = 28000;

export class RunTracker {
  snap: TrackerSnapshot;
  gps: GpsStatus = { status: "off", accuracy: null };
  private watchId: number | null = null;
  private listeners = new Set<() => void>();
  private checkpointTimer: number | null = null;
  onCheckpoint?: (snap: TrackerSnapshot) => void;

  constructor(snapshot?: TrackerSnapshot) {
    this.snap = snapshot ?? RunTracker.blank(null);
  }

  static blank(missionId: string | null): TrackerSnapshot {
    return {
      version: 1, clientId: uuid(), missionId, startedAt: 0, state: "idle", segments: [[]], distanceM: 0,
      pausedMs: 0, pauseStartedAt: null, finishedAt: null, gpsEnabled: false,
    };
  }

  subscribe(fn: () => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private emit() {
    this.listeners.forEach((fn) => fn());
  }

  private checkpoint() {
    this.onCheckpoint?.(structuredClone(this.snap));
  }

  /** Start watching GPS before the run so the first fix is ready. */
  warmUpGps(): void {
    if (this.watchId !== null) return;
    if (!("geolocation" in navigator)) {
      this.gps = { status: "unavailable", accuracy: null };
      this.emit();
      return;
    }
    this.gps = { status: "searching", accuracy: null };
    this.watchId = navigator.geolocation.watchPosition(
      (pos) => this.onPosition(pos),
      (err) => {
        this.gps = { status: err.code === err.PERMISSION_DENIED ? "denied" : "unavailable", accuracy: null };
        this.emit();
      },
      { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 },
    );
    this.snap.gpsEnabled = true;
    this.emit();
  }

  stopGps(): void {
    if (this.watchId !== null) navigator.geolocation.clearWatch(this.watchId);
    this.watchId = null;
    this.gps = { status: "off", accuracy: null };
  }

  start(missionId: string | null): void {
    const now = Date.now();
    this.snap = { ...RunTracker.blank(missionId), startedAt: now, state: "running", gpsEnabled: this.watchId !== null };
    this.startCheckpoints();
    this.checkpoint();
    this.emit();
  }

  /** Resume a checkpointed run after the app was reloaded. */
  restore(): void {
    if (this.snap.state === "running" || this.snap.state === "paused") {
      if (this.snap.state === "running") this.snap.segments.push([]);
      this.startCheckpoints();
      if (this.snap.gpsEnabled) this.warmUpGps();
    }
    this.emit();
  }

  pause(): void {
    if (this.snap.state !== "running") return;
    this.snap.state = "paused";
    this.snap.pauseStartedAt = Date.now();
    this.checkpoint();
    this.emit();
  }

  resume(): void {
    if (this.snap.state !== "paused") return;
    this.snap.pausedMs += Date.now() - (this.snap.pauseStartedAt ?? Date.now());
    this.snap.pauseStartedAt = null;
    this.snap.segments.push([]);
    this.snap.state = "running";
    this.checkpoint();
    this.emit();
  }

  finish(): void {
    if (this.snap.state === "paused") this.resumeAccounting();
    this.snap.state = "finished";
    this.snap.finishedAt = Date.now();
    this.stopGps();
    this.stopCheckpoints();
    this.checkpoint();
    this.emit();
  }

  discard(): void {
    this.stopGps();
    this.stopCheckpoints();
    this.snap = RunTracker.blank(null);
    this.emit();
  }

  private resumeAccounting() {
    this.snap.pausedMs += Date.now() - (this.snap.pauseStartedAt ?? Date.now());
    this.snap.pauseStartedAt = null;
  }

  private startCheckpoints() {
    this.stopCheckpoints();
    this.checkpointTimer = window.setInterval(() => this.checkpoint(), 10000);
  }

  private stopCheckpoints() {
    if (this.checkpointTimer !== null) window.clearInterval(this.checkpointTimer);
    this.checkpointTimer = null;
  }

  movingSec(now = Date.now()): number {
    const s = this.snap;
    if (s.state === "idle") return 0;
    const end = s.finishedAt ?? now;
    const pausedNow = s.state === "paused" && s.pauseStartedAt ? now - s.pauseStartedAt : 0;
    return Math.max(0, (end - s.startedAt - s.pausedMs - pausedNow) / 1000);
  }

  elapsedSec(now = Date.now()): number {
    const s = this.snap;
    if (s.state === "idle") return 0;
    return Math.max(0, ((s.finishedAt ?? now) - s.startedAt) / 1000);
  }

  /** Rolling pace (sec/km) over roughly the last 30 seconds of the current segment. */
  currentPace(): number | null {
    const seg = this.snap.segments[this.snap.segments.length - 1];
    if (!seg || seg.length < 2) return null;
    const last = seg[seg.length - 1];
    let d = 0;
    let i = seg.length - 1;
    while (i > 0 && last[2] - seg[i - 1][2] <= 30000) {
      d += haversine(seg[i - 1][0], seg[i - 1][1], seg[i][0], seg[i][1]);
      i--;
    }
    const dt = (last[2] - seg[i][2]) / 1000;
    if (dt < 8 || d < 10) return null;
    return dt / (d / 1000);
  }

  pointCount(): number {
    return this.snap.segments.reduce((n, s) => n + s.length, 0);
  }

  private onPosition(pos: GeolocationPosition) {
    const { latitude, longitude, accuracy } = pos.coords;
    this.gps = { status: accuracy <= MAX_ACCURACY_M ? "good" : "weak", accuracy: Math.round(accuracy) };
    const s = this.snap;
    if (s.state !== "running" || accuracy > MAX_ACCURACY_M || this.pointCount() >= MAX_POINTS) {
      this.emit();
      return;
    }
    const t = Date.now() - s.startedAt;
    const seg = s.segments[s.segments.length - 1];
    const prev = seg[seg.length - 1];
    if (prev) {
      const d = haversine(prev[0], prev[1], latitude, longitude);
      const dt = (t - prev[2]) / 1000;
      if (dt <= 0 || d < Math.max(3, accuracy * 0.4)) {
        this.emit();
        return;
      }
      if (d / dt > MAX_SPEED_MPS) {
        this.emit();
        return;
      }
      s.distanceM += d;
    }
    seg.push([latitude, longitude, t]);
    this.emit();
  }
}
