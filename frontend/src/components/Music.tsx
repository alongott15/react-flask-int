import { useState } from "react";
import { Link } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { errorMessage } from "../lib/api";
import {
  connectSpotify, openUrl, SLOT_INFO, spotifyControl, spotifyPlay, useDisconnectSpotify, useNowPlaying,
  type Slot, type SpotifyItem, type SpotifyStatus,
} from "../lib/spotify";
import { Icon } from "./Icon";
import { useToast } from "./ui";

export function Cover({ item, size = 44 }: { item?: Pick<SpotifyItem, "image" | "name"> | null; size?: number }) {
  const [broken, setBroken] = useState(false);
  return item?.image && !broken ? (
    <img className="cover" src={item.image} alt="" width={size} height={size} loading="lazy" referrerPolicy="no-referrer" onError={() => setBroken(true)} />
  ) : (
    <span className="cover cover--empty" style={{ width: size, height: size }}><Icon name="music" size={size * 0.45} /></span>
  );
}

/** Launch bay: which soundtrack this mission will play. */
export function SoundtrackRow({ status, slot }: { status?: SpotifyStatus; slot: Exclude<Slot, "power"> }) {
  if (!status?.configured) return null;
  if (!status.connected) {
    return (
      <Link to="/settings#radio" className="holo holo--flat row music-row">
        <Icon name="music" className="blade-text" />
        <span className="small grow">Connect Spotify to give each mission its own soundtrack.</span>
        <Icon name="chevronRight" size={18} className="faint" />
      </Link>
    );
  }
  const item = status.settings[slot];
  return (
    <section className="holo holo--flat row music-row">
      <Cover item={item} />
      <div className="grow">
        <span className="label">Soundtrack · {SLOT_INFO[slot].title}</span>
        <div className="small"><b>{item ? item.name : "Not set"}</b></div>
        <div className="tiny dim">
          {!item ? "Pick a playlist for this mission type." : status.premium
            ? (status.settings.autoplay ? "Starts in Spotify when you ignite." : "Autoplay is off.")
            : "Free account: open it in Spotify before you start."}
        </div>
      </div>
      {item && !status.premium ? (
        <a className="btn btn--ghost btn--sm" href={openUrl(item.uri)} target="_blank" rel="noopener noreferrer">Open</a>
      ) : (
        <Link className="btn btn--ghost btn--sm" to="/soundtrack">{item ? "Change" : "Pick"}</Link>
      )}
    </section>
  );
}

