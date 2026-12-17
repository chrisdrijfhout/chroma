# Chroma app (runs inside Claude)

`index.html` is the Chroma command center: Today (hits of today), Leads (A&R for Tribal + promo creators), Releases & admin, Deals, What's live, and an Ask Claude panel.

It runs as a Claude artifact, not on Vercel: it uses Claude's built-in storage (leads, releases, deals, hits), Claude for drafting, and the Gmail connector for drafts. Opened outside Claude it loads without data.

Live app: https://claude.ai/artifact/GoyxjVQwEXaq52qHfm7Bkz

The Vercel dashboard (`dashboard/`, with its access-code login) is unchanged.
