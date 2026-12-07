# Source registry

| Source | Access | Status | Coverage (of 213) | Limits |
|---|---|---|---|---|
| Company site (product, devrel quotes) | HTTP, robots-respecting | Done | extraction on all 213 | headcount often missing |
| Job boards (Greenhouse, Ashby, etc.) | Public boards | Done | see Methodology page | boards not found for many |
| Community links on site | Site parse | Done | 81 accounts have some | links only; no activity or rules read |
| Package registries (npm, PyPI) | Public stats | Done | about 129 accounts | name matching can miss |
| Common Room / Reo script detection | Page source | Done | all scanned | script is not a contract |
| Common Room public customer pages | HTTP | Done | 6 of the list | historical |
| Tracxn | User-supplied export | Done | 213 | third-party estimate |
| Hunter contacts | API (existing key) | Partial | 17 | credit-limited |
| Hacker News, Dev.to | Free public APIs (`studio/research_free.py`) | Run on Tier 1 (20) on 2026-12-07 | 51 context mentions, 0 mention Common Room | no intent signal found |
| Reddit | Blocked on every route tried: unauthenticated API returns 403; the browser pane and web search tool refuse reddit.com; the official API is gated for new developers (reported Oct 2026); Reddit Devvit builds in-Reddit apps and does not offer cross-subreddit search | Partly: Apify Reddit Scraper Lite, cookie-free, newest posts of r/devrel, r/revops, r/b2bmarketing, r/opensource (90 posts, about $0.16); search mode needs a Reddit login cookie, not provided | 6 on-topic threads, 0 mention Common Room | A person can browse and paste thread links for import; paid scrapers rejected (cost, terms) |
| Stack Overflow, GitHub Discussions | Official APIs | Not run | 0 | |
| X, Substack, Medium | API / RSS | Not run | 0 | X API is paid |
| Discord, Slack communities | Authorised bot only | Not run | 0 | access required; never scraped |
| G2, Capterra, TrustRadius | Public pages | Not run | 0 | terms and rate limits to review |
| Podcasts, conferences | Public pages | Not run | 0 | |
