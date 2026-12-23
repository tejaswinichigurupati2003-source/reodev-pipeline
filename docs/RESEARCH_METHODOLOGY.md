# Research methodology

Pipeline: discover, fetch, parse, clean, extract, validate, store, score, recommend. Stages 1 to 6 already ran in the existing project (polite scrape honouring robots.txt; LLM extraction with each quote checked against the page; job-board, community, package and script scans). Studio adds stages 7 to 9 in `build.py`.

- **Evidence kinds:** fact (a source states it), hypothesis (our inference, labelled), unknown (shown as missing).
- **Common Room status:** `script_detected`, `public_customer_page` (historical), `supplied_only` (no evidence). None is shown as a verified current contract. Reo-reported claims are labelled as Reo's.
- **Untrusted content:** scraped text is only quoted or parsed; it never drives tools.
- **Never done:** bypassing logins, CAPTCHAs or paywalls; scraping private communities; inventing communities, contacts or relationships.
- **Staleness:** signal scan dated 2026-11-28 (job boards, packages) and Tracxn data of late Nov; recompute with `build.py` after any refresh.
- **Next sources (not run):** Reddit/HN/X/Substack search APIs, G2/TrustRadius reviews, Discord via authorised bot, conference speaker lists. Each needs an access decision and, for paid APIs, spend approval.
