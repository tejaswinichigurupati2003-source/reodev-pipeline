# Research quality audit (November 2026)

This records why the first research run was weak and what was changed. All numbers were read from the live database before any change.

## What the data showed

| Area | Finding |
|---|---|
| Verification | 37 "verified" companies. 34 of them rest only on pages published by Common Room. Only 3 have a source that Common Room does not own. Only 4 evidence rows had any date, and the scraper had stored the day it read a page in the field that looked like a publication date. "Verified" meant "a case study exists", not "uses Common Room now". Current use was established for 2 companies. |
| Tenure | 62 records, 57 from commonroom.io, 38 undated. "36 of 37 have tenure evidence" counted indirect and undated records. Only 3 companies had a dated record from a source Common Room does not own. Two dates came from a listing page and a search snippet. |
| Health | 77 signals. 57 were about the company (reorganisations, hiring), not about Common Room. 33 were published by Common Room. Only 3 were independent product-health signals. 28 had no publication date. No review site could be read. |
| Prioritisation | One scale mixed customer evidence, research value and switching evidence. A company needed a "researched" flag (set by agents on a lenient basis), a hypothesis, a profile of 6 of 8 fields and a contact, so only 2 qualified. Research value (how useful is an interview) did not exist as a dimension. |
| Contacts | 64 contacts at confirmed customers: 4 marketing operations, 5 growth or demand generation, 18 deprioritised, 29 not a target role (sales development, community, product). No LinkedIn URL for anyone. Every agent-found person came from Common Room's own quotes page, which is a vendor-chosen sample. |

## Audit of the nine first-run agents

| Agents | Asked to do | Sources used | Problems |
|---|---|---|---|
| Tenure x3 (13, 12, 11 companies) | Adoption and usage dates | Search summaries and commonroom.io pages | About 92% of records came from Common Room's own pages; most pages undated; a few dates came from listings or snippets; one record quoted a search summary, not the page. Some searches were rate-limited because they ran in parallel. |
| Health x3 | Reviews, complaints, gaps, cost, alternatives and org changes, per company | Generic web search, 1 to 3 searches per company | 18 signals in total, almost all company context. One agent flagged 11 of 12 companies "researched" after generic searches; another flagged none. No staff reviews exist publicly per company: the right level for reviews is the product, which was never researched. |
| Contacts x3 | 2 to 3 marketing operations or growth people | commonroom.io quotes and case studies, a few job posts | 35 people, mostly sales development and community. No LinkedIn URLs, no emails. The Apollo connector (people search by title and company) was never used. |
| Verification x4 (earlier run) | A second source for logo-only customers | Search | Found a second source for 11 of 46, mostly Common Room's own testimonials; 1 to 4 searches per company. |
| Profile x2 and comparison x1 (earlier run) | Firmographics, comparison | Company pages, press, search summaries | Useful but several values came from aggregators; review figures came from search summaries because G2, Capterra and TrustRadius block automated readers. |

## Root causes

1. Search tool returned summaries and was rate-limited by parallel calls; agents did 1 to 3 searches per company.
2. The same sources were used for every task, so most evidence was Common Room's own.
3. No rule that a date must be stated by the source, so undated pages produced tenure.
4. "Researched" was a flag an agent could set. It is now earned only from recorded coverage per research angle.
5. One status ("Verified") answered two questions: is there a relationship, and is it current.
6. Company context was mixed with evidence about Common Room.
7. Product experience was researched company by company, where it does not exist, instead of at product level.
8. Contacts were taken from a vendor-chosen list instead of searched by role.

## What changed

* Customer status: Confirmed current, Confirmed historical (relationship documented, current use not established), Unverified, Conflicting evidence. Evidence now records publication date, retrieval date and last-confirmed-usage date. Every classification is kept in a history table, beginning with the first rule's result.
* Tenure: only dates the source itself shows or states count. Undated pages are indirect evidence and never establish tenure. Old evidence is flagged as not re-confirmed.
* Health: product experience (independent, about Common Room) is separate from switching evidence and from company context. Each signal records what it is about, the workflow, why it could matter to Reo.dev and what to validate. Product-level findings are stored separately.
* Research status is earned from recorded coverage of five angles, with the sources checked. An agent's own claim is rejected on import.
* Prioritisation: customer evidence, research value and switching opportunity are shown separately. Five categories. Unknown is shown as unknown and never penalised.
* Contacts: roles follow the brief; sales and community roles are not targets; each contact has an interview fit with reasons and a LinkedIn search link instead of an invented profile URL.
* Agents: one responsibility each, structured source-backed output, sequential searches, blocked sources recorded, no bypassing of access controls.
