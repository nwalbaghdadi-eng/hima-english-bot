# Hima English practice bot

Telegram bot that runs the English track of Hima's development plan: eight CEFR
sub-levels (A1.1 to B1.2), three problems a day, a task every three days, a monthly
task, with points and streaks.

- `app.py` — Flask webhook front (`POST /tg/<WEBHOOK_SECRET>`), plus `/tg/<secret>/tick`
  which sends the day's problems once a day when pinged.
- `bot.py` — the handlers, the problem bank picker and the CLI (`poll`, `correct`,
  `daily`, `level`, `state`, `say`) used by the agent for corrections.
- `store.py` — state in Upstash Redis (env: `UPSTASH_REDIS_REST_URL`,
  `UPSTASH_REDIS_REST_TOKEN`, key `english-bot:state`); falls back to a local
  `state.json` when they are absent.
- `content.json` — the eight levels: goals, field vocabulary, listening/reading,
  writing and speaking problems, the three-day tasks and the monthly task.

Env vars: `BOT_TOKEN`, `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`,
`WEBHOOK_SECRET`, `OWNER_CHAT_ID`, `STATE_KEY`.

Secrets live only in Render's environment. Nothing is committed here.
