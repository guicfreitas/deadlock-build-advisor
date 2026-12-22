# Deadlock Build Advisor — notes for Claude

- Python 3.10+, **stdlib only** (urllib, http.server, tkinter). Don't add dependencies without asking.
- Run: `$env:PYTHONPATH="src"; python -m deadlock_advisor` · Tests: `python -m pytest -q -p no:anyio`.
- Package: `packaging\build.ps1` (PyInstaller in `.venv-build` + Inno Setup 6; both build-only, approved
  by the user). The windowed .exe has `sys.stdout is None`: `__main__` redirects it to
  `%LOCALAPPDATA%\deadlock-advisor\advisor.log`. Settings live in `%APPDATA%\deadlock-advisor`.
- The web server binds with SO_EXCLUSIVEADDRUSE: http.server's SO_REUSEADDR lets two copies share
  the port on Windows. A second launch opens the page of the running one and exits.
- UI text is localized (en, pt-BR, es, ru, zh-CN): every player-facing string lives in
  `locales/<lang>.json` (English is the source and fallback) and is used by Python (`i18n.t`) and by
  the page (`data-i18n*` attributes / `T()` in app.js, fed by `/api/i18n`). Never hard-code UI text;
  add the key to all five files (`tests/test_i18n.py` checks keys and `{placeholders}`). No developer
  words in texts (git, config.json, field names, raw exceptions). Hero/item names come from
  deadlock-api in the app language (`language` param). The language setting needs a restart.
  Code, comments, logs and CLI help are English. README.md is English, README.pt-BR.md Portuguese.
- Build quality (from r/DeadlockTheGame feedback, 2026-11-13): stats default to Archon+ matches
  (`engine.DEFAULT_FILTERS`; badge 0 = all ranks), popularity bias is small (`pop_weight` 0.02),
  `lane_rules.py` forces hand-written lane counters (Suppressor / Rusted Barrel vs gun heroes; sources
  in the file; hero detection by data failed, so it is a curated class_name list), and lane items
  players drop after the lane (`lane_sell`) free their slot in `pick_full`. Items carry a `why` line.
  "Green Spike" (asked on Reddit) is still unidentified: not an item name in the catalog.
- `about.py` holds the feedback/support links (`CONTACT_EMAIL`, `CONTACT_DISCORD`, `SUPPORT_LINKS`);
  an empty value hides its button. Support is a quiet card, never a paywall or ads.
- **Never** inject into the game process, read its memory, or modify game files: VAC risk. Only read
  `game/citadel/console.log` (needs `-condebug`) and call https://api.deadlock-api.com.
- Game install: `D:\SteamLibrary\steamapps\common\Deadlock` (game data in `game\citadel`).

## deadlock-api gotchas (verified)
- OpenAPI: https://api.deadlock-api.com/openapi.json; analytics share a 200 req/min IP limit.
- Live roster: `GET /v1/matches/demo/live/query?match_id=..&query=SQL` (SSE). DataFusion SQL:
  the table name goes **unquoted** (`CCitadelPlayerController`) and the columns go **double-quoted**
  (`"m_PlayerDataGlobal__m_nHeroID"`). Teams come back as 2/3 (we map them to 0/1). Lanes are 1/4/6.
  Spectating is limited to ~6/h without an API key; a match spectated within the last hour is cached.
- `k_eNotInGame` means the match has not started or is already over: retry with backoff.
- Heavy analytics queries over the default 30-day window can return HTTP 504, and Cloudflare then
  serves that cached 504 for the same URL. `api.analytics` retries with `min_unix_timestamp` = 14
  days ago, rounded to the day so the URL stays cacheable. The ability-order tree always uses 14 days.
- Ability order: `/v1/analytics/ability-order-tree` nodes are prefixes, one entry per upgrade
  (unlocks included). Deeper prefixes win more (survivorship: winners level faster), so
  `abilities.pick_order` only compares siblings. Don't show the full path's win rate in the UI.
- Street Brawl (4v4, `game_mode` 4, every lane reported as 0) is **out of scope**: items are drafted,
  not bought. Only the standard map is supported (casual/unranked and competitive/ranked).

## Self-update (`updater.py`)
- Follows `https://api.github.com/repos/<update_repo>/releases/latest`. The asset must be named
  `DeadlockBuildAdvisor-Setup-<ver>.exe` and have a SHA-256 (GitHub's asset `digest` or the
  `.sha256` file from `build.ps1`); without one it refuses to install.
- Runs the installer with `/SILENT ... /CURRENTUSER|/ALLUSERS` (keeps the original install scope)
  and quits; the `skipifnotsilent` [Run] entry in installer.iss reopens the app. Never installs
  while `Advisor.in_match`. From source it only notifies.
- The repo is public (2026-11-12); releases must be public for the updater to see them.
- Releases are made by CI: `.github/workflows/release.yml` runs on every push to main (tests →
  `packaging/next_version.py` → `build.ps1` → `gh release create`). Don't tag or upload by hand.
  The version is `__version__` if it is ahead of every `v*` tag (bump it by hand for a minor/major),
  otherwise the latest tag's patch + 1. CI doesn't commit the bump back, so `__version__` in the
  repo can lag behind the latest release.

## What the game itself exposes (tested in a live match, 2026-11-12)
- No Game State Integration: no GSI code in any client or engine DLL.
- The combat log (`citadel_combat_log_*`) is off in matchmaking: `citadel_combat_log_enabled_in_lobbies`
  is a dev-only cvar.
