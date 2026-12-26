# cron Worker

Calls the API's protected job endpoints. Not deployed yet; deploying needs the owner's Cloudflare account.

```bash
cd apps/cron
npx wrangler login                      # once, opens a browser
# edit API_URL in wrangler.jsonc to the Render URL
npx wrangler secret put CRON_SECRET     # paste the same value as CRON_SECRET on Render (first deploy creates the Worker)
npx wrangler deploy
npx wrangler tail                       # watch a trigger fire
```

Local test: `npx wrangler dev --test-scheduled`, then `curl "http://localhost:8787/__scheduled?cron=*/5+*+*+*+*"`.
