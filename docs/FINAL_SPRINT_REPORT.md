# Final MVP sprint: execution report

Checkpoint before changes: git tag `checkpoint-pre-final-sprint`. Sales production deployment untouched; no new app, no new top-level nav item.

## Sales audit (what was reused, what was not)
- Reused as data or logic: Common Room customer research (documented current/historical customers, `studio/cr_evidence.json`), evidence-class thinking (custclass), persona mapping idea, G2 deck objections, Reo call notes, script-scan results (already in Studio).
- Kept out: deal journey, negotiation/closing screens, growth/A-B tooling, campaign model, survey, the Sales UI.
- Deferred: network/intros schema (no verified data), 29 bespoke toolkits (reference only), objection copy that was not buyer research.

## Built
- `studio/reco.py`: the single recommendation service (7 canonical angles, hard eligibility, 25/20/15/15/15/10 score, alternatives, why-not, confidence, missing and contradictory evidence). Muni's priority order is separate (`priority_key`). Opportunity, evidence confidence and outreach readiness stay separate.
- Common Room evidence classes: 213 organisations (219 received, 6 duplicates folded) classified into the six classes; counts shown on Overview and Findings add up.
- `studio/knowledge.json`: canonical angles, G2 objections (cited to the deck; original URLs unavailable), offers, regions, verified founder facts, Heavybit investor overlap (4 accounts, potential route only).
- `studio/content.py` + `studio_asset` table: one "Activate this angle" workflow (email, LinkedIn, ad, call; article, Reddit, X, Slack/Discord on demand), review states, Markdown export.
- Messaging: account-first and angle-first views. Channels: three complete campaigns and a distribution table. Playbooks: two-week ABM plans and eight priority toolkits. Account page: Summary, People, Evidence, Strategy.
- Signals carry source and date; Scout is grounded in the recommendation, readiness and need signals.

## Not done / limits
- No warm route is verified; renewal dates unknown; Reo capability claims (2x identification, person-level intel) are client-reported.
- Six dissatisfied and four pipeline accounts were never identified and are not guessed.
- Weights are proposed defaults, not validated. Crons on Vercel not yet observed firing.
- Evaluator access: open access, no admin page, no send capability; AI and web search are capped.
