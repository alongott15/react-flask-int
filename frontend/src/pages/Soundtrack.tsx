import { useMemo, useState } from "react";
import { Link } from "react-router";
import { errorMessage } from "../lib/api";
import {
  SLOT_INFO, useSaveSoundtrack, useSpotifyPlaylists, useSpotifySearch, useSpotifyStatus,
  type Slot, type SoundtrackSettings, type SpotifyItem,
} from "../lib/spotify";
import { Cover } from "../components/Music";
import { Icon } from "../components/Icon";
import { ErrorPanel, Loading, Modal, PageTitle, TopBar, useToast } from "../components/ui";

const SLOTS: Slot[] = ["easy", "long", "quality", "race", "power"];

function ItemRow({ item, onPick, picked }: { item: SpotifyItem; onPick: () => void; picked?: boolean }) {
  return (
    <button className={`pick-row${picked ? " is-picked" : ""}`} onClick={onPick}>
      <Cover item={item} size={46} />
      <div className="grow">
        <b className="small">{item.name}</b>
        {item.subtitle && <div className="tiny dim">{item.subtitle}</div>}
      </div>
      {picked && <Icon name="check" className="blade-text" />}
    </button>
  );
}

function Picker({ slot, current, onPick, onClose }: { slot: Slot; current: SpotifyItem | null; onPick: (i: SpotifyItem) => void; onClose: () => void }) {
  const isTrack = slot === "power";
  const [q, setQ] = useState("");
  const playlists = useSpotifyPlaylists(!isTrack);
  const search = useSpotifySearch(isTrack ? q : "");
  const items = useMemo(() => {
    if (isTrack) return search.data?.items ?? [];
    const all = playlists.data?.items ?? [];
    return q ? all.filter((p) => p.name.toLowerCase().includes(q.toLowerCase())) : all;
  }, [isTrack, search.data, playlists.data, q]);
  const loading = isTrack ? search.isFetching : playlists.isLoading;
  const err = isTrack ? search.error : playlists.error;
  return (
    <Modal open onClose={onClose} label={`Choose ${SLOT_INFO[slot].title}`}>
      <div className="stack">
        <h2>{SLOT_INFO[slot].title}</h2>
        <input className="input" autoFocus placeholder={isTrack ? "Search Spotify for a song…" : "Filter your playlists…"}
          value={q} onChange={(e) => setQ(e.target.value)} />
        {err ? <div className="form-error">{errorMessage(err)}</div> : null}
        {loading && <div className="spinner" />}
        <div className="stack stack--sm pick-list">
          {items.map((i) => <ItemRow key={i.uri} item={i} picked={current?.uri === i.uri} onPick={() => onPick(i)} />)}
          {!loading && !items.length && (
            <p className="small dim center">{isTrack ? (q.length < 2 ? "Type at least 2 letters." : "No tracks found.") : "No playlists found."}</p>
          )}
        </div>
      </div>
    </Modal>
  );
}

export function Soundtrack() {
  const { data: status, isLoading, error, refetch } = useSpotifyStatus();
  const save = useSaveSoundtrack();
  const toast = useToast();
  const [picking, setPicking] = useState<Slot | null>(null);
  if (isLoading) return <Loading />;
  if (error || !status) return <main className="page"><TopBar back="/settings" /><ErrorPanel message={errorMessage(error)} onRetry={() => refetch()} /></main>;
  if (!status.connected) {
    return (
      <main className="page">
        <TopBar back="/settings" />
        <PageTitle kicker="Ship's radio" title="Mission soundtracks" />
        <div className="holo empty">
          <Icon name="music" size={32} />
          <p>Connect Spotify first.</p>
          <Link to="/settings#radio" className="btn btn--primary btn--sm">Go to settings</Link>
        </div>
      </main>
    );
  }
  const s = status.settings;
  const update = (patch: Partial<SoundtrackSettings>, msg?: string) =>
    save.mutate({ ...s, ...patch }, { onSuccess: () => msg && toast(msg), onError: (e) => toast(errorMessage(e), "error") });

  return (
    <main className="page">
      <TopBar back="/settings" />
      <PageTitle kicker="Ship's radio" title="Mission soundtracks">
        <p className="small dim">Give every mission type its own music. It starts in the Spotify app when you ignite{status.premium ? "" : " (Premium needed for autoplay)"}.</p>
      </PageTitle>

      {SLOTS.map((slot) => {
        const item = s[slot];
        return (
          <section key={slot} className={`holo holo--flat slot-card${slot === "power" ? " slot-card--power" : ""}`}>
            <div className="row">
              <Cover item={item} size={56} />
              <div className="grow">
                <span className="label">{SLOT_INFO[slot].title}</span>
                <div><b>{item ? item.name : "Not set"}</b></div>
                <div className="tiny dim">{item?.subtitle ?? SLOT_INFO[slot].hint}</div>
              </div>
            </div>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              {item && <button className="linkish small" onClick={() => update({ [slot]: null } as Partial<SoundtrackSettings>)}>Clear</button>}
              <button className="btn btn--ghost btn--sm" onClick={() => setPicking(slot)}>{item ? "Change" : "Choose"}</button>
            </div>
          </section>
        );
      })}

      <section className="holo stack">
        <label className="toggle-row">
          <div><b>Autoplay on ignite</b><p className="small dim">Start the mission's soundtrack when the countdown ends.</p></div>
          <input type="checkbox" className="toggle" checked={s.autoplay} onChange={(e) => update({ autoplay: e.target.checked })} />
        </label>
        <label className="toggle-row">
          <div><b>Shuffle playlists</b><p className="small dim">Different order every mission.</p></div>
          <input type="checkbox" className="toggle" checked={s.shuffle} onChange={(e) => update({ shuffle: e.target.checked })} />
        </label>
      </section>
      <p className="tiny faint">
        Tip: open the Spotify app once before a run so your iPhone shows up as an active device. Content and artwork
        provided by Spotify.
      </p>

      {picking && (
        <Picker slot={picking} current={s[picking]} onClose={() => setPicking(null)}
          onPick={(i) => { setPicking(null); update({ [picking]: i } as Partial<SoundtrackSettings>, `${SLOT_INFO[picking].title}: ${i.name}`); }} />
      )}
    </main>
  );
}
