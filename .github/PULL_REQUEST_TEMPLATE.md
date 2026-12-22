## What and why

<!-- What does this change, and what problem does it solve? Link the issue if there is one: "Fixes #123". -->

## How I checked it

<!-- Tests added, and anything you tried in a real match. -->

## Checklist

- [ ] `python -m pytest -q -p no:anyio` passes
- [ ] No new dependencies (standard library only)
- [ ] New or changed texts exist in all five `locales/*.json` files
- [ ] Player-visible change: added an entry in `changelog.py`
- [ ] Nothing touches the game process, its memory or its files (VAC)
