# Chroma

Trend-intelligence platform tracking fresh TikTok videos, creators and sounds per genre (phonk, hardtekk, electronic). Every morning it publishes a "hits of today" report (reports branch, Actions run summary).

**Data source:** TikWM (`pipelines/tikwm.py`). Free tier by default; add a `RAPIDAPI_KEY` secret for the paid, faster tier.

**What gets scraped:** edit `config/search.json` — genres, search terms, max video age (default 3 days), videos per term, region.

## Setup
1. Create a Supabase project, run `schema.sql` in the SQL editor.
2. Add repo secrets: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `ANTHROPIC_API_KEY`, optional `RAPIDAPI_KEY`.
3. Push to GitHub — the daily and weekly workflows run automatically.
4. `cd dashboard && npm install && npm run dev` for local dashboard dev (needs `NEXT_PUBLIC_SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_ANON_KEY` in `.env.local`).

See ARCHITECTURE.md for full design rationale, scoring formulas, and roadmap.
