# Optional ScholarSync local demo

This optional implementation is separate from the existing React/FastAPI/Firebase application. It adds a standard-library Python server and HTML/JS interface for reviewing conversational profiles, web scholarship discovery, Supabase accounts and Telegram reminders. Original author credits and MIT license apply. Developed with AI assistance; review and testing remain the contributor’s responsibility.

## Start

Requires Python 3.10+ and a browser with internet access. No pip packages are needed for the demo server. The browser loads the official Supabase JavaScript v2 client from jsDelivr.

1. Create your own Supabase project. Run `database/supabase-demo.sql` once in its SQL Editor. This creates two tables and owner-only RLS policies; it does not alter an existing application database.
2. Enable email/password authentication. Set Site URL and allowed Redirect URL to `http://127.0.0.1:8025/`. Keep email confirmation enabled. Email rate limits/delivery depend on your Supabase setup.
3. Run `SETUP-SUPABASE.bat`, `SETUP-AI.bat` and `SETUP-SEARCH.bat` on Windows. On other systems run `python3 quick-demo/setup_supabase.py`, `python3 quick-demo/setup_ai.py` and `python3 quick-demo/setup_search.py`. You need your own Supabase publishable key, Gemini key/model access and Tavily key. Configuration is saved locally in ignored files.
4. Run `START-FREE-SEARCH.bat`, or `python3 quick-demo/server.py`. Close an older instance first: the demo binds only to `127.0.0.1:8025` for stable authentication redirects.
5. Sign up, confirm email and sign in. Build a profile, search, and save scholarships. Only your user’s profile/shortlist is exposed through its RLS policies. Never submit government identifiers or bank details.

Environment variables `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `TAVILY_API_KEY` can replace local config. They must be set in the process environment; the demo does not load .env files automatically.

## Discovery and interface

- English, Kannada and Hindi selection controls new AI replies; most static UI labels remain English.
- Search runs 12 basic Tavily queries across government, state, foundation, CSR, college and scholarship portals. Queries omit income, marks, category, religion and gender. Source excerpts are formatted in smaller AI batches. API credits/quotas apply. Results are not exhaustive or guaranteed eligible.
- Open Now, Upcoming and Closed use dated source evidence. A separate Dates need checking section retains uncertain dates. Dates follow India time. Unknown dates are never asserted open.
- The navy/lavender UI includes a profile progress indicator, source links, filtering, comparison, export and a light/dark preference. There is no generated scholarship artwork in this contribution.
- Sessions and account data are handled by Supabase. The Python server verifies the user access token before AI/search/link/sync requests. Do not configure a Supabase service-role key in this app.

## Optional Telegram pilot

1. Create a bot with the official @BotFather. Keep its token private.
2. Run `SETUP-TELEGRAM.bat` or `python3 quick-demo/setup_telegram.py` and restart the server.
3. Sign in on the website, click Connect Telegram and open the one-time link. Link codes expire after ten minutes. Only private Telegram chats are handled.
4. `/search` uses your synced website profile. `/saved` shows the synced website shortlist. Save scholarships in the website and use Sync Telegram after changes. `/results` repeats up to nine latest results.
5. `/reminders_on` explicitly opts in to deadline messages 3 days before, 1 day before and on a confirmed saved closing date after 9 AM India time. `/stop` opts out. `/unlink` disconnects the account and deletes its local account snapshot.
6. `/test_reminder` queues a clearly labelled demo message for about a minute later without changing real deadlines. `/stop` cancels the queued test.

The bot uses long polling, so it needs no public webhook for local testing. Keep one instance, your laptop and internet running. Telegram links, profile/shortlist snapshots, update offsets and reminder records live in ignored `quick-demo/telegram-state.sqlite3`. They are not a live Supabase subscription or multi-device bot-state store. Sync after shortlist changes. Missed reminder days are not replayed; source extensions are not independently checked. Bot command/help/reminder text is English. WhatsApp and phone calls are not part of this contribution.

## Offline validation

```sh
python3 quick-demo/check_demo.py
python3 quick-demo/check_telegram.py
node quick-demo/check_auth.js
node --check quick-demo/auth.js
```

Tests simulate external responses. They cover profile extraction fallbacks, source validation, date grouping, API errors/cache, authentication rejection, account data operations, one-time account linking and reminder scheduling. No real users, emails, Telegram messages or calls are created by these tests. Supabase RLS SQL still needs two-account isolation testing in your own project.

The original local pilot was manually exercised for email confirmation/login, profile reload, saved-list reload, Telegram linking/search/sync and test-reminder delivery. After removing contributor-specific configuration, live provider calls were not repeated. The original React/FastAPI app has not been changed or retested by this addition.

## Scope and remaining work

This is a local review/demo, not a public production deployment. Public rollout still needs a production server, durable/multi-instance bot state, rate limits, budgets, account/data deletion controls, privacy review, reliable email delivery, and live isolation/load tests. Never commit config files, .env secrets, SQLite snapshots, account links or tokens. The .gitignore additions protect these local files; an explicit file allowlist is used for the contribution.
