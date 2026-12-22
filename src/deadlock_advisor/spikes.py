"""Investment bonuses ("the 4.8k spike").

Every soul spent on items of one type (weapon, spirit, vitality) adds a stat bonus once the
total reaches a threshold; the bonus is lost if an item is sold. Table from
https://deadlock.wiki/Deadlock_items ("Investment bonuses", checked 2026-12-21; it can change
with a patch). Bonuses are accumulative: weapon damage %, spirit power, bonus health %.
"""
from __future__ import annotations

# souls -> accumulative bonus for (weapon, spirit, vitality)
THRESHOLDS: list[tuple[int, int, int, int]] = [
    (800, 9, 7, 9), (1600, 12, 11, 12), (2400, 15, 15, 15), (3200, 18, 19, 20),
    (4800, 46, 38, 38), (6400, 54, 45, 42), (8000, 62, 52, 46), (11200, 74, 59, 50),
    (16000, 86, 66, 54), (22400, 100, 75, 60), (28800, 115, 100, 66),
]
SLOTS = ("weapon", "spirit", "vitality")
BIG_SPIKE = 4800  # the jump players talk about


def bonus_at(slot: str, invested: int) -> int:
    col = SLOTS.index(slot) + 1
    got = 0
    for row in THRESHOLDS:
        if invested >= row[0]:
            got = row[col]
    return got


def next_step(slot: str, invested: int) -> dict | None:
    """The next threshold above `invested`: souls missing and the bonus it gives."""
    col = SLOTS.index(slot) + 1
    for row in THRESHOLDS:
        if row[0] > invested:
            return {"at": row[0], "missing": row[0] - invested, "bonus": row[col]}
    return None


def summarize(items: list[dict]) -> dict[str, dict]:
    """Per type: souls invested, bonus reached and the next step, for the items you end up
    owning. Components (`upgrades_to`) are absorbed by their upgrade; items sold after the
    lane are no longer owned."""
    out = {}
    for slot in SLOTS:
        invested = sum(i["cost"] for i in items
                       if i.get("slot") == slot and "upgrades_to" not in i and not i.get("sell_after_lane"))
        out[slot] = {"invested": invested, "bonus": bonus_at(slot, invested),
                     "next": next_step(slot, invested)}
    return out
