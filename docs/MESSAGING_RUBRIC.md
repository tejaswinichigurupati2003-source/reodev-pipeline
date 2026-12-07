# Messaging rubric (msg-1.0)

Weights: evidence grounding 25, account specificity 20, novelty 20, business relevance 15, persona and channel fit 10, actionability 10.

**Enforced today in code/tests:** every angle has non-empty account evidence; every message names the account (or, for champion routes, cites the named story); drafts require human edit and approval; funding, package and hiring numbers come from stored data only.

**Not yet automated:** the 100-point scoring of each message, semantic-similarity detection across accounts, and the LLM critique and refine loop. These need a paid model call, which is not approved.

**Known limitation:** angles of the same type share a skeleton (eight types). Evidence, persona and route differ per account, but the wording is template-derived. Treat them as starting drafts; Reo's team should test narratives, then wording.

**Reject if:** it fits most accounts unchanged, claims unsupported results, exaggerates Common Room weakness, fakes familiarity, ignores channel norms, or promises outcomes Reo cannot substantiate. Reo-reported figures (about 2x deanonymisation, live in days) are labelled as Reo's claims.

## Manual review of Tier 1 messages (2026-12-08)
Findings and fixes:
- **Wrong packages:** name matching attributed other projects' packages to companies (PyPI `flower` is Celery Flower, not Flower Labs; `elastic`, third-party `tailscale`). Added `studio/verify_packages.py`; a package now counts only if its metadata shows the company's domain or GitHub org (64 of 155 matches pass; stricter than needed, so some real packages are dropped). Packages under 10,000 weekly downloads no longer produce an angle.
- **Misclassified roles:** a Technical Writer and "Member of Technical Staff" were counted as DevRel; fixed with a title filter and de-duplication of repeated titles.
- **Thin sales-hiring angle:** now needs two or more distinct sales roles.
- **Implied knowledge:** the Common Room parallel-entry draft said "what you see today"; now "whatever you use today".
- **Stale congratulations:** funding drafts now cite the round and date instead of congratulating on rounds up to 11 months old.
- **Champion route** is only offered when a named person exists in the public story.
- **Community drafts** now name the community types ("your Discord and Reddit communities").
Still weak: drafts of one angle type share a skeleton, and Tier 1 accounts with a single angle (ProjectDiscovery, Ably, Weaviate) rest on thin evidence and should get hand research before any send.
