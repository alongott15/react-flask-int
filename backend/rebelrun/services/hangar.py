"""Hangar: unlockable cosmetics bought with credits earned by training.

* Credits are derived from XP (1 credit per CREDIT_RATE XP), minus what was spent.
  Like XP they can't be farmed or double-counted: the ledger is the user's data.
* Free items are owned automatically; achievement-gated free items (titles)
  unlock the moment the achievement does.
* Everything is validated server-side: requirements, balance, ownership on equip.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import Profile, Unlock, User
from . import lore

CREDIT_RATE = 4

BASE_BLADES = ("cyan", "emerald", "violet", "amber", "crimson")

ITEMS: list[dict[str, Any]] = [
    # --- blades
    *[{"code": f"blade_{b}", "category": "blade", "value": b, "name": f"{b.title()} blade", "cost": 0,
       "desc": "Standard-issue Rebel blade crystal."} for b in BASE_BLADES],
    {"code": "blade_solar", "category": "blade", "value": "solar", "name": "Solar blade", "cost": 600, "rank": 2,
     "desc": "White-gold crystal grown under twin suns."},
    {"code": "blade_nebula", "category": "blade", "value": "nebula", "name": "Nebula blade", "cost": 800, "rank": 3,
     "desc": "A rare pink crystal harvested from a dying nebula."},
    {"code": "blade_frost", "category": "blade", "value": "frost", "name": "Frost blade", "cost": 900,
     "achievement": "liberated_glacivar", "desc": "Cut from the heart of Glacivar's ice."},
    # --- droid skins
    {"code": "droid_classic", "category": "droid", "value": "classic", "name": "Classic chrome", "cost": 0,
     "desc": "BX-42's factory finish."},
    {"code": "droid_dune", "category": "droid", "value": "dune", "name": "Dune rust", "cost": 300,
     "achievement": "liberated_dunerra", "desc": "Sand-blasted plating, a souvenir from Dunerra."},
    {"code": "droid_glacier", "category": "droid", "value": "glacier", "name": "Glacier white", "cost": 500,
     "achievement": "liberated_glacivar", "desc": "Arctic camouflage from Kiri's scouts."},
    {"code": "droid_canopy", "category": "droid", "value": "canopy", "name": "Canopy camo", "cost": 700,
     "achievement": "liberated_verdalis", "desc": "Ranger-issue forest pattern."},
    {"code": "droid_ember", "category": "droid", "value": "ember", "name": "Ember forge", "cost": 900,
     "achievement": "liberated_pyrrhos", "desc": "Heat-treated in Vorrhal's own foundry."},
    {"code": "droid_aurum", "category": "droid", "value": "aurum", "name": "Aurum plating", "cost": 2000, "rank": 6,
     "desc": "Gold plating reserved for Rebel commanders."},
    # --- starship hulls
    {"code": "hull_scout", "category": "hull", "value": "scout", "name": "Scout skiff", "cost": 0,
     "desc": "Small, nimble and a little rattly."},
    {"code": "hull_interceptor", "category": "hull", "value": "interceptor", "name": "Interceptor", "cost": 800, "rank": 3,
     "desc": "Swept wings built for speed."},
    {"code": "hull_cruiser", "category": "hull", "value": "cruiser", "name": "Courier cruiser", "cost": 1500, "rank": 5,
     "desc": "Twin nacelles and room for a whole message corps."},
    {"code": "hull_flagship", "category": "hull", "value": "flagship", "name": "Rebel flagship", "cost": 3000, "rank": 8,
     "desc": "The ship they write songs about."},
    # --- engines
    {"code": "engine_standard", "category": "engine", "value": "standard", "name": "Standard thrusters", "cost": 0,
     "desc": "Glows in your blade colour."},
    {"code": "engine_ion", "category": "engine", "value": "ion", "name": "Twin ion drive", "cost": 400, "rank": 1,
     "desc": "A cold blue double burn."},
    {"code": "engine_hyper", "category": "engine", "value": "hyper", "name": "Hyperdrive core", "cost": 1000, "rank": 4,
     "desc": "Violet-white flare that bends starlight."},
    # --- paint
    {"code": "paint_rebel", "category": "paint", "value": "rebel", "name": "Rebel white", "cost": 0,
     "desc": "Classic white with orange stripes."},
    {"code": "paint_sand", "category": "paint", "value": "sand", "name": "Desert sand", "cost": 200,
     "desc": "Blends into Dunerra's dunes."},
    {"code": "paint_midnight", "category": "paint", "value": "midnight", "name": "Midnight", "cost": 300,
     "desc": "For night-shift couriers."},
    {"code": "paint_crimson", "category": "paint", "value": "crimson", "name": "Crimson stripe", "cost": 400, "rank": 2,
     "desc": "Loud, proud and unmissable."},
    # --- titles (free once earned)
    {"code": "title_recruit", "category": "title", "value": "Recruit", "name": "Recruit", "cost": 0,
     "desc": "Every legend starts here."},
    {"code": "title_dune", "category": "title", "value": "Dune Runner", "name": "Dune Runner", "cost": 0,
     "achievement": "liberated_dunerra", "desc": "Liberated Dunerra."},
    {"code": "title_ice", "category": "title", "value": "Ice Breaker", "name": "Ice Breaker", "cost": 0,
     "achievement": "liberated_glacivar", "desc": "Liberated Glacivar."},
    {"code": "title_forest", "category": "title", "value": "Forest Ghost", "name": "Forest Ghost", "cost": 0,
     "achievement": "liberated_verdalis", "desc": "Liberated Verdalis."},
    {"code": "title_fire", "category": "title", "value": "Firewalker", "name": "Firewalker", "cost": 0,
     "achievement": "liberated_pyrrhos", "desc": "Liberated Pyrrhos."},
    {"code": "title_cloud", "category": "title", "value": "Cloud Dancer", "name": "Cloud Dancer", "cost": 0,
     "achievement": "liberated_nimbara", "desc": "Liberated Nimbara."},
    {"code": "title_comeback", "category": "title", "value": "Comeback Pilot", "name": "Comeback Pilot", "cost": 0,
     "achievement": "comeback", "desc": "Came back after a break. It counts."},
    {"code": "title_boss", "category": "title", "value": "Boss Slayer", "name": "Boss Slayer", "cost": 0,
     "achievement": "boss_15", "desc": "Defeated 15 long-run bosses."},
    {"code": "title_legend", "category": "title", "value": "Legend of the Long Run", "name": "Legend of the Long Run",
     "cost": 0, "achievement": "legend", "desc": "Ran the full 42.195 km."},
]
ITEM_BY_CODE = {i["code"]: i for i in ITEMS}
CATEGORIES = ("hull", "engine", "paint", "droid", "blade", "title")
DEFAULTS = {"hull": "scout", "engine": "standard", "paint": "rebel", "droid": "classic", "blade": "cyan",
            "title": "title_recruit"}


class HangarError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _requirement(item: dict[str, Any], rank_index: int, unlocked: set[str]) -> str | None:
    """Return a human-readable reason the item is locked, or None if requirements are met."""
    if "rank" in item and rank_index < item["rank"]:
        return f"Requires rank {lore.RANKS[item['rank']][1]}"
    ach = item.get("achievement")
    if ach and ach not in unlocked:
        return f"Requires: {lore.ACHIEVEMENT_BY_CODE[ach]['name']}"
    return None


def purchased_codes(user: User) -> set[str]:
    return {u.item_code for u in user.unlocks}


def owns(user: User, code: str, rank_index: int, unlocked: set[str]) -> bool:
    item = ITEM_BY_CODE.get(code)
    if item is None:
        return False
    if item["cost"] == 0:
        return _requirement(item, rank_index, unlocked) is None
    return code in purchased_codes(user)


def credits(user: User, xp: int) -> dict[str, int]:
    earned = xp // CREDIT_RATE
    spent = sum(u.cost for u in user.unlocks)
    return {"earned": earned, "spent": spent, "balance": earned - spent}


def loadout(profile: Profile, user: User, rank_index: int, unlocked: set[str]) -> dict[str, str]:
    """The equipped items, falling back to defaults for anything no longer owned."""
    ship = profile.ship or {}
    chosen = {
        "hull": ship.get("hull", DEFAULTS["hull"]),
        "engine": ship.get("engine", DEFAULTS["engine"]),
        "paint": ship.get("paint", DEFAULTS["paint"]),
        "droid": profile.droid_skin or DEFAULTS["droid"],
        "blade": profile.blade_color or DEFAULTS["blade"],
        "title": profile.title or DEFAULTS["title"],
    }
    out: dict[str, str] = {}
    for cat, value in chosen.items():
        code = value if cat == "title" else f"{cat}_{value}"
        out[cat] = value if owns(user, code, rank_index, unlocked) else DEFAULTS[cat]
    out["title_name"] = ITEM_BY_CODE[out["title"]]["value"]
    return out


def hangar_state(user: User, state: dict[str, Any]) -> dict[str, Any]:
    rank_index = state["rank"]["index"]
    unlocked = set(state["unlocked_codes"])
    lo = loadout(user.profile, user, rank_index, unlocked)
    bought = purchased_codes(user)
    items = []
    for it in ITEMS:
        reason = _requirement(it, rank_index, unlocked)
        owned = owns(user, it["code"], rank_index, unlocked)
        equipped_value = lo["title"] if it["category"] == "title" else lo[it["category"]]
        equipped = (it["code"] == equipped_value) if it["category"] == "title" else (it["value"] == equipped_value)
        items.append({
            **{k: it[k] for k in ("code", "category", "value", "name", "cost", "desc")},
            "owned": owned,
            "purchased": it["code"] in bought,
            "equipped": equipped,
            "locked_reason": None if owned else reason,
        })
    return {"credits": credits(user, state["xp"]), "items": items, "loadout": lo}


def purchase(user: User, code: str, state: dict[str, Any]) -> Unlock:
    item = ITEM_BY_CODE.get(code)
    if item is None:
        raise HangarError(404, "not_found", "That item doesn't exist.")
    rank_index = state["rank"]["index"]
    unlocked = set(state["unlocked_codes"])
    if item["cost"] == 0:
        raise HangarError(400, "free_item", "That item is free — just equip it once it's unlocked.")
    if code in purchased_codes(user):
        raise HangarError(409, "owned", "You already own that.")
    reason = _requirement(item, rank_index, unlocked)
    if reason:
        raise HangarError(403, "locked", reason)
    if credits(user, state["xp"])["balance"] < item["cost"]:
        raise HangarError(402, "insufficient_credits", "Not enough credits yet — keep flying missions.")
    unlock = Unlock(item_code=code, cost=item["cost"])
    user.unlocks.append(unlock)
    try:
        db.session.flush()
    except IntegrityError as exc:  # concurrent double purchase
        db.session.rollback()
        raise HangarError(409, "owned", "You already own that.") from exc
    return unlock


def equip(user: User, code: str, state: dict[str, Any]) -> None:
    item = ITEM_BY_CODE.get(code)
    if item is None:
        raise HangarError(404, "not_found", "That item doesn't exist.")
    if not owns(user, code, state["rank"]["index"], set(state["unlocked_codes"])):
        raise HangarError(403, "not_owned", "Unlock that item first.")
    p = user.profile
    cat = item["category"]
    if cat == "blade":
        p.blade_color = item["value"]
    elif cat == "droid":
        p.droid_skin = item["value"]
    elif cat == "title":
        p.title = item["code"]
    else:
        ship = dict(p.ship or {})  # reassign so SQLAlchemy detects the JSON change
        ship[cat] = item["value"]
        p.ship = ship
