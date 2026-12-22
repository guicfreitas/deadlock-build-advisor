# Contributing

Thanks for wanting to help! Bug reports, ideas, translations and code are all welcome.

## Reporting a bug or suggesting something

Use the **Send feedback** buttons inside the app (Settings area): they open a GitHub issue already
filled with your app version, language and setup status. Please add what you expected to happen and,
for a match problem, the game mode (casual, ranked or bot match) and what the page showed.

## Running it from source

Python 3.10+ on Windows. **No third-party dependencies** (standard library only: `urllib`,
`http.server`, `tkinter`). Please don't add any without asking first.

```powershell
$env:PYTHONPATH="src"; python -m deadlock_advisor     # run
python -m pytest -q -p no:anyio                        # tests (pytest is the only dev tool)
```

The code map and the findings about the game and deadlock-api are in `CLAUDE.md`.

## Ground rules

- **VAC safety is not negotiable.** Never inject into the game, read its memory or modify game files.
  The only inputs are `game/citadel/console.log` and https://api.deadlock-api.com.
- **All player-facing text is translated.** Add the key to all five files in
  `src/deadlock_advisor/locales/` (English is the source; `tests/test_i18n.py` checks keys and
  `{placeholders}`). Don't hard-code text in Python or the page, and keep developer words
  (file names, field names, raw errors) out of texts. Code, comments and logs are in English.
- **Tell players what changed.** For something a player will notice, add an entry at the top of
  `ENTRIES` in `src/deadlock_advisor/changelog.py` (and its `cl.*` texts): it appears as a
  "What's new" card after the update.
- **Tests.** Add or update a test next to the code you change; the suite must pass.
- **Releases are automatic.** Every push to `main` is tested, built and published by CI. Don't tag
  or upload releases by hand.

## Sending a change

1. Fork the repo and create a branch (`fix-lane-swap`, `add-spike-indicator`...).
2. Keep the change focused: one fix or feature per pull request.
3. Run the tests, then open a pull request and fill in the template.

Small first steps: a translation fix, a clearer text, a test for an edge case, or an issue
labelled `good first issue`.
