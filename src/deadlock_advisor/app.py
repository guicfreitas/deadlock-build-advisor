"""Orchestrator: log events -> roster -> recommendation -> shared state for UI/overlay."""
from __future__ import annotations

import threading
import time
import traceback
from dataclasses import fields
from pathlib import Path

from . import community, counters, sound, steam, timers
from .api import DeadlockApi
from .config import Config
from .i18n import t
from .engine import DEFAULT_FILTERS, Catalog, EngineConfig, Recommender
from .live import Roster, fetch_roster, snapshot_items, watch_roster
from .logwatch import ConsoleLogWatcher, LogEvent


def _lane_key(roster: Roster) -> tuple:
    """What the build depends on: my hero, the enemy heroes in my lane and the whole enemy team
    (a hero outside my lane that changes alters the counters of the full build)."""
    return (roster.me.hero_id, tuple(sorted(p.hero_id for p in roster.lane_enemies)),
            tuple(sorted(p.hero_id for p in roster.enemies)))


class AppState:
    def __init__(self):
        self._lock = threading.Lock()
        self._data = {"status": "idle", "message": t("msg.waiting"), "match_id": None,
                      "roster": None, "recommendation": None, "updated_at": time.time(),
                      # changes on every start: an open page that sees a new one reloads itself
                      "boot": time.time()}
        self.version = 0

    def update(self, **kw):
        with self._lock:
            self._data.update(kw)
            self._data["updated_at"] = time.time()
            self.version += 1

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._data) | {"version": self.version}


