# Reo.Dev GTM prospect research: proof of work (2026-11-21)

What this contains, how it was built and what it cannot yet show. Every figure comes from the research database; nothing is invented. Companion files: the Excel workbook (dashboard: GTM tiers & overlap, 'Download Excel'), `files/toolkits/` (one internal brief, one external toolkit PDF and its covering email), `files/common-room-customer-research-notes.md`.

## 1. Headline

- **35 confirmed Common Room customers** researched and ranked (33 in the tiers, 2 in manual overlap review, 0 excluded as existing Reo.Dev customers).
- **Overlap verification is incomplete.** Reo.Dev's customer list has not been shared: 33 ranked accounts have *unknown* status and 0 are verified eligible. Two accounts (Temporal, ClickHouse) appear on Reo.Dev's own public pages and are held for review: a logo is not proof.
- **Verified negative signals about Common Room itself: 0.** The 17 negative-looking signals on file are about the customers' own layoffs, mergers and restructuring: not evidence of dissatisfaction, so not counted.
- Tiers: Tier 1 has 20 accounts, Tier 2 has 13, the long tail has 0. Tiers are not padded.

## 2. Top five accounts with the strongest verified negative Common Room signals

**None. Zero accounts have a verified negative signal about Common Room.** Anything shown as a reason to approach below is a hypothesis. What exists instead:

- Reo.Dev's own team reports about 7 of roughly 27 engaged Common Room accounts were unhappy (poor adoption, weak GitHub enrichment, slow support) and one closed-won deal. These accounts are not named and the claims are unverified.
- Our independent reviews and forum sources show generic themes (a learning curve, CRM integration, reports needing help) at low confidence, not tied to a named customer.
- One documented return to Common Room: Northflank tried an unnamed competitor tool and went back (vendor case study, self-reported). That is a positive signal for Common Room.

## 3. Top five by propensity (hypothesis model; not negative-signal based)

### 1. Supabase: propensity 74, data confidence 55%, customer status: Unknown (customer status not verified)
- Reo.Dev opportunity (hypothesis): Profile mentions: developers, devtools, open source, infrastructure; 1 documented use case(s), developer ecosystem on record. Persona to reach: DevRel.
- Missing evidence: Verified negative Common Room signals, Adoption / buying-intent signals. Next step: Verify customer status (needs the Reo.Dev list), then warm introduction.

### 2. Weaviate: propensity 74, data confidence 55%, customer status: Unknown (customer status not verified)
- Reo.Dev opportunity (hypothesis): Profile mentions: developers, open source, infrastructure, security or data/AI; 1 documented use case(s), developer ecosystem on record. Persona to reach: RevOps (owner) with BDRs and AEs (users).
- Missing evidence: Verified negative Common Room signals, Adoption / buying-intent signals. Next step: Verify customer status (needs the Reo.Dev list), then warm introduction.

### 3. CelerData: propensity 72, data confidence 45%, customer status: Unknown (customer status not verified)
- Reo.Dev opportunity (hypothesis): Profile mentions: open source, infrastructure, security or data/AI; 2 documented use case(s), developer ecosystem on record. Persona to reach: Community + Marketing + SDR.
- Missing evidence: Verified negative Common Room signals, Adoption / buying-intent signals, Company-size fit (mid-market preferred). Next step: Verify customer status (needs the Reo.Dev list), then warm introduction.

### 4. GitLab: propensity 72, data confidence 45%, customer status: Unknown (customer status not verified)
- Reo.Dev opportunity (hypothesis): Profile mentions: developers, devtools, open source, infrastructure, security or data/AI; 1 documented use case(s), developer ecosystem on record. Persona to reach: Developer Relations (Co-create and community engineering).
- Missing evidence: Verified negative Common Room signals, Adoption / buying-intent signals, Company-size fit (mid-market preferred). Next step: Verify customer status (needs the Reo.Dev list), then warm introduction.

### 5. Replit: propensity 72, data confidence 45%, customer status: Unknown (customer status not verified)
- Reo.Dev opportunity (hypothesis): Profile mentions: developers, open source, infrastructure, security or data/AI; 2 documented use case(s), developer ecosystem on record. Persona to reach: Community / DevRel (case study lists DevRel, CSM, Marketing).
- Missing evidence: Verified negative Common Room signals, Adoption / buying-intent signals, Company-size fit (mid-market preferred). Next step: Verify customer status (needs the Reo.Dev list), then warm introduction.

## 4. Outreach templates (drafts, never sent automatically)

**Persona email (Tier 2):** Hi {first_name}, I noticed {company} {specific public fact}. Reo.Dev turns developer activity (GitHub, package installs, docs, communities) into account and contact signals. Would it be useful if I pulled a small sample for a few of your target accounts so we can look at real data? [sender]

**LinkedIn note (200 characters):** Hi {first_name}, I work on Reo.Dev. I'd like to share a short note on how teams like {company}'s see technical buyers. Open to a quick chat? [sender]

Rules: no performance numbers, no claim about any competitor, nothing about an acquisition, and only a sourced public fact as the opener.

## 5. Tier-based GTM strategy

- **Tier 1 (top 20):** leadership-led warm introductions first (paths are Unknown until researched; none are assumed), deep account research, one personalised toolkit each, identify economic buyer, champion and user.
- **Tier 2 (next 30 to 50):** persona-specific LinkedIn and email, use-case templates, moderately personalised toolkits.
- **Tier 3:** scalable messaging, monitor for stronger signals.
- **Before any send:** the account's customer status must be verified against Reo.Dev's list; a person approves the toolkit; recipient and duplicate-send checks pass.

## 6. Sample personalised toolkit

`files/toolkits/incident-io-internal-brief.md` (internal), `files/toolkits/incident-io-external-toolkit.pdf` (prospect-facing) and `files/toolkits/incident-io-covering-email.md`. Incident.io was chosen because it has the best-evidenced use cases. Its fit caveat is stated in the internal brief: it is not open source, so open-source signals matter less. The external document carries only public facts and labelled hypotheses.

## 7. Method, confidence and limits

- Sources are public pages read in each session; Common Room's own pages are labelled self-reported. G2, Capterra, TrustRadius and LinkedIn block automated readers and are not used.
- Scores use hypothesis weights (fit 30, negative Common Room signals 25, buying intent 20, ecosystem and use cases 15, size 10). Unknown evidence is a neutral 50%, labelled; confidence is the share of weight on evidence.
- Headcount and several profile fields are missing for many accounts; the size score is unknown for them.
- Current employment of most contacts is unverified; no warm-introduction paths have been researched yet.
- Reo.Dev's own claims (customer outcomes, enrichment comparison) are recorded as reported, not verified.

## 8. Scraper efficiency

Same 15 pages, three ways (2026-11-21). **Own scraper (requests + BeautifulSoup, robots.txt respected):** 14 fetched, 11 with at least 1,000 characters of text, mean 6356 characters, mean 1.55s, 0 credits. **Firecrawl:** 15 fetched, mean 18248 characters on the pages it returned, 0 failed (the last five hit its rate limit, 429; a retry with backoff has since been added), 15 calls. **Combined rule (own first, Firecrawl for JavaScript or thin pages, the better result wins):** 14 pages with useful text, mean 8858 characters, 4 Firecrawl credits. Where Firecrawl returned content it gave roughly 2 to 40 times more text on JavaScript-heavy pages (Weaviate 470 to 21,843 characters; Vercel 932 to 3,841). The own scraper stays the default because it is free and polite. The benchmark should be re-run now that retries exist: the JavaScript job-board pages (Ashby, Greenhouse) were among those that hit the rate limit this time.
