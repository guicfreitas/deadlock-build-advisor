"""Win rates of builds other players published, for your hero.

deadlock-api reports a win rate per published build (`hero_build_id`, the build a player had
selected when the match started). That number is for all matches, not for this lobby, so
each item also shows its win rate against the enemies of the current match, from the
recommendation (`item_wr` / `item_lift`), and the build gets the average of those edges.
"""
from __future__ import annotations

from .api import DeadlockApi

MIN_MATCHES = 100        # a build with fewer games says nothing
PRIOR = 100              # pseudo-matches pulling a small build's win rate toward 50%


def _shrunk(b: dict) -> float:
    return (b["wins"] + PRIOR * 0.5) / (b["matches"] + PRIOR)


def top_builds(api: DeadlockApi, hero_id: int, filters: dict, known_items: set[int], n: int = 3) -> list[dict]:
    """The `n` published builds with the best (shrunk) win rate: name, win rate, matches, item ids."""
    f = {"game_mode": "normal"} | {k: v for k, v in filters.items() if v}
    stats = api.hero_build_stats(hero_ids=hero_id, min_matches=MIN_MATCHES, **f)
    stats = [s for s in stats if s.get("hero_build_id") and s.get("matches")]
    stats.sort(key=_shrunk, reverse=True)
    out = []
    for s in stats:
        if len(out) >= n:
            break
        try:
            found = api.build(s["hero_build_id"])
        except Exception:  # noqa: BLE001 - a build that can't be read is just skipped
            continue
        items = _items_of(found, known_items)
        if not items:
            continue
        out.append({"id": s["hero_build_id"], "name": found.get("name") or "",
                    "wr": round(100 * s["wins"] / s["matches"], 1), "matches": s["matches"],
                    "items": items})
    return out


def _items_of(build: dict, known_items: set[int]) -> list[int]:
    seen: list[int] = []
    for cat in (build.get("details") or {}).get("mod_categories") or []:
        for m in cat.get("mods") or []:
            iid = m.get("ability_id")
            if iid in known_items and iid not in seen:
                seen.append(iid)
    return seen


def annotate(builds: list[dict], rec: dict, views: dict[int, dict]) -> list[dict]:
    """Add this lobby's numbers: every item's win rate against these enemies and the build's
    average edge (percentage points) over the items that have one."""
    wr = {int(k): v for k, v in (rec.get("item_wr") or {}).items()}
    lift = {int(k): v for k, v in (rec.get("item_lift") or {}).items()}
    out = []
    for b in builds:
        items = [views[i] | {"wr": wr.get(i), "lift": lift.get(i)} for i in b["items"] if i in views]
        lifts = [x["lift"] for x in items if x["lift"] is not None]
        out.append(b | {"items": items, "lobby_lift": round(sum(lifts) / len(lifts), 1) if lifts else None})
    return out