class Advisor:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.state = AppState()
        self.api = DeadlockApi(Path(cfg.cache_dir), cfg.api_key)  # names follow i18n's language
        self.engine_cfg = self._engine_config()
        self.on_restart = None   # set by the launcher: relaunch the app (settings that need it)
        self.updater = None      # set by the launcher (updater.Updater)
        self._catalog: Catalog | None = None
        self._job_lock = threading.Lock()
        self._current_job: int | None = None
        self.watcher: ConsoleLogWatcher | None = None
        self.lane_watch_s = 300  # upper bound on watching for lane swaps (stops once lanes lock)
        self.items_every_s = 60  # how often to sample everyone's items during the match
        self._roster: Roster | None = None
        self._copied: list[int] | None = None   # item order of the build the player pasted in game
        self._announced: int | None = None      # match whose "build ready" beep already played
        self._game_start: float | None = None   # epoch of the match clock's 0:00 (from console.log)
        self._community_gen = 0                 # newest recommendation the builds card was made for

    def _engine_config(self) -> EngineConfig:
        ecfg = EngineConfig()
        for f in fields(EngineConfig):
            if f.name in self.cfg.engine and f.name != "filters":
                setattr(ecfg, f.name, self.cfg.engine[f.name])
        # user filters override single keys of the defaults; an old `"filters": {}` in a
        # settings file must not turn the rank default off
        ecfg.filters = DEFAULT_FILTERS | (self.cfg.engine.get("filters") or {})
        return ecfg

    def reload_settings(self) -> None:
        """Pick up settings changed on the settings screen (the ones that work live)."""
        self.engine_cfg = self._engine_config()
        self.api.api_key = self.cfg.api_key
        self.state.update(setup=self.setup_check())
        rec = self.state.snapshot().get("recommendation")
        if not self.cfg.show_build_winrates:
            self._community_gen += 1
            self.state.update(community=None)
        elif rec and not self.state.snapshot().get("community"):
            self._start_community(rec)

    @property
    def catalog(self) -> Catalog:
        if self._catalog is None:
            self._catalog = Catalog(self.api.heroes(), self.api.upgrade_items())  # in the app language
        return self._catalog

    @property
    def recommender(self) -> Recommender:
        return Recommender(self.api, self.catalog, self.engine_cfg)

    # ------------------------------------------------------------ lifecycle
    def setup_check(self) -> dict:
        return steam.check_setup(self.cfg.detect_game_dir() or None, self.cfg.detect_account_id()).as_dict()

    def start_watcher(self) -> None:
        log = self.cfg.console_log
        check = self.setup_check()
        self.state.update(setup=check)
        if not check["game_dir"]:
            self.state.update(status="setup", message=t("msg.no_game_dir"))
        elif check["condebug"] is False:
            self.state.update(status="setup", message=t("msg.no_condebug"))
        elif not log.exists():
            self.state.update(status="setup", message=t("msg.no_log"))
        self.watcher = ConsoleLogWatcher(log, self.on_log_event)
        self.watcher.start()

    def on_log_event(self, ev: LogEvent) -> None:
        if ev.kind == "match_found" and ev.match_id:
            self.start_match(ev.match_id)
        elif ev.kind == "game_started" and self.in_match:
            self.on_game_start(ev.ts or time.time())
        elif ev.kind in ("match_ended", "game_closed"):
            with self._job_lock:
                self._current_job = None
            self._game_start = None
            self.state.update(game_start=None, timers=None)
            snap = self.state.snapshot()
            if snap["status"] != "idle":
                self.state.update(status="idle", message=t("msg.match_ended"))

    def start_match(self, match_id: int) -> None:
        with self._job_lock:
            if self._current_job == match_id:
                return
            self._current_job = match_id
        self._copied = None
        self._game_start = None
        self.state.update(status="loading", match_id=match_id, roster=None, recommendation=None,
                          live_items=None, copied=None, game_start=None, timers=None,
                          message=t("msg.match_found", id=match_id))
        threading.Thread(target=self._match_job, args=(match_id,), daemon=True).start()

    @property
    def in_match(self) -> bool:
        """A match is being tracked (from "match found" until it ends)."""
        return self._current_job is not None

    def _still_current(self, match_id: int) -> bool:
        return self._current_job == match_id

    # ------------------------------------------------------------ sound and respawn timers
    def _announce_if_copyable(self, match_id: int | None) -> None:
        """Beep once per match when the build is ready AND can be copied (lanes final)."""
        if match_id is None or self._announced == match_id or not self._still_current(match_id):
            return
        snap = self.state.snapshot()
        roster = snap.get("roster") or {}
        if snap["status"] == "ready" and snap.get("recommendation") and roster.get("lanes_final"):
            self._announced = match_id
            if self.cfg.sound:
                sound.play("ready")

    def on_game_start(self, start: float) -> None:
        """The match clock hit 0:00 at `start`: show the respawn timers and warn before each."""
        match_id = self._current_job
        if match_id is None or self._game_start == start:
            return
        self._game_start = start
        self.state.update(game_start=start)
        threading.Thread(target=self._clock_watch, args=(match_id, start),
                         daemon=True, name="match-clock").start()

    def _clock_watch(self, match_id: int, start: float) -> None:
        fired: set[tuple[int, str]] = set()
        shown = None
        while self._still_current(match_id) and self._game_start == start:
            elapsed = time.time() - start
            nxt = timers.upcoming(elapsed, 5)
            if nxt != shown:  # the page counts down on its own; only the list changes
                shown = nxt
                self.state.update(timers=[{"key": k, "at": start + at} for at, k in nxt])
            for event in timers.due(elapsed):
                if event not in fired:
                    fired.add(event)
                    if self.cfg.sound and self.cfg.respawn_alerts:
                        sound.play("respawn")
            time.sleep(1)

    def _match_job(self, match_id: int) -> None:
        try:
            account = self.cfg.detect_account_id()
            if not account:
                raise RuntimeError(t("msg.no_account"))

            def status(msg: str):
                if self._still_current(match_id):
                    self.state.update(message=t("msg.match_progress", id=match_id, msg=msg))

            roster = fetch_roster(self.api, match_id, account, on_status=status)
            if not self._still_current(match_id):
                return
            if roster.game_mode == "street_brawl":
                self.state.update(status="idle", message=t("msg.street_brawl"))
                return
            self._apply_roster(roster, t("msg.roster_ready"))
            self._announce_if_copyable(match_id)
        except Exception as e:  # noqa: BLE001 - surface any failure in the UI
            traceback.print_exc()
            if self._still_current(match_id):
                self.state.update(status="error", message=t("msg.error"))
            return
        # Lanes can still be swapped right after the match starts: keep watching for a few
        # minutes and redo the lane build if the enemy duo in my lane changes.
        if not roster.lanes_locked:  # usually already locked: the relay delay outlasts the swap window
            threading.Thread(target=self._watch_lanes, args=(match_id, account, roster),
                             daemon=True, name="lane-watch").start()
        threading.Thread(target=self._watch_items, args=(match_id,),
                         daemon=True, name="items-watch").start()

    def _apply_roster(self, roster, message: str) -> None:
        cat = self.catalog
        self._roster = roster
        self.state.update(roster={
            "me": roster.me.to_dict(),
            "game_mode": roster.game_mode,
            "lanes_locked": roster.lanes_locked,
            # the lane build can still change: copying now would paste the wrong build
            # (match 136437146: copied 1 s before a lane swap). Final once lanes lock or
            # the lane watch gives up (some matches never lock every lane).
            "lanes_final": roster.lanes_locked,
            "players": [p.to_dict() | {"hero": cat.hero_name(p.hero_id)} for p in roster.players],
        }, message=message)
        self.compute(roster.me.hero_id, [p.hero_id for p in roster.enemies],
                     [p.hero_id for p in roster.lane_enemies], match_id=roster.match_id)

    def _watch_lanes(self, match_id: int, account: int, roster) -> None:
        current = {"key": _lane_key(roster)}

        def on_change(new_roster):
            key = _lane_key(new_roster)
            if not self._still_current(match_id):
                return
            if key == current["key"]:
                if new_roster.lanes_locked:
                    snap = self.state.snapshot().get("roster") or {}
                    self.state.update(roster=snap | {"lanes_locked": True, "lanes_final": True})
                    self._announce_if_copyable(match_id)
                return
            current["key"] = key
            names = ", ".join(self.catalog.hero_name(h) for h in key[1]) or t("msg.lane_unknown")
            try:
                self._apply_roster(new_roster, t("msg.lane_changed", names=names))
                if self._still_current(match_id):
                    self.state.update(message=t("msg.lane_updated", names=names))
            except Exception:  # noqa: BLE001 - keep the previous build on screen
                traceback.print_exc()

        try:
            watch_roster(self.api, match_id, account, on_change,
                         duration_s=self.lane_watch_s, min_players=len(roster.players),
                         should_continue=lambda: self._still_current(match_id))
        finally:
            if self._still_current(match_id):  # done watching: whatever we have is final
                snap = self.state.snapshot().get("roster") or {}
                self.state.update(roster=snap | {"lanes_final": True})
                self._announce_if_copyable(match_id)

    def copy_blocked(self) -> str | None:
        """Why the build can't be copied yet, or None."""
        roster = self.state.snapshot().get("roster")
        if roster and not roster.get("lanes_final", True):
            return t("msg.copy_blocked")
        return None

    # ------------------------------------------------------------ mid-match counters
    def mark_copied(self, build) -> None:
        """The player copied this build to paste it in game: it is now the plan we compare to."""
        self._copied = [i for c in build.categories if not c.optional for i in c.items]
        self.state.update(copied={"at": time.time(), "name": build.name})

    def _planned(self, rec: dict) -> list[int]:
        if self._copied:
            planned = list(self._copied)
        else:
            full = rec.get("full_build", {})
            planned = [i["id"] for i in rec.get("lane_build", []) + full.get("mid", []) + full.get("late", [])]
        # a component is a step towards a planned upgrade, never something to swap out
        comps = {c for i in planned for c in self.catalog.components(i)}
        return [i for i in planned if i not in comps]

    def update_counters(self, items_by_account: dict[int, list[int]]) -> dict | None:
        """Turn one items snapshot into swap suggestions and publish them."""
        roster, rec = self._roster, self.state.snapshot().get("recommendation")
        if not roster or not rec:
            return None
        cat = self.catalog
        all_items = {i["id"]: i for i in cat.by_class.values()}
        enemy_items = {p.hero_id: items_by_account.get(p.account_id, []) for p in roster.enemies}
        mine = items_by_account.get(roster.me.account_id, [])
        lift = {int(k): v for k, v in (rec.get("item_lift") or {}).items()}
        hero_names = {h: cat.hero_name(h) for h in enemy_items}
        swaps = counters.suggest(enemy_items, mine, self._planned(rec), all_items, lift, hero_names)

        def view(iid):
            i = all_items.get(iid)
            return i and {"id": iid, "name": i["name"], "cost": i.get("cost"), "tier": i.get("item_tier"),
                          "slot": i.get("item_slot_type"), "image": i.get("shop_image_webp") or i.get("image")}
        live = {
            "updated_at": time.time(),
            "against_copied": bool(self._copied),
            "suggestions": [s | {"buy": view(s["buy"]), "instead_of": view(s["instead_of"])} for s in swaps],
            "enemies": [{"hero": cat.hero_view(h), "items": [v for v in map(view, ids) if v]}
                        for h, ids in enemy_items.items()],
            "my_items": mine,
        }
        self.state.update(live_items=live)
        return live

    def _watch_items(self, match_id: int) -> None:
        while self._still_current(match_id):
            try:
                snap = snapshot_items(self.api, match_id)
                if snap and self._still_current(match_id):
                    self.update_counters(snap)
            except Exception:  # noqa: BLE001 - best effort; try again next round
                traceback.print_exc()
            for _ in range(self.items_every_s):
                if not self._still_current(match_id):
                    return
                time.sleep(1)

    def compute(self, hero_id: int, enemies: list[int], lane_enemies: list[int], match_id: int | None = None) -> dict:
        rec = self.recommender.recommend(hero_id, enemies, lane_enemies)
        if match_id is None or self._still_current(match_id):
            self.state.update(status="ready", recommendation=rec,
                              message=t("msg.ready", hero=rec["hero"]["name"]))
            self.state.update(community=None)
            if self.cfg.show_build_winrates:
                self._start_community(rec)
        return rec

    def _start_community(self, rec: dict) -> None:
        """Published builds of this hero and their win rates, a few seconds after the build
        itself (it is extra information: the page must not wait for it)."""
        self._community_gen += 1
        threading.Thread(target=self._community_job, args=(self._community_gen, rec),
                         daemon=True, name="community-builds").start()

    def _community_job(self, gen: int, rec: dict) -> None:
        try:
            cat = self.catalog
            builds = community.top_builds(self.api, rec["hero"]["id"], self.engine_cfg.filters, set(cat.items))
            views = {i: cat.bare_item_view(i) for b in builds for i in b["items"]}
            result = community.annotate(builds, rec, views)
        except Exception:  # noqa: BLE001 - optional card: stay quiet if the API is unhappy
            traceback.print_exc()
            return
        if gen == self._community_gen and self.cfg.show_build_winrates:
            self.state.update(community=result)

    def compute_manual(self, hero_id: int, enemies: list[int], lane_enemies: list[int]) -> dict:
        with self._job_lock:
            self._current_job = None
        self.state.update(status="loading", match_id=None, message=t("msg.manual_calc"))
        try:
            return self.compute(hero_id, enemies, lane_enemies)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self.state.update(status="error", message=t("msg.manual_error"))
            raise
