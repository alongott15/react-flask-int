/** Spotify ("ship's radio"): all calls go through our server — no Spotify tokens in the browser. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type { MissionKind } from "./types";

export type Slot = "easy" | "long" | "quality" | "race" | "power";

export interface SpotifyItem { uri: string; name: string; subtitle?: string | null; image?: string | null }
export interface SoundtrackSettings {
  easy: SpotifyItem | null; long: SpotifyItem | null; quality: SpotifyItem | null; race: SpotifyItem | null;
  power: SpotifyItem | null; autoplay: boolean; shuffle: boolean;
}
export interface SpotifyStatus {
  configured: boolean; connected: boolean; display_name: string | null; product: string | null; premium: boolean;
  settings: SoundtrackSettings;
}
export interface NowPlaying {
  active: boolean; is_playing?: boolean; device?: string | null; track?: string | null; artists?: string | null;
  image?: string | null; uri?: string | null; progress_ms?: number | null; duration_ms?: number | null;
}

export const SLOT_INFO: Record<Slot, { title: string; hint: string }> = {
  easy: { title: "Patrol runs", hint: "Easy runs, run/walk and shakeouts" },
  long: { title: "Boss fights", hint: "Long runs — something to settle into" },
  quality: { title: "Quality missions", hint: "Tempo, intervals, fartlek and hills" },
  race: { title: "Race day", hint: "The final jump — 42.195 km" },
  power: { title: "Power song", hint: "One track to fire when you need a boost" },
};

export function slotFor(kind?: MissionKind | null): Exclude<Slot, "power"> {
  if (kind === "long") return "long";
  if (kind === "race") return "race";
  if (kind === "tempo" || kind === "intervals" || kind === "fartlek" || kind === "hills") return "quality";
  return "easy";
}

/** spotify:playlist:ID → https://open.spotify.com/playlist/ID (opens the Spotify app on iPhone). */
export function openUrl(uri?: string | null): string {
  const m = uri?.match(/^spotify:(playlist|album|track):([A-Za-z0-9]{22})$/);
  return m ? `https://open.spotify.com/${m[1]}/${m[2]}` : "https://open.spotify.com/";
}

const KEY = ["spotify"] as const;

export const useSpotifyStatus = () =>
  useQuery({ queryKey: KEY, queryFn: () => api<SpotifyStatus>("/spotify/status"), staleTime: 60_000 });

export const useSpotifyPlaylists = (enabled: boolean) =>
  useQuery({ queryKey: [...KEY, "playlists"], queryFn: () => api<{ items: SpotifyItem[] }>("/spotify/playlists"), enabled });

export const useSpotifySearch = (q: string) =>
  useQuery({
    queryKey: [...KEY, "search", q],
    queryFn: () => api<{ items: SpotifyItem[] }>(`/spotify/search?q=${encodeURIComponent(q)}`),
    enabled: q.trim().length >= 2,
    staleTime: 60_000,
  });

export const useNowPlaying = (enabled: boolean) =>
  useQuery({
    queryKey: [...KEY, "now"],
    queryFn: () => api<NowPlaying>("/spotify/now"),
    enabled,
    refetchInterval: enabled ? 15_000 : false,
    retry: false,
  });

export function useSaveSoundtrack() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (s: SoundtrackSettings) => api<SpotifyStatus>("/spotify/settings", { method: "PUT", body: s }),
    onSuccess: (st) => qc.setQueryData(KEY, st),
  });
}

export function useDisconnectSpotify() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<SpotifyStatus>("/spotify/disconnect", { method: "POST" }),
    onSuccess: (st) => qc.setQueryData(KEY, st),
  });
}

export async function connectSpotify(): Promise<void> {
  const { url } = await api<{ url: string }>("/spotify/connect", { method: "POST" });
  window.location.assign(url);
}

export const spotifyPlay = (slot: Slot) => api<{ ok: boolean; playing: SpotifyItem }>("/spotify/play", { method: "POST", body: { slot } });
export const spotifyControl = (action: "pause" | "resume" | "next" | "previous") =>
  api<{ ok: boolean }>("/spotify/control", { method: "POST", body: { action } });
