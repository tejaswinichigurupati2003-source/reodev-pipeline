# Progress (resume here)

Updated 2026-12-07. Machine-readable status: `docs/status.json`.

Done: audit, ICP/scoring, tiers, angles, initiatives, six-page UI, execution state, tests, docs.
Reddit: no automated route available; manual paste-in import is the only option if someone has 20 minutes.
Next, in order: (1) get Reo's four active-pipeline accounts and flag them; (2) optional Stack Overflow / GitHub Discussions search (free); (3) LLM critique pass on Tier 1 messages (needs spend approval); (4) warm-path data; (5) deploy.
Commands: `python studio/build.py`, `STUDIO_PASSWORD=x python studio/gtm_studio.py`, `python -m pytest tests/test_studio.py`.

## UI redesign and curated angles
- Left-sidebar Spectrum light UI (violet, coral, teal, sun), bento overview with real score histogram and tier bar, avatar cards, hand-written badge.
- studio/curated_angles.json: 10 hand-written angles for LiveKit, Supabase, Pulumi, Kestra, Lightning AI; loaded first by build.py.
- New page /findings (What we found): 15 script-detected, 6 public-page, 192 no evidence; no Common Room dissatisfaction found in HN, Dev.to or Reddit sample.

