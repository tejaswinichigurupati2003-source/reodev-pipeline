# Reo.Dev switch-campaign lead pipeline

**find accounts -> scrape -> extract facts -> score -> find contacts -> export**.
It prepares leads only. It never sends anything.

```
discover.py        0. Common Room customer list -> data/accounts.csv   (+ your own seeds)
steps/s1_scrape    1. polite scrape of the company's own pages (robots.txt respected)
steps/s2_extract   2. LLM extracts facts; every quote is checked against the page, fake quotes are dropped
steps/s3_score     3. code-only score: fit 40 + value 20 + switching proxy 25 + ease 15 -> tier A/B/C/SKIP
steps/s4_contacts  4. Hunter.io people -> up to 3 per account by persona (DevRel > Growth/Marketing > RevOps/Sales > Founder if <25 staff)
steps/s5_draft     5. one email DRAFT per contact (LLM writes, code checks tone/length/banned claims, hook quote verified). Never sent.
export.py          6. data/leads.csv: ranked tracker, empty columns for outreach and interview status
```

## Setup
```bash
cp .env.example .env     # then fill in the keys
uv run --python 3.12 --with-requirements requirements.txt pytest      # offline tests, no keys needed
```
Keys: `OPENROUTER_API_KEY` + `OPENROUTER_MODEL` (step 2), `APOLLO_API_KEY` and/or `HUNTER_API_KEY` (step 4), `DATABASE_URL` (Neon). Scraping needs none.
Tests need pytest too: add `--with pytest` to the test command.

## Run
```bash
uv run --python 3.12 --with-requirements requirements.txt python discover.py
uv run --python 3.12 --with-requirements requirements.txt python discover.py --seed my_list.csv --no-scrape
uv run --python 3.12 --with-requirements requirements.txt python pipeline.py --no-contacts   # free: scrape + score all
uv run --python 3.12 --with-requirements requirements.txt python pipeline.py --max-hunter 40 # then spend Hunter credits on the top-ranked
```
Seed CSV columns: `name,domain,source_url,how_identified` (anything you found by hand: G2, LinkedIn posts, interviews).

## Finding websites for customers with no domain
`python discover.py --no-scrape --resolve` tries `name.com/.io/.ai/.dev/.co/.so/.app`, keeps a site only if its page mentions the
company name, and marks it `domain_unconfirmed`. It is a checked guess (for example `circle.com` is a different "Circle"), so
review those rows before trusting them.

## Email drafts
Drafts use only facts about Reo.Dev from the problem statement and facts from the target's own pages. They never mention Zoom,
an acquisition or Common Room, and make no discount or numeric claims. Rows the checks flag show `needs review`.
Nothing in this project can send email: send manually or from your own tool after you review.

## Contact providers (Apollo and/or Hunter)
`CONTACT_PROVIDER=auto` (default) tries **Apollo first, Hunter as the fallback**; `apollo` or `hunter` forces one. Set at least one key.
* Apollo's people search is free but returns **no emails**; emails come from a second enrichment call that costs credits
  (docs: 1 credit per person with an email). So we search, pick the best 3 by title in code, and enrich only those.
* A free Apollo account may be refused API access (403): the pipeline then falls back to Hunter by itself.
* Each provider's answer is cached forever per domain (`data/<domain>/apollo_raw.json`, `hunter_raw.json`).
* Check Apollo's current free credit allowance in your account; I could not confirm it from the docs.

## Hosting: Neon + Vercel dashboard
1. Create a Neon project, copy the **pooled** connection string into `DATABASE_URL` in `.env`.
2. Set `DASHBOARD_PASSWORD` and a long random `SECRET_KEY` in `.env`.
3. Run the pipeline as usual; with `DATABASE_URL` set it syncs to Neon at the end (or run `python sync_db.py` any time).
4. Local preview: `python app.py` then open http://127.0.0.1:5000 (without `DATABASE_URL` it uses a local SQLite file).
5. Vercel: import the GitHub repo, add `DATABASE_URL`, `DASHBOARD_PASSWORD`, `SECRET_KEY` as environment variables, deploy.
   Vercel only serves the dashboard. **The pipeline itself runs on your computer** (scraping is too slow for serverless).