- The `status` console command lists player **names**, the map and the game state, but not heroes or SteamIDs.
- Hero resource paths in console.log are noise: the UI and skins load heroes that are not in the match.
- Your own hero is not known before the match either: you queue with a priority **list**
  (`citadel_hero_roster_high_priority` in `user_convars`) and matchmaking picks one from it.
- So the live broadcast through deadlock-api is the only VAC-safe source for the heroes.
- Measured delay in a real casual match: about 85 s from "match found" to build ready, which
  landed about 2 s after the game clock started at 0:00. The wait is the Valve broadcast relay.
- Lanes can be swapped in the ~30 s prep window. `m_bLaneSwapLocked` says when that is over; on a
  real match (2026-11-12) the relay was ready 58 s after spectating with all 12 already locked,
  so `_watch_lanes` only runs while some lane is unlocked (max 5 min).
- A few minutes in, `m_nAssignedLane` drops back to 0 for everyone (lane phase over?). It is not
  a swap: `live._merge` keeps the last real lane, otherwise the lane build would be wiped.
- Item stats are confounded by the matchup itself. `engine.score_items` subtracts the context offset;
  keep that when changing the scoring.

## Sound and respawn timers (2026-11-16)
- `sound.py` (winsound, Windows only, never raises) plays `sounds/notify.wav` (Kenney Interface Sounds
  confirmation_001, CC0; keep `LICENSE-kenney.txt`; packaged by build.ps1 and pyproject), synthesized chime as fallback. "Build ready" beeps once per match, only when the
  build can be copied (`lanes_final`): `Advisor._announce_if_copyable`. Settings `sound` and
  `respawn_alerts` (live, no restart).
- The match clock starts at the console.log line `OnGameStateChanged: GameInProgress (7)` (verified
  2026-11-16: 16:40:09, build ready 9 s later). The hideout logs the same line, so it only counts after
  "match found" (`logwatch.replay`). The line's own timestamp is used, so opening the app mid-match works.
- `timers.py` holds the table (small camps 2:00 once; crates 3:00 every 3:00; medium 5:00 / 4:50; large
  8:00 / 5:35; vault 8:00 / 5:00; source https://deadlock.wiki/Timers, which says it may be outdated).
  Only the first spawn is exact: a respawn counts from the clear, which we can't see, so repeats assume
  "cleared at spawn". The server beeps 15 s before; the page counts down from `state.timers` (epoch).

## In-game build share codes (verified in game, 2026-11-12)
- Hero Builds editor has "Copiar para a área de transferência" / "Colar guia": the text is
  base64(zstd(protobuf CMsgHeroBuild)). `gamebuild.py` writes it with uncompressed zstd blocks
  (no zstd in the 3.12 stdlib) and the game accepts that. Field map is in its docstring.
- "Colar guia" silently drops a build without header fields 1, 3, 4, 9 and 13 (it pastes an
  empty category). Categories need width/height or the box hides the items. There is no box
  position: boxes flow left to right, so full-row width (900) stacks them vertically.
- Names like `#Citadel_HeroBuilds_MidGame` are localized by the game. Ability order is a list of
  currency changes: type 2 unlocks an ability, type 1 buys an upgrade at 1/2/5 points.
- To decode a code the game copied, Node 22+ has `zlib.zstdDecompressSync`.
- Never hand-retype a share code in chat: one typo makes the game reject it. Put it on the
  clipboard from the program (`clipboard.set_text`).

## Enemy items mid-match (verified on a live match, 2026-11-12)
- `CCitadelPlayerController."m_PlayerDataGlobal__m_vecUpgrades"` is List(Binary): 8-byte hex
  blobs, item id = little-endian uint32 of the first 4 bytes (`live.decode_upgrades`).
- The live query streams every row of every tick (~13 MB/min with that column) and ignores
  filters on `tick` (`tick % 320 = 0` returns nothing). So `live.snapshot_items` reads one set
  of 12 players and disconnects; with the match already spectated it takes 2-5 s.
- Python's default urllib User-Agent gets HTTP 403: always go through `DeadlockApi`.
- `counters.py` maps enemy items (by class_name) to threats and answers; the stats API can't
  condition on enemy items, only heroes. The answer is picked by `rec["item_lift"]`.

## Added 2026-12-21/22
- Bots (bot matches) have `m_steamID` 0: `live._account_of` gives them a negative id from team+hero.
  Before that they were dropped and a few humans looked like a 4v4 Street Brawl (issue #1). Not yet
  verified in a real bot match.
- `watch_roster` reconnects when the stream drops (keeps the players seen) and `app._lane_key` includes
  the whole enemy team, so a hero change outside my lane also redoes the build.
- `spikes.py`: investment bonuses per item type (weapon / spirit / vitality) from the wiki table
  (deadlock.wiki/Deadlock_items); not in any API. Shown under the full build (`rec["spikes"]`).
- `community.py`: top published builds by shrunk win rate (`/v1/analytics/hero-build-stats` + `/v1/builds`).
  The API cannot filter a build's win rate by enemy heroes, so the per-lobby number is each item's
  `item_wr`/`item_lift` from our own scoring. Setting `show_build_winrates` (live) turns the card off.
- `changelog.py`: "What's new" card; add an entry at the top of `ENTRIES` (+ `cl.*` texts) for anything
  a player will notice. `CONTRIBUTING.md` and the PR template are in the repo.