/** Run screen mini-player: what's playing in the Spotify app, with remote controls. */
export function NowPlayingBar({ status, slot, onPower }: { status?: SpotifyStatus; slot: Exclude<Slot, "power">; onPower?: () => void }) {
  const enabled = Boolean(status?.connected);
  const np = useNowPlaying(enabled);
  const qc = useQueryClient();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (!enabled || !status) return null;
  const premium = status.premium;
  const refresh = () => setTimeout(() => void qc.invalidateQueries({ queryKey: ["spotify", "now"] }), 700);
  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await fn();
      refresh();
    } catch (e) {
      toast(errorMessage(e), "error");
    } finally {
      setBusy(false);
    }
  };
  const n = np.data;
  if (!n?.active) {
    return (
      <section className="now-playing now-playing--idle">
        <Icon name="music" className="faint" />
        <span className="small grow dim">Spotify isn't playing</span>
        {premium && status.settings[slot] && (
          <button className="btn btn--ghost btn--sm" disabled={busy} onClick={() => act(() => spotifyPlay(slot))}>Start soundtrack</button>
        )}
        <a className="btn btn--ghost btn--sm" href={openUrl(status.settings[slot]?.uri)} target="_blank" rel="noopener noreferrer">Open</a>
      </section>
    );
  }
  const pct = n.duration_ms ? Math.min(100, ((n.progress_ms ?? 0) / n.duration_ms) * 100) : 0;
  return (
    <section className="now-playing" aria-label="Now playing on Spotify">
      <Cover item={{ image: n.image, name: n.track ?? "" }} size={42} />
      <div className="grow now-playing__meta">
        <b className="small">{n.track ?? "Unknown track"}</b>
        <span className="tiny dim">{n.artists}{n.device ? ` · ${n.device}` : ""}</span>
        <div className="now-playing__progress"><i style={{ width: `${pct}%` }} /></div>
      </div>
      {premium ? (
        <div className="now-playing__controls">
          <button className="np-btn" aria-label="Previous track" disabled={busy} onClick={() => act(() => spotifyControl("previous"))}><Icon name="prev" size={18} /></button>
          <button className="np-btn np-btn--main" aria-label={n.is_playing ? "Pause music" : "Play music"} disabled={busy}
            onClick={() => act(() => spotifyControl(n.is_playing ? "pause" : "resume"))}>
            <Icon name={n.is_playing ? "pause" : "play"} size={18} strokeWidth={2.4} />
          </button>
          <button className="np-btn" aria-label="Next track" disabled={busy} onClick={() => act(() => spotifyControl("next"))}><Icon name="skip" size={18} /></button>
          {status.settings.power && (
            <button className="np-btn np-btn--power" aria-label="Play power song" disabled={busy}
              onClick={() => act(async () => { await spotifyPlay("power"); onPower?.(); })}>
              <Icon name="bolt" size={18} />
            </button>
          )}
        </div>
      ) : (
        <a className="btn btn--ghost btn--sm" href="https://open.spotify.com/" target="_blank" rel="noopener noreferrer">Spotify</a>
      )}
    </section>
  );
}

/** Settings card for the Spotify connection. */
export function RadioSettings({ status }: { status?: SpotifyStatus }) {
  const disconnect = useDisconnectSpotify();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (!status) return null;
  return (
    <section className="holo stack" id="radio">
      <span className="label">Ship's radio · Spotify</span>
      {!status.configured ? (
        <p className="small dim">
          Spotify isn't set up on this Rebel Run base yet. Add a <code>SPOTIFY_CLIENT_ID</code> to the server (see
          docs/DEPLOY.md) to give each mission its own soundtrack.
        </p>
      ) : !status.connected ? (
        <>
          <p className="small dim">
            Connect Spotify to start a playlist automatically when you ignite a mission, see what's playing on the run
            screen and fire a power song mid-run. Music plays in the Spotify app; Rebel Run is the remote.
          </p>
          <button className="btn btn--primary btn--block" disabled={busy} onClick={async () => {
            setBusy(true);
            try { await connectSpotify(); } catch (e) { toast(errorMessage(e), "error"); setBusy(false); }
          }}>
            <Icon name="music" /> Connect Spotify
          </button>
          <p className="tiny faint">Rebel Run asks only for playback and playlist access — never your email or payment details.</p>
        </>
      ) : (
        <>
          <div className="row">
            <Icon name="music" className="blade-text" />
            <div className="grow">
              <b>Connected{status.display_name ? ` as ${status.display_name}` : ""}</b>
              <div className="tiny dim">{status.premium ? "Premium · full remote control" : "Free account · playback control needs Premium; you can still open soundtracks in Spotify"}</div>
            </div>
            <span className={`chip ${status.premium ? "chip--ok" : ""}`}>{status.premium ? "Premium" : "Free"}</span>
          </div>
          <Link to="/soundtrack" className="btn btn--ghost btn--block"><Icon name="music" size={18} /> Mission soundtracks</Link>
          <button className="linkish small" onClick={() => disconnect.mutate(undefined, {
            onSuccess: () => toast("Spotify disconnected. You can also remove access at spotify.com/account/apps."),
            onError: (e) => toast(errorMessage(e), "error"),
          })}>Disconnect Spotify</button>
        </>
      )}
    </section>
  );
}
