# joe-intel

Signal intelligence agent for [@investwithjoe](https://www.instagram.com/investwithjoe).

Scans macro and consumer finance news, filters for events that materially affect
a normal person's paycheck, savings, mortgage, or retirement account, and
generates short-form content in the Event → Mechanism → Action format.

## Setup

```bash
cp .env.example .env
# Fill in SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, ANTHROPIC_API_KEY

pip install -r requirements.txt

# Smoke test feeds
python signals/test_fetch.py

# Single scan (dry run)
python main.py --once
```

## Hard rules

- No Kalshi markets (that's Kal's domain)
- No Reddit sources
- No trader-only signals (options flow, technical setups, implied volatility)
- Every job must link to an evergreen pillar video, or it is flagged content_gap=true
- YouTube synthetic media disclosure is required on every upload

## Pillar registry

Edit `config/brand_config.json` → `pillar_registry` as evergreen videos are published.
Until the registry has entries, all content_jobs will have `content_gap=true` and
`status=queued`. Promote to `pending` in HQ Dashboard after creating the evergreen.

## Deployment

Railway service: `joe-intel` in the `courteous-gentleness` project.
Env vars: see `.env.example` — set via `railway variables set` or Railway UI.
Auto-deploys on push to `main`.
