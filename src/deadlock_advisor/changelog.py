"""What's new: the list of changes shown once, as a card, after the app updates.

Add a new entry at the TOP of ENTRIES when you ship something a player would notice. `id`
sorts by date ("2026-12-21", "2026-12-21.2" for a second one the same day); each item is a
key `cl.<item>` in every locales/<lang>.json. CI picks the version number by itself, so
entries are keyed by date, not by version.
"""
from __future__ import annotations

from . import __version__
from .config import Config, remember

ENTRIES: list[dict] = [
    {"id": "2026-12-22", "items": ["lane_swaps", "spikes", "community"]},
    {"id": "2026-12-21", "items": ["bot_match", "changelog"]},
]


def pending(cfg: Config) -> dict | None:
    """The card to show: entries newer than the last one the player dismissed (newest first).
    First run with nothing remembered shows just the latest entry."""
    seen = cfg.changelog_seen or ""
    entries = [e for e in ENTRIES if e["id"] > seen]
    if not seen:
        entries = entries[:1]
    if not entries:
        return None
    return {"version": __version__, "latest": ENTRIES[0]["id"], "entries": entries}


def mark_seen(cfg: Config) -> None:
    if ENTRIES:
        cfg.changelog_seen = ENTRIES[0]["id"]
        remember(cfg, "changelog_seen", cfg.changelog_seen)