The dashboard shows ranked accounts and contacts and lets you edit the outreach tracker (status, channel, notes).
It is password protected, refuses to start without a password, uses CSRF tokens, escapes all text, and cannot send email.
A re-sync replaces the `leads` table but never touches your tracker notes.

## Honest limits (say these out loud in the deck)
* **Who is a Common Room customer is not public in full.** `verified_public` = Common Room's own site names them. Everything else is `unverified`, and rows with no resolvable website are `needs_domain`. Nothing is guessed.
* **The switching score is an assumption.** No public data says who is unhappy. It is a proxy (live developer-growth motion); validate it in interviews. Weights live in `steps/s3_score.py` (`SCORING`).
* **Hunter free plan is ~50 searches/month, 10 people per domain.** `--max-hunter` caps spend, accounts are searched best-score-first, and a domain is never searched twice (cached in `data/<domain>/hunter_raw.json`). For 200 accounts, expect to fill the rest with the LinkedIn search link in `leads.csv` and manual finds. Hunter's own confidence is shown; treat emails as unverified until a send bounces or passes a verifier.
* LinkedIn is never scraped (link only). Check outreach against GDPR/CAN-SPAM and each tool's terms before sending.
* The scraper only reads public pages; JS-only sites may come back thin (flagged as missing info, not guessed).

## Running and tuning the dashboard
* **Access:** set `DASHBOARD_PASSWORD` to require a sign-in, or `DASHBOARD_PUBLIC=1` to open it to anyone with the link (they can then
  view and edit). **To share with management safely**, set `DASHBOARD_PUBLIC=1` and also `DASHBOARD_EDIT_PASSWORD`: the link becomes a read-only
  view (everything can be read and downloaded) and only someone who signs in at `/edit-login` can save, approve or mark anything.
  Without `DASHBOARD_EDIT_PASSWORD` anyone with the link can edit. The research form is always public. Its answers need `RESPONSES_KEY` (open `/responses` and paste it).
* **Speed:** keep the Vercel function in the same region as the Neon database. `vercel.json` pins `sin1` (Singapore) because the
  database is `aws-ap-southeast-1`. A cross-ocean database costs ~300 ms per query; this app does 1 to 4 queries per page.
  Each response carries a `Server-Timing` header (database ms, query count, app ms) so you can see where time goes in the browser's network tab.
* **Safe edits:** forms carry a version. If someone else saved the same lead first, your save is refused with a message instead of
  silently overwriting theirs. Stage changes (dragging, the stage menus) only touch the stage.
* **Tests never touch your data:** `tests/conftest.py` blocks `.env` and `DATABASE_URL`.

## The research form (`/research`)
Deliberately short: a welcome and **three screens** (about two minutes), because people from companies will not write essays for strangers. Deep questions belong in a call, which you offer in the invitation message (`interview.py` has the call guide).
* **Screen 1, your setup (taps):** team, company size, what the company sells, tools used today (Common Room is one chip, "Common Room (used before)" another, so the Common Room status is read from this tap).
* **Screen 2, how it is working today (taps + one optional line):** how well their setup shows who is ready to buy, how disappointed they would be to lose their main tool, the biggest gap today, whether they replaced or dropped a similar tool in the last two years, when they would think about changing their current tool, and what they would change (one line).
* **Screen 3, finish:** name, company, email and "someone else we should ask", all optional. An email is required only if they tick "you may email me". There are no call or scheduling questions in the form.
* **"Other"** on any option reveals a box to say what it is; it is saved as "Other: what they typed". "None" clears the other ticks.
* Edit the wording and options in `research_form.py`. Answers from earlier, longer versions of the form still display and export.

