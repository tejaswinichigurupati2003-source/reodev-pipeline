# Decisions, assumptions, open questions

1. **Reuse existing research, add a thin Studio layer** rather than extend the 20-template old app. Reason: the brief asks for a concise product; old dashboards overlap.
2. **213 organisations:** the 219 domains already folded to 214 through five aliases. We fold one more, `labelstud.io` into `humansignal.com` (Label Studio is HumanSignal's product). Suspected acquisitions (atomicjar, windsurf, oxla, stackstate, votiro) are kept and flagged, not merged, until verified.
3. **No paid API spend.** Messages are rule-written; no LLM critique loop and no new source crawls were run.
4. **Studio state is separate** (`studio/state.db`); original database untouched.
5. **Tier 2 cutoff 55** gives 57 accounts and Tier 3 136 after package verification removed unverified package evidence (it was 81 / 112 before). Fewer accounts with evidence, not a quota target.
6. **Region** is a weak guess from the domain suffix; labelled "not verified".

**Open, need Reo.Dev:** the four active-pipeline accounts to flag; warm-network data (past contacts, investors); approval to spend on LLM refinement and social-source searches; whether Reo wants this deployed and where.
