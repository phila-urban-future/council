# Scheduler

GitHub's built-in `schedule:` trigger started this repo's runs late, sometimes by many hours, and some never started at all. So the workflows have no `schedule:` of their own. This Cloudflare Worker starts them on time instead.

- It wakes every 15 minutes (`crons` in `wrangler.toml`), checks `SCHEDULE` in `src/index.js`, and dispatches whichever workflows are due with `dry_run=false`, so each one behaves exactly like a scheduled run.
- The `GITHUB_DISPATCH_TOKEN` secret is a fine-grained token with Actions read and write on this repo only.

To change the timetable, edit `SCHEDULE`, run `node test.mjs`, then `npx wrangler deploy` from this folder. Rotate the token with `npx wrangler secret put GITHUB_DISPATCH_TOKEN`.

Every day is in UTC, like GitHub's cron, so local times shift an hour with daylight saving time.