## Research ethics and data-use rules (read before you use any answers)
The case company, Reo.Dev, is the audience for our strategy document, and the people we interview are potential Reo.Dev prospects. That creates a conflict that has to be managed, not ignored:
1. **Tell people who sees the answers.** The form and the invitation say the write-up goes to our instructors and to the case company in combined form, and that nothing identifying is passed on unless they say so. Do not weaken that wording without changing what you do.
2. **Reo.Dev receives aggregate findings only:** counts, themes and anonymised quotes (only where the person ticked the quote box). Never hand over raw responses, names, companies, emails or a "who is unhappy" list built from survey or interview answers.
3. **Keep research and selling apart.** Do not use survey or interview answers to choose or personalise sales outreach to those people. People who responded, and anyone who asked not to be contacted, must stay out of any campaign list or sequence built for Reo.Dev. The campaign target list must come from public information and be a separate step.
4. **Use the right label for what we found.** Interview and survey answers are indicative, not representative (we only asked Common Room customers we could reach, and some self-selected). In the document, separate verified facts, assumptions and targets, and say so.
5. **Check with your instructor** whether Reo.Dev is a real client of the course, what they expect to receive, and whether contacting a competitor's customers for research needs approval. Keep that answer in writing.
6. **Deletion and consent:** delete a person's response on request; email addresses from enrichment tools are used for the invitation only, and only people who answered or asked are contacted again.

## Who to interview, and who we are
* **Role fit (`personas.interview_fit`):** every contact is scored by job title. Best: DevRel, community, developer marketing and developer experience. Strong: growth. Possible: marketing or revenue operations, product marketing. Unlikely: recruiters, event and performance marketers, sales directors and VPs, CROs, and founders or executives at companies of 25 or more people. The board and list are sorted best-first, have "Best targets only" and "Hide unlikely" filters, and the contact search no longer spends credits on unlikely roles. Edit the rules in `personas.py`.
* **Branding:** anything sent to interviewees is written by students about a project. The invitation (`interview.invite`, also used for the email drafts) never speaks as Reo.Dev, never signs as Reo.Dev, and says plainly that Reo.Dev is the project's case company and the sender is a student, not an employee. Set `RESEARCH_FORM_URL` to a neutral address for the form link if you can (the default is `https://mesa-dev-research.vercel.app/research`).

## The survey has its own address
The public form is a second Vercel project (`mesa-dev-research`) built from the same code with `RESEARCH_ONLY=1`, so that address serves only `/research` (everything else, including `/responses`, returns 404). It writes to the same Neon database, so answers still show up on the private dashboard's `/responses`. On the dashboard project, `RESEARCH_URL` sends `/research` to the new address and is used for the invitation link. To deploy the survey site: copy the repo to a new folder, `vercel link --project mesa-dev-research`, set `DATABASE_URL`, `SECRET_KEY` and `RESEARCH_ONLY=1`, then `vercel deploy --prod`. Redeploy it whenever `research_form.py` or `templates/research.html` change.

## How the form's answers feed the insight document
`/responses` has a **Tally of tap answers** (counts per option, out of the people who answered) and a **CSV** with one column per tap group (`n2_tools`, `n13_fit`, `n3_loss`, `n14_gap`, `n6_switched`, `n15_when`, `n4_text`, ...), plus `p_function`, `p_size`, `p_sells`, `cr_status` and `consent`.

