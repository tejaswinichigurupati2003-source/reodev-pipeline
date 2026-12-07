# Messaging rubric (msg-1.0)

Weights: evidence grounding 25, account specificity 20, novelty 20, business relevance 15, persona and channel fit 10, actionability 10.

**Enforced today in code/tests:** every angle has non-empty account evidence; every message names the account (or, for champion routes, cites the named story); drafts require human edit and approval; funding, package and hiring numbers come from stored data only.

**Not yet automated:** the 100-point scoring of each message, semantic-similarity detection across accounts, and the LLM critique and refine loop. These need a paid model call, which is not approved.

**Known limitation:** angles of the same type share a skeleton (eight types). Evidence, persona and route differ per account, but the wording is template-derived. Treat them as starting drafts; Reo's team should test narratives, then wording.

**Reject if:** it fits most accounts unchanged, claims unsupported results, exaggerates Common Room weakness, fakes familiarity, ignores channel norms, or promises outcomes Reo cannot substantiate. Reo-reported figures (about 2x deanonymisation, live in days) are labelled as Reo's claims.
