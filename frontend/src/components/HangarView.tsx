import { useState } from "react";
import { errorMessage } from "../lib/api";
import { useHangar, useHangarAction } from "../lib/queries";
import type { HangarItem } from "../lib/types";
import { DroidBot } from "./Art";
import { Icon } from "./Icon";
import { Ship } from "./Ship";
import { ErrorPanel, Modal, useToast } from "./ui";

const SECTIONS: { cat: HangarItem["category"]; title: string; hint: string }[] = [
  { cat: "hull", title: "Starship hull", hint: "Bigger ships unlock as your rank grows." },
  { cat: "engine", title: "Engines", hint: "Exhaust colour and flare." },
  { cat: "paint", title: "Paint job", hint: "Look sharp in the hangar." },
  { cat: "droid", title: "BX-42 skins", hint: "Liberate planets to unlock souvenir finishes." },
  { cat: "blade", title: "Blade crystals", hint: "Your blade colour themes the whole app." },
  { cat: "title", title: "Titles", hint: "Free — earned by liberating planets and big achievements." },
];

function Preview({ item, current }: { item: HangarItem; current: { hull: string; engine: string; paint: string } }) {
  switch (item.category) {
    case "hull": return <Ship hull={item.value} engine={current.engine} paint={current.paint} size={96} />;
    case "engine": return <Ship hull={current.hull} engine={item.value} paint={current.paint} size={96} />;
    case "paint": return <Ship hull={current.hull} engine={current.engine} paint={item.value} size={96} />;
    case "droid": return <DroidBot skin={item.value} size={58} />;
    case "blade": return <span className="blade-swatch blade-swatch--mini" data-blade={item.value}><i /></span>;
    default: return <span className="title-plate">{item.value}</span>;
  }
}

export function HangarView() {
  const { data, isLoading, error, refetch } = useHangar();
  const act = useHangarAction();
  const toast = useToast();
  const [confirm, setConfirm] = useState<HangarItem | null>(null);
  if (isLoading) return <div className="loading-screen"><div className="spinner" /></div>;
  if (error || !data) return <ErrorPanel message={errorMessage(error)} onRetry={() => refetch()} />;
  const lo = data.loadout;
  const bal = data.credits.balance;

  const equip = (it: HangarItem) =>
    act.mutate({ action: "equip", code: it.code }, { onSuccess: () => toast(`${it.name} equipped.`), onError: (e) => toast(errorMessage(e), "error") });
  const buy = (it: HangarItem) =>
    act.mutate({ action: "purchase", code: it.code }, {
      onSuccess: () => {
        setConfirm(null);
        act.mutate({ action: "equip", code: it.code });
        toast(`Unlocked ${it.name}!`);
      },
      onError: (e) => { setConfirm(null); toast(errorMessage(e), "error"); },
    });

  return (
    <div className="stack">
      <section className="holo holo--hud hangar-hero">
        <div className="row row--between">
          <span className="label">Your hangar</span>
          <span className="credits"><Icon name="star" size={16} /> <b className="num">{bal.toLocaleString()}</b> credits</span>
        </div>
        <div className="hangar-stage">
          <Ship hull={lo.hull} engine={lo.engine} paint={lo.paint} size={220} />
          <div className="hangar-stage__droid"><DroidBot skin={lo.droid} size={56} /></div>
        </div>
        <div className="row row--between small">
          <span className="chip chip--gold">{lo.title_name}</span>
          <span className="tiny dim">Earn 1 credit for every 4 XP · {data.credits.earned.toLocaleString()} earned</span>
        </div>
      </section>

      {SECTIONS.map((s) => (
        <section key={s.cat} className="stack stack--sm">
          <div className="row row--between">
            <h3>{s.title}</h3>
          </div>
          <span className="tiny dim">{s.hint}</span>
          <div className="item-grid">
            {data.items.filter((i) => i.category === s.cat).map((it) => {
              const affordable = bal >= it.cost;
              return (
                <div key={it.code} className={`item-card${it.equipped ? " is-equipped" : ""}${!it.owned && it.locked_reason ? " is-locked" : ""}`}>
                  <div className="item-card__art"><Preview item={it} current={lo} /></div>
                  <b className="small">{it.name}</b>
                  <span className="tiny dim item-card__desc">{it.desc}</span>
                  {it.equipped ? (
                    <span className="chip chip--ok"><Icon name="check" size={12} /> Equipped</span>
                  ) : it.owned ? (
                    <button className="btn btn--ghost btn--sm" disabled={act.isPending} onClick={() => equip(it)}>Equip</button>
                  ) : it.locked_reason ? (
                    <span className="tiny item-card__lock"><Icon name="lock" size={12} /> {it.locked_reason}</span>
                  ) : (
                    <button className="btn btn--primary btn--sm" disabled={!affordable || act.isPending} onClick={() => setConfirm(it)}>
                      <Icon name="star" size={12} /> {it.cost.toLocaleString()}
                    </button>
                  )}
                  {!it.owned && it.locked_reason && it.cost > 0 && <span className="tiny faint">{it.cost.toLocaleString()} credits</span>}
                </div>
              );
            })}
          </div>
        </section>
      ))}

      <Modal open={!!confirm} onClose={() => setConfirm(null)} label="Confirm purchase" center>
        {confirm && (
          <div className="stack" style={{ alignItems: "center", textAlign: "center" }}>
            <Preview item={confirm} current={lo} />
            <h2>{confirm.name}</h2>
            <p className="small dim">{confirm.desc}</p>
            <p>Unlock for <b className="gold">{confirm.cost.toLocaleString()} credits</b>? You'll have {(bal - confirm.cost).toLocaleString()} left.</p>
            <button className="btn btn--primary btn--block" disabled={act.isPending} onClick={() => buy(confirm)}>Unlock &amp; equip</button>
            <button className="btn btn--ghost btn--block" onClick={() => setConfirm(null)}>Not now</button>
          </div>
        )}
      </Modal>
    </div>
  );
}