| Problem-statement need | Where it comes from |
|---|---|
| A. Segment accounts (type, size, current solution) | `p_sells`, `p_size`, `p_function`, `n2_tools`, `cr_status` |
| A. Unmet need and likelihood to switch | `n13_fit` (how well today's setup works), `n3_loss` (disappointment test), `n14_gap`, `n6_switched`, `n15_when` (when they would think about changing) |
| B. Concerns and barriers | `n14_gap`, `n4_text`; what would trigger an evaluation comes from calls |
| C. Positioning, proof points and offers | Calls (`interview.py`): focus versus platform, what proof lowers the risk of switching |
| D. Channels, buying process, timing of renewals | Calls: where they hear about tools, who decides, renewal month |
| E. Revenue modelling | Not asked in the survey; estimate from size and segment, validate in calls |

Nothing in the form mentions the acquisition or Zoom, so answers are evidence, not agreement with a hypothesis.


## Secondary research workspace (the home page)

The dashboard opens on **Common Room customer research**. Outreach, the board and the interview tools are stage 2 and still work as before.

Workflow: import -> verify -> enrich -> compare products -> customer health -> switching signals -> prioritise -> primary research.

* **Verified, Unverified, Conflicting Evidence.** Computed from evidence rows (link, type, date, confidence, supports or contradicts). A case study on Common Room's site is high confidence; a logo only is medium; a person's name is not evidence that a company is a customer (26+ "customers" in the scraped list are quoted people). Unverified companies sit in the **review queue**, never in the confirmed database, and nothing is deleted.
* **Four kinds of value, always labelled:** verified fact (has a source link), AI interpretation, research hypothesis, and Unknown. A fact saved without a source link is stored as a low-confidence interpretation.
* **Nothing is scored without evidence.** Prioritisation shows each criterion with what it is based on, or Unknown. Tenure on Common Room is used only when a source states the start date (under 1.5 years: more friction; over 2 years: more likely to evaluate). These are hypotheses.
* **Primary research opens per account** only when it is Verified, has at least 6 of 8 core profile fields, and customer health is marked researched. Contacts are classed as target roles (marketing operations, growth, demand generation, martech) or not (very senior, engineering, developer advocates).
* **Corrections.** Every field on a company profile can be corrected; the old value stays in the history.

### The scraper feeds this directly

```bash
python discover.py --deep --sync-db      # re-read Common Room's customers page, sitemap case studies and home/pricing logos; update the research tables
python pipeline.py --fresh               # re-read each company's own pages; refreshed profiles flow to the research tables
```

`--deep` reads the sitemap through the same polite fetcher (robots.txt, one request a second). Re-running never duplicates a company: matching is by website, then by company-name stem. Each company records when it was first seen, last scraped and last verified. Common Room's own site names only about 100 organisations; reaching more needs other public sources (job posts, reviews, press), which you can add as evidence on a company profile.

### Tenure, health and contacts (second iteration)

* **Adoption & tenure** (`tenure.py`). Three kinds of evidence are kept apart: a *confirmed adoption date* (a source states when they started), *confirmed usage by a date* (a source published on that date shows them using it; they may have started long before), and *indirect evidence* (suggests use, no usable date). Employee start dates, company founding and unrelated events are never used. Minimum known tenure is the span between the earliest and latest evidence; an estimated range is shown only when a source states a duration. Categories (hypotheses, not findings): below 1.5 years, 1.5 to 2 years, above 2 years, Unknown. A recent "usage by" date does not make a young customer.
* **Customer health** (`health.py`) has two dimensions. *Product health* is how Common Room works for them, from independent sources only. *Switching readiness* uses initial research weights (explicit dissatisfaction 30%, product gaps Reo.dev can address 25%, cost or ROI 15%, evaluating alternatives 15%, organisational change 10%, tenure hypothesis 5%) and counts only negative, non-vendor signals. Common Room's own case studies are self-reported and never count as satisfaction. No negative evidence is not satisfaction, and long tenure is not dissatisfaction. Each signal records source, publication date, retrieval date, positive/negative/neutral, direct evidence or inference, confidence and relevance to Reo.dev.
* **Contacts** (`contacts.py`). Marketing operations first, then growth and demand generation, then adjacent roles with evidence. A senior title is a flag to check involvement, not a rejection. Involvement (direct user, workflow owner, tool evaluator, indirect, unknown) needs a source; nobody is a "confirmed user" without one. Emails are stored only when a public page shows them. Pipeline: Research Qualified, Contact Discovery, Contact Qualification, Ready for Outreach, Outreach Sent, Replied, Interview Scheduled, Interview Completed, Disqualified / No Response. Drafts ask for 15 minutes and are never sent by the app.
* **Research qualified** needs: verified customer, profile complete enough, secondary research conducted, and at least one research hypothesis. Unknown tenure does not disqualify. It becomes **ready** once relevant employees are identified.
* Load researched data with `python intel_import.py file.json ...` (keys: `evidence`, `facts`, `signals`, `tenure`, `contacts`, `compare`, `health_researched`). Items without a source link are rejected.

### Interview material: two sets

* **Marketing operations and growth** (primary, in the sidebar): the interview guide at `/interview/marketing` (add `?company=<key>` to fill it in from a company's research) and the survey at `/research/marketing`. Questions follow the five key questions in the brief and never mention Zoom or an acquisition.
* **For developers (earlier version)**, collapsed below it: `/interview` and `/research`. The address already sent to people stays the same. Both surveys store into one table; the `variant` column in the CSV says which form a row came from.
* **Research notes:** `python make_research_notes.py` writes `files/common-room-customer-research-notes.md` from the current records (every table and number comes from the database; sections say what is not known).

### Use cases, teams and who to interview

* **Page "Use cases, teams & who to interview"** (`/intel/usecases`, CSVs at `/intel/usecases.csv` and `/intel/contacts.csv`): per confirmed customer, what they use Common Room for, which team uses it, and the junior or mid-level people on that team. A use case is **documented** (a source says so, with a quote) or a **hypothesis** (only a question to ask). The team is whatever the evidence points to and is never assumed to be marketing, growth or operations. Common Room's own pages are labelled self-reported. Data model: `usecases.py` (`ra_usecases`, `ra_uc_notes`); people carry `team`, `seniority_band`, `why_this_person` and a stated work `location` (never inferred from a name).
* **LinkedIn requests sheet** (`/intel/linkedin`): junior and mid-level people only, a 200-character note for each, and Sent, Accepted and Wrong person marks that save on the server. Nothing is sent to LinkedIn from the app; a connection request is tracked separately from the interview-outreach stage.
* **Information from Reo.Dev** (`/intel/reo-inputs`, `reo_inputs.py`): the answers Reo.Dev's team gave, each labelled verified, partly checked, conflicting or reported-only. Reo.Dev's own claims are never repeated to customers as fact.
* **Research notes:** `python make_research_notes.py` writes `files/common-room-customer-research-notes.md` (use cases, teams, Reo.Dev answers and the five key questions, all from the database).

### Sales toolkits and the shared view
* **Overview** is the management page: the headline numbers, the downloads (Top 5 brief, GTM playbook, the two Excel workbooks), the ten strongest targets and what is solid versus unknown.
* **Sales toolkits** (`/intel/toolkits`) lists an account-specific toolkit for each company; each opens as one readable page (`/intel/sales-toolkit/<key>`): the argument, an email for each reader with the placeholders highlighted and Copy / Open-in-mail buttons, the brief the prospect gets (also a PDF), the approval steps and the rendered internal brief. Toolkit content lives in `bespoke/<key>.json`.
* **Campaign execution** holds the tracker (owner, next action, status, results), the tier plays, the timeline and the offer. Nothing is ever sent from the dashboard.

### Reo.Dev's official account list (the universe)
* `reo_list.csv` is the list Reo.Dev sent (domains only, received 2026-11-27); `reo_list.py` folds the same company under two domains (214 organisations from 219 domains). The repository is private because the list is not public: keep it private.
* Every listed account is ranked (Tier 1 top 20, Tier 2 next 50, Tier 3 the rest). Reo.Dev says all of them are Common Room customers; the *Common Room evidence* score is our own public evidence, shown beside the rank, never mixed into it. Common Room customers we found that are not on the list are shown apart.
* Run, in this order, when the list changes: `python discover.py --seed data/seed_reo_list.csv --no-scrape --sync-db` (add accounts), `python enrich_list.py` (profile them from their own pages; uses `steps/s2_heuristic.py`, a keyword reading, unless you run `pipeline.py` with a model key), `python detect_script.py` (looks for Common Room's tracking script and for Reo.Dev's own script, which flags a possible Reo.Dev customer for review).
* **Model key:** set `GEMINI_API_KEY` (Google AI Studio) in `.env`, optionally `GEMINI_MODEL`; `OPENROUTER_API_KEY` still works. `python make_toolkits.py --tiers 1 2` then writes the sales toolkits automatically; each is checked in code (sources from the record only, no internal words, emails only to people in the record) and saved to the database. The toolkit page also has a "Write this toolkit now" button.

### Two sites from one codebase
* **The shared site** (`reodev-leads`, for management) has no student-outreach pages: the interview guides, survey links, form responses, the developer version and the LinkedIn requests sheet return 404 and are not in the menu.
* **The research desk** (`reodev-research-desk`, private) is the same code with `STUDENT_TOOLS=1` and `DASHBOARD_PASSWORD`, so it asks for a sign-in and shows everything. It reads and writes the same Neon database, so a mark made on one shows on the other. To run the same workspace locally, set `STUDENT_TOOLS=1` in `.env`.
* Deploy each from a clean copy: `git archive HEAD | tar -x -C <dir>`, copy the matching `.vercel` link into it, then `vercel deploy --prod`. The public survey form lives on its own project (`mesa-dev-research`).

### GTM prospecting (new customers for Reo.Dev)

* **Page "GTM tiers & overlap"** (`/intel/gtm`): acquisition-eligible ranked accounts by tier, score breakdown with sources, the existing-customer and overlap views, and the sales-toolkit workflow. Excel download: `/intel/gtm.xlsx` (11 sheets, formula-safe).
* **Overlap rule** (`reo_customers.py`): an existing Reo.Dev customer is never an acquisition target (kept visible, labelled "Already Acquired"). A logo on Reo.Dev's own site is only a *potential* overlap and goes to manual review. Reo.Dev's real customer list (about 200) has not been shared, so other accounts are *unknown*: they can be researched and ranked but **cannot be sent to** until verified. Record a finding on the GTM page; a named source is required.
* **Customer evidence** (`custclass.py`): does the company use Common Room? Confirmed (direct evidence), high-confidence inferred (score of 60 or more, two or more sources, one independent of Common Room; never stated as fact), possible or unsupported (research watchlist, not ranked). Each site counts once and all commonroom.io pages count as one vendor source. Quoted people on Common Room's customers page are not companies and are excluded.
* **Scoring** (`gtm.py`): 100-point hypothesis model for acquisition propensity (developer-first fit incl. ecosystem 30, negative Common Room signals 30, buying intent 25, size 10, warm-introduction access 5), shown with the range it could take given what is unknown. Only signals about Common Room itself count as negative (a customer's layoffs or mergers, or the acquisition, do not). Tiers are not padded.
* **Toolkits** (`toolkit.py`, `toolkit_store.py`): an internal brief and a prospect-facing PDF (public facts and labelled hypotheses only, no scores, no claims about competitors). Workflow: draft, edit, approve, send gate (rechecks overlap, approval, content changes, recipient and duplicates). **Sending is never simulated:** with no email integration (`EMAIL_PROVIDER`) it refuses and says why. Human approval is mandatory.
* **Proof of work:** `python make_proof_of_work.py` writes `files/reo-proof-of-work.md` and a draft email to Reo.Dev (`files/reo-email-draft.md`, placeholders for addresses, never sent). Samples are in `files/toolkits/`.

### Scrapers

* `scrapers/own_scraper.py` (requests + BeautifulSoup, robots.txt, one request a second per site) is the default and is never removed.
* `scrapers/smart.py` adds **Firecrawl** when `FIRECRAWL_API_KEY` is in `.env` (local only; the live dashboard does not scrape): own scraper first, Firecrawl for JavaScript-only or thin pages (under `FIRECRAWL_THIN_CHARS`, default 1000) or rate limiting, the result with more text wins, paced with backoff on 429, capped by `FIRECRAWL_MAX_CALLS` (default 100). It is never used for review sites, LinkedIn or analyst sites, and never to get past a 403 block.
* `python scraper_bench.py` runs the same 15 pages through the own scraper, Firecrawl and the combined rule and writes `files/scraper-benchmark.json` (shown in the Excel "Scraper Performance" sheet). Each Firecrawl page costs a credit.

### Safety rules that are enforced in code

Nothing is sent automatically (email, LinkedIn or toolkits). Unsourced items are rejected on import. Missing evidence is "unknown", never negative. Existing Reo.Dev customers are excluded from acquisition. The survey never mentions Zoom or any vendor. Commit with the author address Vercel accepts, and deploy only with approval.
