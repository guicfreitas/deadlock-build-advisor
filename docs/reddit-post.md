Hey everyone! I've been working on a small Windows tool called **Deadlock Build Advisor**, and I think it can be genuinely useful while you play, so I'm sharing it early.

**What it does**

When your match starts, it finds out who you're up against and gives you:

- 🛡️ a **lane build** for the first ~10 minutes, tuned against the duo in *your* lane
- ⚔️ a **mid/late game build** against the whole enemy team
- 🎯 the best **counter items per opponent**, with your win rate in that matchup
- 📋 **one-click copy into the game**: it uses the in-game build share format, so you just go to *Browse builds → Create build → Paste build* and everything (items, categories, ability order) comes in ready
- 🔄 during the match it reads what the enemies bought and suggests swaps ("buy X instead of Y, because Haze bought lifesteal items")

The numbers come from recent matches on [deadlock-api.com](https://deadlock-api.com) (huge thanks to that community project), smoothed so low-sample items don't dominate, and adjusted for the matchup itself.

**Is it VAC-safe?** It never touches the game: no injection, no memory reading, no game file changes. It only reads the game's own `console.log` (you add the `-condebug` launch option; the app walks you through it) and calls the public API. Works in casual and ranked on the standard map.

**Install:** Windows installer, no admin needed, free, no ads, nothing locked. The app is available in English, Português, Español, Русский and 简体中文.

📥 Download: https://github.com/guicfreitas/deadlock-build-advisor/releases/latest

**Heads up: this is in active development.** Expect rough edges. Some builds may not be perfect yet, things can break after game patches, and I'm changing and improving it constantly. That's exactly why I'd love your feedback:

- Found a bug or something looks wrong? Open an issue on GitHub (there's a "Report a problem" button in the app that pre-fills the version info, no personal data): https://github.com/guicfreitas/deadlock-build-advisor/issues
- Prefer to chat? Discord: `_guicf`
- Ideas for what to add or improve are very welcome.

If it helps you win and you feel like it, you can [buy me a coffee](https://buymeacoffee.com/guicfreitas), but that's totally optional.

*Fan-made, not affiliated with Valve.*
