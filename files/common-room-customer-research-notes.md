# Common Room customers: secondary research notes

Generated 2026-11-11 from the research database (`make_research_notes.py`). These notes answer the five key questions in the brief **only as far as public evidence allows**. Where the research has nothing, the section says so. Nothing here is a forecast, and no claim about Zoom or Common Room is included unless a named source states it.

**How to read the labels.** *Fact* means a source states it. *Reported* means one source states it and we have not corroborated it. *Hypothesis* means a reading to test in interviews, not a finding. Confidence is high, medium or low as the source deserves. Anything published by Common Room itself (its case studies, quotes page or blog) is **self-reported**: it can show that a relationship exists but not that customers are satisfied.

## 0. What was researched, and what was not

- **Company list:** 106 records came from Common Room's public customers page, its sitemap case studies and logo walls. 37 are **confirmed customers** (a case study, a named testimonial, or two independent sources): **4 confirmed current** and **33 confirmed historical** (relationship documented, current use not established; this does not mean they stopped). 35 more are real companies shown only as a logo (for example Databricks, Figma, HubSpot, MongoDB, Okta, Slack, Snowflake) and 34 are names of people quoted on the page, not companies. These 69 are kept in a review queue and are **not** treated as customers.
- **The brief's "about 200 accounts":** Common Room's own site names about 106 organisations in what we could read. We found no other public customer list, so the other accounts cannot be identified from public sources alone.
- **Sources that were blocked:** G2, Capterra, TrustRadius, Gartner Peer Insights and LinkedIn do not allow automated reading. Review figures from them are not used unless marked as search-summary only. We did not bypass the blocks.
- **Not done:** no customer interviews, no survey responses (the only response in the database is our own test), no pricing quotes from customers, no revenue modelling.
- **Apollo people search** is not available on the current plan, and LinkedIn cannot be read, so no contact has a verified LinkedIn profile URL.

## Key question A: where is the opportunity?

### A1. Who the customers are (segmentation we can support)

- **Size** is known for 9 of 37 confirmed customers (from company pages and press; several are estimates): 1,000+: 2, 200 to 999: 5, 50 to 199: 2.
- **Developer audience:** 11 of 37 confirmed customers are recorded as selling to developers, 3 as not, and 23 are unknown (read from the company's own pages by a model, then cross-checked against quoted text; medium to low confidence).
- **Industry** (as recorded, free text): open source company (6), saas other (5), unknown (5), devtool (4), AI software development platform (1), data or ai platform (1), AI / distributed computing software (1), Data integration / data infrastructure software (1).
- **Use cases** are documented for several customers in Common Room's own case studies (for example warm outbound from GitHub and product signals, community health tracking, ABM audiences, support). These are the vendor's account of customer use, so treat them as **self-reported**.
- **Company type, current solution and likelihood to switch** cannot be segmented reliably yet: the research has size, stage and industry for most customers but no public statement of satisfaction or intent to switch for any of them (see A3).

### A2. Evidence about the surrounding tool stack

Public job posts that name tools are the only independent view of what customers use alongside, or instead of, Common Room. Each is a single post, often undated, so this shows what a company asked candidates to know, not what it currently runs.

**Posts that name Common Room** (evidence that the company asks for Common Room experience; a post is not proof of current use):

| Company | What the post says | Date | Confidence | Source |
|---|---|---|---|---|
| Airbyte | A Senior GTM Engineer job post lists Common Room among Salesforce, Clay and Snowflake to evaluate, implement and maintain, and names Common Room experience as relevant. Page says 'Posted 6+ months ago' (a search summary dated it... | unknown | medium | [jobs.svangel.com](https://jobs.svangel.com/companies/airbyte/jobs/75698079-senior-gtm-engineer) |
| Asana | A Community Program Lead, Membership role at Asana (San Francisco, hybrid) lists Common Room under technical operations of the community program and community-management tools in qualifications; the listing is closed and shown as... | unknown | medium | [jobs.kaporcapital.com](https://jobs.kaporcapital.com/companies/asana/jobs/33244053-community-program-lead-membership) |
| Superhuman | 'Community Manager, Forum' (Superhuman, remote US) says to be comfortable using community engagement tools (e.g., Common Room) to track sentiment, engagement and growth; job removed 2025-12-24. | 2025-12-24 | medium | [builtin.com](https://builtin.com/job/community-manager-forum/7429261) |
| Incident.io | GTM Systems Engineer role at incident.io (job page removed 2025-09-25) lists the tool suite including "Common Room (community intelligence)". | 2025-09-25 | medium | [builtin.com](https://builtin.com/job/gtm-systems-engineer/6773118) |
| Semgrep | Growth Marketing Manager, PLG (posted 2026-03-23) reportedly says the role uses Common Room alongside Dreamdata and expects experience with Common Room or Dreamdata. Source page returned HTTP 410; read via search summary. | 2026-03-23 | low | [startup.jobs](https://startup.jobs/growth-marketing-manager-plg-semgrep-dev-8144387) |
| Grammarly | 'Community Manager, Ambassador' (posted 2026-08-14, San Francisco) lists managing and growing community platforms including Slack and Common Room and experience with Common Room; no longer accepting applications. | 2026-08-14 | high | [jobs.generalcatalyst.com](https://jobs.generalcatalyst.com/companies/grammarly/jobs/89922849-community-manager) |
| Grammarly | Superhuman (formerly Grammarly) GTM Systems Manager, Growth Motions: "Act as the primary owner and strategist for Common Room and related engagement platforms." and "GTM engagement platforms (e.g., Common Room, Outreach, Clay,... | 2025-07-17 | medium | [builtin.com](https://builtin.com/job/gtm-systems-manager-growth-motions/6315565) |
| ClickHouse | Senior Demand Generation Manager post: 'Proficiency in Salesforce and Marketo. Prefer experience in intent-based selling tools like Common Room.' Page shows no posting date, only a removal notice of Feb 23, 2026. | unknown | medium | [builtin.com](https://builtin.com/job/senior-demand-generation-manager/4745954) |

**Posts that name other tools and not Common Room** (context on the surrounding stack; no conclusion about Common Room):

| Company | What the post says | Date | Confidence | Source |
|---|---|---|---|---|
| Replit | Replit posted a Head of Marketing Operations role (posted Jul 21, 2026). The posting does not name Common Room. | 2026-07-21 | medium | [careers.georgian.io](https://careers.georgian.io/companies/replit-2/jobs/87018303-head-of-marketing-operations) |
| Workvivo | Workvivo Marketing Operations Manager listing (Emergence job board): "marketing automation platforms (e.g., HubSpot, Marketo, Pardot)", "CRM systems (e.g., Salesforce)", "analytics tools (e.g., Anaplan, PowerBI or Tableau)".... | unknown | low | [talent.emcap.com](https://talent.emcap.com/companies/zoom/jobs/29677802-marketing-operations-manager-workvivo) |
| Atlan | Atlan Marketing Operations Manager post (Insight Partners board, posted Nov 12 2025) lists HubSpot, Salesforce and Demandbase; Head of GTM Systems post lists Salesforce, HubSpot, Outreach, Gong, Clay, ZoomInfo, Vitally. Neither... | 2025-11-12 | low | [jobs.insightpartners.com](https://jobs.insightpartners.com/companies/atlan/jobs/62030379-marketing-operations-manager) |
| Atlan | Atlan Marketing Operations Manager post (Unreasonable Group job board): "Experience with Marketing Automation Platforms & CRMs (e.g., Hubspot, Salesforce, Salesloft etc)". Common Room not named. Page shows only 'Posted 6+ months... | unknown | low | [jobs.unreasonablegroup.com](https://jobs.unreasonablegroup.com/companies/atlan/jobs/33527463-marketing-operations-manager) |
| Weaviate | Weaviate is hiring a Developer Marketing Manager, Lifecycle Marketing Manager, Event Marketing Manager and developer relations roles; none seen mention Common Room. | 2026-03-27 | low | [careers.weaviate.io](https://careers.weaviate.io/) |
| Temporal | Temporal posted a Director, Marketing Operations role (posted Oct 14, 2026) that mentions leading a migration off Marketo to AI-native marketing automation, plus Salesforce, enrichment and intent tools. It does not name Common... | 2026-10-14 | medium | [jobs.a16z.com](https://jobs.a16z.com/jobs/temporal-technologies/09192de4-81c0-4da5-b632-e240637bf02b--director-marketing-operations) |
| Incident.io | incident.io GTM Systems role (Built In, titled 'GTM Systems & AI Architect', removed 7 Jul 2026): the page I read does not name Common Room or Clay; it says "Own and evolve our AI-powered GTM tech stack (CRM, enrichment,... | 2026-07-07 | low | [builtin.com](https://builtin.com/job/gtm-systems-engineer/8301567) |
| Pulumi | Pulumi marketing roles seen (Director of Events Marketing focused on developer communities, Director of Field Marketing, Technical Product Marketing); none mention Common Room. | unknown | low | [jobs.madrona.com](https://jobs.madrona.com/companies/pulumi/jobs/35641260-director-of-events-marketing) |
| Northflank | Northflank Growth Lead (Built In, 'Reposted 3 Months Ago', undated): "Build a meaningful presence on Reddit, HN, StackOverflow, and other developer hubs." No Common Room, Clay or HubSpot named; growth owned by a single Growth... | unknown | low | [builtin.com](https://builtin.com/job/growth-lead/4457197) |
| Apollo GraphQL | A Head of Marketing job is posted (one Insight Partners listing no longer accepting applications), describing expansion into AI agent middleware, working with Developer Relations; a Marketing Operations Program Manager role also... | unknown | low | [builtin.com](https://builtin.com/job/head-marketing/8154782) |
| Vercel | Vercel Sr. Marketing Operations Manager, Systems: "Manage the marketing automation platform (Inflection.io) and its integration with Salesforce and other GTM tools" and "Proven track record managing complex integrations (Tray.io,... | unknown | low | [jobs.accel.com](https://jobs.accel.com/companies/vercel/jobs/63627032-sr-marketing-operations-manager-systems) |
| Supabase | Supabase Growth Operations Lead posting (page says removed 2025-09-25) names only Notion/Airtable as bonus project tools; no Common Room, Clay or HubSpot. Verbatim: 'Project management tools like Notion, or Airtable.' An... | unknown | low | [builtinboston.com](https://www.builtinboston.com/job/growth-operations-lead/6558051) |

### A3. Likelihood to switch

- Independent evidence about Common Room itself that a customer is dissatisfied, has a cost concern or is evaluating an alternative: **0 of 37 customers**. 26 have only a hypothesis (a change at the company, such as a merger or layoffs); 11 have nothing.
- **This is not evidence of satisfaction.** Staff reviews of a specific company's use are rarely public, and review sites could not be read. The absence of complaints is not treated as a positive signal anywhere in this research.
- One related fact, from Common Room's own case study and therefore self-reported: Northflank tried an unnamed competitor tool, reported data and persona problems after six months, and returned to Common Room.

### A4. Which accounts look most worth investigating first

Ranked on six separate dimensions (ICP fit, developer ecosystem and use cases, evidence of Common Room use, product gaps, switching evidence, value of learning). Unknown dimensions count as a neutral 50%, so missing evidence neither helps nor hurts. This ranks **where to investigate**, not who will switch. Outreach progress is not part of it. Weights and thresholds are initial settings.

| # | Company | Status | Score | Evidence | Category | Why | Unknown |
|---|---|---|---|---|---|---|---|
| 1 | Superhuman | current customer | 77 | 83% | High-value research account | Score 77 with 83% of the weight resting on evidence. | Product gaps Reo.dev could address |
| 2 | Incident.io | historical customer | 68 | 83% | High-value research account | Score 68 with 83% of the weight resting on evidence. | Product gaps Reo.dev could address |
| 3 | Airbyte | current customer | 67 | 83% | High-value research account | Score 67 with 83% of the weight resting on evidence. | Product gaps Reo.dev could address |
| 4 | Atlan | current customer | 67 | 83% | High-value research account | Score 67 with 83% of the weight resting on evidence. | Product gaps Reo.dev could address |
| 5 | Supabase | historical customer | 66 | 67% | High-value research account | Score 66 with 67% of the weight resting on evidence. | Product gaps Reo.dev could address; Switching or alternative evaluation |
| 6 | Grafana Labs | historical customer | 66 | 39% | Useful customer to interview | Worth interviewing for how they use the tool (score 66, confidence 39%). No documented dissatisfaction, which is not a reason to skip them. | ICP and company fit; Product gaps Reo.dev could address; Switching or alternative evaluation; Value of learning from this company |
| 7 | Webflow | historical customer | 65 | 83% | High-value research account | Score 65 with 83% of the weight resting on evidence. | Product gaps Reo.dev could address |
| 8 | Temporal | historical customer | 64 | 83% | High-value research account | Score 64 with 83% of the weight resting on evidence. | Product gaps Reo.dev could address |
| 9 | Weaviate | historical customer | 64 | 67% | High-value research account | Score 64 with 67% of the weight resting on evidence. | Product gaps Reo.dev could address; Switching or alternative evaluation |
| 10 | ClickHouse | historical customer | 63 | 50% | High-value research account | Score 63 with 50% of the weight resting on evidence. | ICP and company fit; Product gaps Reo.dev could address; Switching or alternative evaluation |
| 11 | Replit | historical customer | 61 | 83% | High-value research account | Score 61 with 83% of the weight resting on evidence. | Product gaps Reo.dev could address |
| 12 | Pulumi | historical customer | 61 | 67% | High-value research account | Score 61 with 67% of the weight resting on evidence. | Product gaps Reo.dev could address; Switching or alternative evaluation |
| 13 | Workvivo | historical customer | 60 | 83% | High-value research account | Score 60 with 83% of the weight resting on evidence. | Product gaps Reo.dev could address |
| 14 | Zapier | historical customer | 60 | 67% | High-value research account | Score 60 with 67% of the weight resting on evidence. | Developer ecosystem and use-case relevance; Product gaps Reo.dev could address |
| 15 | Asana | historical customer | 59 | 67% | Useful customer to interview | Worth interviewing for how they use the tool (score 59, confidence 67%). No documented dissatisfaction, which is not a reason to skip them. | ICP and company fit; Product gaps Reo.dev could address |

Category counts across 35 company rows (duplicate records of one organisation are folded): Strong switching opportunity 0, Interesting product gap 0, High-value research account 13, Useful customer to interview 18, Insufficient evidence 4. No company is a *Strong switching opportunity* or an *Interesting product gap*, because no independent evidence ties a specific company to a problem with Common Room.

### A5. Size of the opportunity

**Not estimated.** A revenue estimate needs customer counts, deal sizes and win rates that public sources do not give. The only figures available are the number of confirmed customers (37), Common Room's published list price (see E1), and vendor-side estimates that are not suitable for sizing.

## Key question B: what is likely to change?

### B1. The acquisition: what named sources state

- **Fact (high confidence; primary source read and dated):** Zoom's own blog, ["Zoom to acquire Common Room"](https://www.zoom.com/en/blog/zoom-to-acquire-common-room/), published 2 July 2026, says Zoom "has entered into a definitive agreement to acquire Common Room". The press followed: [The Next Web](https://thenextweb.com/news/zoom-acquires-common-room-ai-sales) on 3 July 2026 and [CallCentreHelper](https://www.callcentrehelper.com/zoom-agreement-acquire-common-room-275337.htm) on 6 July 2026. Financial terms were not disclosed in the coverage we read.
- **Reported (high confidence, 2026-07-06):** UC Today (editor Marcus Law, 6 July 2026): 'Nothing changes immediately for organisations already running Zoom Workplace, Contact Center or Revenue Accelerator'; Zoom 'hasn't published an integration timeline for Common Room'; financial terms not disclosed. Standalone future not stated. [uctoday.com](https://www.uctoday.com/unified-communications/what-zooms-common-room-acquisition-says-about-its-ai-strategy/)
- **Reported (high confidence, 2026-09-28):** UC Today (28 Sept 2026): launch included 'Common Room by Zoom as a product customers can buy in its own right'; Common Room and ZRA 'remain distinct products joined by specific integration points'. Lian names full integration into one context layer as top priority; 'Zoom has not yet published a timeline'. Pricing not discussed. [uctoday.com](https://uctoday.com/zooms-linda-lian-on-replacing-the-sales-frankenstack)
- **Not established:** what happens to existing customers' pricing, roadmap or contracts; the exact closing date (one search summary said 17 July 2026 but no page we read confirms it); whether customers are leaving. We found **no named customer cancelling or evaluating alternatives because of the deal**.
- **Vendor-authored commentary (treat as opinion, not fact):** two competitor or content-marketing pages describe Zoom's earlier acquisitions (Workvivo kept standalone, Solvvy folded into another product) and argue roadmaps follow the acquirer. Both authors have a commercial interest.
- **A customer is already owned by the acquirer:** Workvivo, a confirmed customer in this list, is part of Zoom (acquisition agreement April 2023, per its own pages). Whether that affects its use of Common Room is **unknown** and is a good first question for an interview.

### B2. What independent sources say about the product

24 product-level findings come from sources not owned by Common Room and 15 from vendor-authored or competitor pages (listed separately). The strongest cluster is **about ten reviews on one review aggregator dated early to mid 2026 (probably syndicated from G2, which could not be read)**, so it is independent but narrow and medium to low confidence. These are **hypotheses to validate in interviews, not findings about any named customer.**

**Integrations**

- (negative, medium, 2026-07) **HubSpot integration tricky to set up and source of sync problems**: Software Finder review aggregator (10 user reviews; page itself undated, newest review July 2026; likely syndicated from other review sites). Reviewer Kylie B. (mid-market, July 2026) says the HubSpot integration was tricky to set up and caused data sync problems, partly blamed on their own HubSpot config. Another anonymous reviewer calls some HubSpot flows 'hacky'. [softwarefinder.com](https://softwarefinder.com/sales-tools/common-room/reviews)
- (neutral, medium, undated) **Warehouse data can be pushed into Common Room via Hightouch**: Hightouch (partner page, undated) says it can 'Sync information for Community Members and Community Organization' into Common Room from 35+ sources incl. Snowflake, BigQuery, Databricks. States no limitations; objects limited to members and organizations. [hightouch.com](https://hightouch.com/integrations/destinations/common-room)
- (neutral, medium, 2024-04-16) **Open-source package usage data arrives via a Scarf partner integration**: Scarf announcement (vendor partner, 2024-04-16): integration 'coming soon'; Scarf CEO: 'This integration bridges the gap between open source data and other customer signals'. Suggests usage signals need partners. [about.scarf.sh](https://about.scarf.sh/post/new-integration-scarf-common-room-supercharged-insights-for-open-source-projects/)
- (neutral, medium, 2023-05-30) **Open-source projects buy Common Room; PMC member questions its special permissions; Orbit seen as free alternative**: Apache Iceberg dev list (May 2023): 'We are paying for Common Room in Tabular and Confluent/Kafka and Imply/Druid have this integration set up as well'; Orbit free OSS tier 'limited to 3-5 users'; a PMC member asked why Common Room needs special permissions. [go.mail-archive.com](https://go.mail-archive.com/dev@iceberg.apache.org/msg04421.html)

**Reporting**

- (negative, medium, 2026-07) **In-app analytics weak; reports need vendor engineering or support**: Software Finder review aggregator (10 user reviews; page itself undated, newest review July 2026; likely syndicated from other review sites). An enterprise reviewer (July 2026): 'The weak spot for us is the analytics and reporting side inside the UI'; wants results by manager/team tied to sequences and relies on Common Room engineers. Another says changing report columns requires contacting support. [softwarefinder.com](https://softwarefinder.com/sales-tools/common-room/reviews)

**Data quality**

- (negative, medium, 2026-07) **Bad records in the platform require manual cleanup**: Software Finder review aggregator (10 user reviews; page itself undated, newest review July 2026; likely syndicated from other review sites). Anonymous mid-market reviewer (July 2026): 'when bad records end up in your room, you're stuck dealing with them'; says cleanup hurt their bottom line. [softwarefinder.com](https://softwarefinder.com/sales-tools/common-room/reviews)
- (negative, medium, 2026-07) **Intent signals too broad; unclear why an account was flagged; deanonymization doubts**: Software Finder review aggregator (10 user reviews; page itself undated, newest review July 2026; likely syndicated from other review sites). Reviewer (3/5, July 2026): 'the intent signals come across as a bit too broad'; doubts the deanonymization feature. [softwarefinder.com](https://softwarefinder.com/sales-tools/common-room/reviews)
- (neutral, low, undated) **Identification quality varies by source: GitHub strong, Discord weak**: GTME Pulse review (undated, author unnamed, no disclosed affiliate): 'GitHub identification is excellent because GitHub usernames and email addresses often link to real identity'; 'Discord identification is harder because Discord users hide behind pseudonyms'; 'over-engineered' for small or non-developer communities. [gtmepulse-com.pages.dev](https://gtmepulse-com.pages.dev/tools/common-room-review/)

**Features**

- (positive, medium, 2026-07) **Positive: GitHub plus website visit signals, unified person view, easy outreach enrolment**: Software Finder review aggregator (10 user reviews; page itself undated, newest review July 2026; likely syndicated from other review sites). Ben L. (5/5): 'Being able to track website visits alongside GitHub data has been really valuable.' Another calls it 'All in one community intelligence'; an enterprise reviewer says its AI helped them switch from Pocus. [softwarefinder.com](https://softwarefinder.com/sales-tools/common-room/reviews)
- (negative, medium, 2026-07) **Organization vs account object overlap confusing**: Software Finder review aggregator (10 user reviews; page itself undated, newest review July 2026; likely syndicated from other review sites). Joe H. (July 2026): 'The way organizations and accounts overlap is something I don't like'; team filters by account objects instead. [softwarefinder.com](https://softwarefinder.com/sales-tools/common-room/reviews)
- (neutral, low, 2026-07) **Missing: LinkedIn audience mapping, agentic workflows, orchestration, CRM replacement**: Software Finder review aggregator (10 user reviews; page itself undated, newest review July 2026; likely syndicated from other review sites). Reviewers want 'direct audience mapping to LinkedIn', agentic workflows, ABM/AI orchestration, and a 'true replacement for traditional CRM platforms'. [softwarefinder.com](https://softwarefinder.com/sales-tools/common-room/reviews)
- (negative, medium, 2023-12-15) **HN: closest tool for comparing OSS communities but lacks KPI scorecards**: Ask HN (atwong, 15 Dec 2023): 'The closest I've seen is just measuring my own community using Common Room'; says it lacks scorecard features for key KPIs and guidance on what to improve. Commenters suggested OpenSauced, crowd.dev, Bitergia, OSS Insight. Nearly three years old; OSS-community use case. [news.ycombinator.com](https://news.ycombinator.com/item?id=38649346)

**Support**

- (neutral, medium, 2026-07) **Support praised by several reviewers, but one reports 3+ month resolution**: Software Finder review aggregator (10 user reviews; page itself undated, newest review July 2026; likely syndicated from other review sites). Positive: 'fantastic support' (Kylie B.) and 'support is excellent' (anonymous). Negative: 'Support has been quite slow and it took more than three months' (anonymous mid-market). [softwarefinder.com](https://softwarefinder.com/sales-tools/common-room/reviews)
- (negative, medium, 2026-07) **SoftwareFinder: value-for-money 5-10; slow support, bad records, broad signals**: Ten anonymised reviews (mostly July 2026) score value-for-money 5 to 10. Cons: 'Support has been quite slow and it took more than three months for our issues to finally get resolved'; 'when bad records end up in your room, you're stuck dealing with them'; 'the intent signals come across as a bit too broad'. No review cites price figures. [softwarefinder.com](https://softwarefinder.com/sales-tools/common-room/reviews)

**Workflow**

- (neutral, medium, 2026-05-20) **Clay community: buy Common Room or build a signal layer in Clay**: Clay community thread (20 May 2026), poster Arushi G.: 'We're evaluating whether to buy Common Room or build our own signal layer'. One reply (Abdul W.): building in Clay 'usually becomes signal quality + maintenance over time'. Roles not shown; one reply only; forum is Clay's own, so audience skews build-in-Clay. [community.clay.com](https://community.clay.com/x/general/msg_xcz3Qy2ucYu4/seeking-insights-on-using-common-room-vs-building)

**Pricing roi**

- (negative, low, 2026-02-11) **r/sales comment negative about the sales pitch**: r/sales thread on buyer-intent tools (third-party archive snapshot of 2026-02-11; 10 of 15 comments captured): 'Common Room is garbage, had them pitch to us and the rep was terrible'. Concerns the sales experience, not the product. [reddit.sentinel-team.org](https://reddit.sentinel-team.org/posts/1r1k2ly/snapshots/2026-02-11T21%3A30%3A25.553416Z)

**Other**

- (neutral, high, 2026-07-06) **Trade press: terms undisclosed, no integration timeline, nothing changes immediately**: UC Today (editor Marcus Law, 6 July 2026): 'Nothing changes immediately for organisations already running Zoom Workplace, Contact Center or Revenue Accelerator'; Zoom 'hasn't published an integration timeline for Common Room'; financial terms not disclosed. Standalone future not stated. [uctoday.com](https://www.uctoday.com/unified-communications/what-zooms-common-room-acquisition-says-about-its-ai-strategy/)
- (neutral, medium, 2023-03-02) **Independent business research: integrations at core; graduation risk as companies scale**: Contrary Research (independent; discloses affiliate investment in a customer, Replit) says 'Common Room's integrations lie at the core of its product' and flags that the value of community and Common Room may stop rising one-to-one as companies scale. [research.contrary.com](https://research.contrary.com/reports/common-room)
- (neutral, low, 2023-12-15) **Hacker News: one poster uses Common Room to measure their own community**: atwong in Ask HN thread (2023-12-15): 'The closest I've seen is just measuring my own community using Common Room (commonroom.io)'. Only organic HN mention found; Common Room co-founder comments excluded as vendor-authored. [hn.algolia.com](https://hn.algolia.com/api/v1/items/38649346)
- (positive, low, 2023-02-27) **Outside practitioner endorses community data tooling**: DevRel Roundtable (recorded 2023-02-27; co-hosted by Common Room's Head of Community, so partly vendor-adjacent): Richard Millington of FeverBee: 'I think common room does a great job of this' and 'any tool is only as good as what you plan to do with it.' [developerrelations.com](https://developerrelations.com/podcasts/devrel-roundtable/data-driven-community-management)
- (neutral, low, 2026-07) **Reviewer worry: features absorbed by larger platforms**: SoftwareFinder reviewer (Mid Market 51-100, July 2026, anonymised, rated 5.0): 'My only concern is whether these capabilities might eventually get absorbed by larger platforms.' [softwarefinder.com](https://softwarefinder.com/sales-tools/common-room/reviews)
- (neutral, high, 2026-03-20) **Apollo acquired Pocus (March 2026): rivals consolidating**: The Next Web (20 Mar 2026): Apollo acquired Pocus as part of an AI-native GTM operating system; customers include Asana, Canva, Monday.com. Does not mention Common Room or what changes for Pocus customers. [thenextweb.com](https://thenextweb.com/news/apollo-acquires-pocus-revenue-intelligence-gtm)
- (positive, low, 2026-07) **Reviewer moved from Pocus to Common Room (July 2026)**: SoftwareFinder anonymous Enterprise (500+) reviewer, July 2026, rated 4.0: 'that played a big part in our decision to move over from Pocus.' Reason is cut off in my read. Same reviewer says reporting inside the UI is hard to work with. [softwarefinder.com](https://softwarefinder.com/sales-tools/common-room/reviews)
- (positive, high, 2026-09-28) **Common Room by Zoom still sold standalone (Sept 2026)**: UC Today (28 Sept 2026): launch included 'Common Room by Zoom as a product customers can buy in its own right'; Common Room and ZRA 'remain distinct products joined by specific integration points'. Lian names full integration into one context layer as top priority; 'Zoom has not yet published a timeline'. Pricing not discussed. [uctoday.com](https://uctoday.com/zooms-linda-lian-on-replacing-the-sales-frankenstack)

Vendor-authored or competitor-authored findings (not independent):

- (negative, low, 2026-11-05) Contact-level tracking imprecise; onboarding plays hard (quoted reviews on competitor page) [factors.ai](https://www.factors.ai/blog/common-room-reviews)
- (negative, medium, 2026-10-27) ZoomInfo blog: add-ons, inherited data gaps, limited workflow flexibility (vendor-authored) [pipeline.zoominfo.com](https://pipeline.zoominfo.com/sales/common-room-vs-clay)
- (negative, low, 2026-04-09) Steeper setup and signal calibration; limited attribution reporting (competitor-authored) [syncgtm.com](https://syncgtm.com/blog/common-room-review)
- (negative, low, 2026-02-15) Steep onboarding; signal platform not execution platform (competitor-authored) [marketbetter.ai](https://marketbetter.ai/blog/common-room-review-2026/)
- (negative, low, undated) Weaker on traditional B2B contact data than UserGems/ZoomInfo (competitor-authored) [getboomerang.ai](https://www.getboomerang.ai/glossaries/common-room-alternatives-the-honest-take-on-ai-sales-copilots-and-whats-missing)
- (neutral, high, 2026-07-02) Zoom deal announced: Common Room to be folded into Revenue Accelerator [zoom.com](https://www.zoom.com/en/blog/zoom-to-acquire-common-room/)
- (neutral, low, 2026-09) Product focus shifted toward pipeline generation (competitor-authored) [octolens.com](https://octolens.com/common-room-alternatives)
- (neutral, medium, 2026-10-25) Competitor view of Zoom deal: roadmap tends to follow the acquirer (vendor-authored) [salesmotion.io](https://salesmotion.io/blog/zoom-acquires-common-room)
- (neutral, medium, 2026-09) Common Room drifting from community platform to AI GTM suite [octolens.com](https://octolens.com/common-room-alternatives)
- (neutral, medium, 2026-07-21) Zoom precedent: Workvivo stayed standalone, Solvvy was folded in (vendor-authored) [draft.dev](https://draft.dev/learn/zoom-acquires-common-room)
- (negative, medium, 2026-09) Octolens: Reddit users call it 'way too expensive for most teams' (vendor-authored) [octolens.com](https://octolens.com/common-room-alternatives)
- (negative, low, undated) Starter about $20,400/yr plus hidden costs (Landbase, vendor-authored) [landbase.com](https://www.landbase.com/blog/commonroom-pricing)
- (negative, medium, 2026-10-10) Metering and contact growth drive upgrades (competitor-authored) [salesmotion.io](https://salesmotion.io/blog/common-room-pricing)
- (neutral, medium, 2026-02) Vendr: median about $25K/year, renewal-uplift claims [vendr.com](https://www.vendr.com/marketplace/common-room)
- (negative, low, undated) Contact data gap versus ZoomInfo (quoted G2 review on competitor page) [prospeo.io](https://prospeo.io/s/common-room-pricing-reviews-pros-and-cons)

### B3. How long customers have used Common Room

- **Confirmed adoption date** (a source states when they started): 4. **Confirmed usage by a date** (they were using it by then; the start may be earlier): 19. **Indirect or undated evidence only:** 14. **Unknown:** 0.
- Most dated evidence is Common Room's own pages, so it is self-reported. Only a handful of customers have a dated source Common Room does not own. An undated page cannot establish tenure and is not used. Employee start dates, founding dates and funding rounds are never used.
- The brief's thresholds (under 1.5 years: more switching friction; over 2 years: more likely to evaluate alternatives) are **hypotheses worth testing, not proven indicators**. Where the latest dated evidence is more than 18 months old the category is flagged as not re-confirmed.

| Company | Classification | Stated adoption | Earliest usage shown | Latest usage shown | Category (hypothesis) | Confidence | Sources | Best source |
|---|---|---|---|---|---|---|---|---|
| Airbyte | Confirmed usage by date | - | 2026-05 | 2026-05 | Unknown | medium | includes a non-Common-Room source | [gtmengineerschool.substack.com](https://gtmengineerschool.substack.com/p/s2e5-foundations-before-automation) |
| Anyscale | Confirmed adoption date | 2025-Q1 | 2025-Q1 | 2025-Q1 | 1.5 to 2 years | medium | Common Room only | [commonroom.io](https://www.commonroom.io/customers/anyscale-stack-ranked-prospects-double-pipeline/) |
| Apollo GraphQL | Confirmed usage by date | - | 2024-11-05 | 2024-11-05 | Above 2 years | medium | Common Room only | [commonroom.io](https://commonroom.io/blog/coss-leaders-open-source-signals) |
| Asana | Confirmed usage by date | - | 2022-09-27 | 2022-09-27 | Above 2 years | medium | Common Room only | [commonroom.io](https://www.commonroom.io/blog/asana-data-driven-approach-to-measuring-community-impact/) |
| Atlan | Confirmed usage by date | - | 2026-06-23 | 2026-06-23 | Unknown | medium | Common Room only | [commonroom.io](https://www.commonroom.io/customers/atlan/) |
| Atlassian | Confirmed usage by date | - | 2023-03 | 2023-04-17 | Above 2 years | low | includes a non-Common-Room source | [research.contrary.com](https://research.contrary.com/company/common-room) |
| ClickHouse | Confirmed usage by date | - | 2023-07-07 | 2023-07-07 | Above 2 years | medium | Common Room only | [commonroom.io](https://commonroom.io/blog/how-clickhouse-powers-community-and-business-performance-using-common-room) |
| dbt Labs | Confirmed usage by date | - | 2022-08-23 | 2023-10-17 | Above 2 years | medium | includes a non-Common-Room source | [pocus.com](https://www.pocus.com/blog/real-gtm-advice-recap-community-building) |
| Grafana Labs | Confirmed usage by date | - | 2023-10-14 | 2023-10-14 | Above 2 years | high | includes a non-Common-Room source | [grafana.com](https://grafana.com/blog/2023/10/13/an-inside-look-at-the-grafana-open-source-community-and-whats-next/) |
| Grammarly | Confirmed usage by date | - | 2026-08 | 2026-08 | Unknown | medium | includes a non-Common-Room source | [jobs.generalcatalyst.com](https://jobs.generalcatalyst.com/companies/grammarly/jobs/89922849-community-manager) |
| Imply | Confirmed usage by date | - | 2021-10-11 | 2021-10-11 | Above 2 years | medium | includes a non-Common-Room source | [aws.amazon.com](https://aws.amazon.com/blogs/startups/building-community-with-common-room-and-aws) |
| Incident.io | Confirmed adoption date | 2025-02 | 2025-02 | 2025-02 | 1.5 to 2 years | medium | Common Room only | [commonroom.io](https://www.commonroom.io/customers/incident-boost-pipegen-performance/) |
| Jasper | Confirmed adoption date | 2024-12 | 2024-12 | 2024-12 | 1.5 to 2 years | medium | Common Room only | [commonroom.io](https://www.commonroom.io/customers/jasper/) |
| Notion | Confirmed usage by date | - | 2023-05-30 | 2023-05-30 | Above 2 years | medium | Common Room only | [commonroom.io](https://www.commonroom.io/blog/how-notion-builds-a-world-class-and-world-spanning-community/) |
| Pulumi | Confirmed usage by date | - | 2024-11-05 | 2024-11-05 | Above 2 years | medium | Common Room only | [commonroom.io](https://commonroom.io/blog/coss-leaders-open-source-signals) |
| Replit | Confirmed usage by date | - | 2023-09-19 | 2023-09-19 | Above 2 years | medium | Common Room only | [commonroom.io](https://www.commonroom.io/blog/how-dev-first-companies-streamline-community-operations-to-save-time-and-stay-proactive) |
| Semgrep | Confirmed usage by date | - | 2024-08 to 2024-10 | 2024-08 to 2024-10 | Above 2 years | medium | Common Room only | [commonroom.io](https://www.commonroom.io/customers/semgrep-warm-outbound-grow-pipeline/) |
| Superhuman | Confirmed usage by date | - | 2026-08 | 2026-08 | Unknown | medium | includes a non-Common-Room source | [jobs.generalcatalyst.com](https://jobs.generalcatalyst.com/companies/grammarly/jobs/89922849-community-manager) |
| Temporal | Confirmed usage by date | - | 2022-03-28 | 2023-01-05 | Above 2 years | medium | Common Room only | [commonroom.io](https://www.commonroom.io/blog/common-room-helps-temporal-deepen-relationships/) |
| Weaviate | Confirmed usage by date | - | 2025-01-15 | 2025-01-15 | 1.5 to 2 years | medium | includes a non-Common-Room source | [about.scarf.sh](https://about.scarf.sh/post/how-weaviate-leverages-open-source-usage-data-to-drive-revops/) |
| Webflow | Confirmed usage by date | - | 2022-04-14 | 2023-03 | Above 2 years | high | includes a non-Common-Room source | [commonroom.io](https://www.commonroom.io/blog/intro-to-cr-and-best-practices-with-webflow) |
| Workvivo | Confirmed adoption date | 2025-02 | 2025-02 | 2025-02 | 1.5 to 2 years | high | Common Room only | [commonroom.io](https://www.commonroom.io/customers/workvivo-systematized-success-increase-meetings-booked/) |
| Zapier | Confirmed usage by date | - | 2024-06 | 2024-06 | Above 2 years | medium | Common Room only | [commonroom.io](https://www.commonroom.io/customers/zapier-unified-buying-signals-increase-meetings-booked/) |

### B4. Changes at the customers themselves (organisational context)

These are about the companies, not about Common Room. They are background that could prompt a tool review; none is evidence that a company is unhappy with Common Room.

| Company | What the source reports | Date | Confidence | Source |
|---|---|---|---|---|
| Notion | Notion announced Lena Waters as Chief Marketing Officer (Japanese blog: NotionのChief Marketing Officerに、Lena Watersが就任しました). Published 2025-04-07; an older leadership change that may still shape tooling choices. | 2025-04-07 | medium | [notion.com](https://www.notion.com/ja/blog/welcome-lena-waters-notions-new-chief-marketing-officer) |
| Replit | Replit cut about 30 staff in May 2024 amid AI pivot (older, predates 2026). Verbatim: 'The layoffs come as Replit aggressively pivots towards artificial intelligence to power its coding tools.' Departments not stated. | 2024-05-16 | medium | [venturebeat.com](https://venturebeat.com/ai/replit-cuts-staff-by-30-amid-aggressive-ai-push-in-software-development) |
| Workvivo | Workvivo marketing operations roles are advertised under Zoom ("Marketing Operations Manager - Workvivo @ Zoom"). Zoom's blog (2 Jul 2026) says Zoom "has entered into a definitive agreement to acquire Common Room,". The Zoom page... | 2026-07-02 | medium | [zoom.com](https://www.zoom.com/en/blog/zoom-to-acquire-common-room/) |
| Atlan | Atlan about page reports a $105M Series C led by GIC and Meritech, total funding over $200M, and a Context Engineering Studio and Context Lakehouse launch. | unknown | medium | [atlan.com](https://atlan.com/about/) |
| Atlan | Crowd-sourced Teamblind layoff tracker page shows an Atlan layoff dated Jun 26, 2026: "30 laid off", 4.8%. Crowd-sourced, not a company statement. | 2026-06-26 | medium | [teamblind.com](https://www.teamblind.com/layoffs/company/atlan) |
| Anyscale | Nscale Global Holdings Ltd. announced on 2026-07-30 an agreement to acquire Anyscale Inc.; terms not disclosed by the companies (Bloomberg reported $1.65 billion via a source). | 2026-07-30 | medium | [siliconangle.com](https://siliconangle.com/2026/07/30/nscale-buys-ai-infrastructure-optimization-startup-anyscale/) |
| Asana | Asana announced Kevin Knieriem as Chief Revenue Officer (Feb 2026) to strengthen go-to-market leadership; new GTM leadership often reviews growth tooling. Verbatim: 'strengthening our go-to-market leadership is critical to this... | 2026-02-11 | medium | [asana.com](https://asana.com/inside-asana/welcoming-kevin-knieriem-cro) |
| Webflow | On 2026-05-27 CEO Linda Tong announced a restructuring and layoffs as Webflow repositions as an agentic web marketing platform; one outlet estimates about 140 positions (~8% of staff), which Webflow did not disclose. | 2026-05-27 | medium | [webhosting.today](https://webhosting.today/2026/06/01/wix-cut-1000-jobs-webflow-cut-140-the-website-builder-market-is-splitting/) |
| Webflow | Webflow CEO announced a restructuring and layoffs on May 27, 2026, reportedly about 140 positions (roughly 8% of staff); the CEO said Webflow's marketing team would be an early proof point for an AI-augmented marketing... | 2026-06-01 | medium | [webhosting.today](https://webhosting.today/2026/06/01/wix-cut-1000-jobs-webflow-cut-140-the-website-builder-market-is-splitting/) |
| Webflow | Webflow restructured in late May 2026 and cut about 140 positions (approx 8%, estimated, not disclosed by company), repositioning as agentic web marketing platform. Verbatim: 'Webflow cut approximately 140 positions (estimated at... | 2026-06-01 | medium | [webhosting.today](https://webhosting.today/2026/06/01/wix-cut-1000-jobs-webflow-cut-140-the-website-builder-market-is-splitting/) |
| dbt Labs | Fivetran and dbt Labs completed an all-stock merger (reported 2026-06-05, originally announced October 2025); initially operating as Fivetran + dbt Labs with George Fraser as CEO and Tristan Handy as President. | 2026-06-05 | medium | [pulse2.com](https://pulse2.com/fivetran-and-dbt-labs-complete-merger-to-build-trusted-ai-data-infrastructure/) |
| dbt Labs | Fivetran announced completion of its merger with dbt Labs on June 1, 2026; George Fraser stays CEO and Tristan Handy becomes President. | 2026-06-01 | medium | [getdbt.com](https://www.getdbt.com/blog/fivetran-dbt-labs-complete-merger-to-create-the-data-infrastructure-for-trusted-ai-agents) |
| dbt Labs | Merger with Fivetran completed 2026-06-01; combined company Fivetran + dbt Labs, George Fraser CEO, Tristan Handy President. Tool consolidation likely; no marketing layoffs found. Verbatim: 'today announced the completion of its... | 2026-06-01 | high | [getdbt.com](https://www.getdbt.com/blog/fivetran-dbt-labs-complete-merger-to-create-the-data-infrastructure-for-trusted-ai-agents) |
| Superhuman | Grammarly about page says the company became Superhuman in October 2025 after acquiring Coda and Superhuman Mail. | 2025-10 | medium | [grammarly.com](https://www.grammarly.com/about) |
| Superhuman | Grammarly became Superhuman (rebrand reported 29 Oct 2025). Same organisation as the Grammarly entry. | 2025-10-29 | high | [engadget.com](https://www.engadget.com/ai/grammarly-has-rebranded-to-superhuman-151001417.html) |
| Temporal | Temporal announced a $550M Series E at a $12.55B valuation (2026-09-14); heavy funding implies budget for GTM tooling. Verbatim: 'today announced a $550M Series E raise at a valuation of $12.55B.' (An Oso acquisition seen in... | 2026-09-14 | high | [temporal.io](https://temporal.io/news/temporal-raises-550m-at-a-12-55b-valuation) |
| Incident.io | incident.io raised a $62M Series B in April 2025 led by Insight Partners, with plans to grow the sales team. | 2025-04-10 | medium | [insightpartners.com](https://www.insightpartners.com/ideas/incident-io-raises-62m-to-build-ai-agents-that-resolve-incidents-with-you/) |
| Semgrep | Semgrep about page reports a $100M Series D led by Menlo Ventures. | unknown | medium | [semgrep.dev](https://semgrep.dev/about) |
| CelerData | CelerData rebranded as PhoenixAI (about May 2026), raised an $80M B round, new President Jan 2026; repositioned to AI-agent database. Verbatim: 'PhoenixAI rebranded from CelerData last month.' | 2026-06-15 | high | [blocksandfiles.com](https://www.blocksandfiles.com/ai-ml/2026/06/15/phoenixai-leaves-legacy-analytics-ashes-behind-to-build-ai-agent-database/5255402) |
| Grammarly | Grammarly's about page says it acquired Coda and Superhuman Mail in 2025 and became Superhuman in October 2025. | 2025-10 | medium | [grammarly.com](https://www.grammarly.com/about) |
| Grammarly | Grammarly rebranded the company as Superhuman (Engadget, 29 Oct 2025: "It follows Grammarly's acquisition of Superhuman Mail earlier this year"). Grammarly and Superhuman are one group, so both customer entries relate to one... | 2025-10-29 | high | [engadget.com](https://www.engadget.com/ai/grammarly-has-rebranded-to-superhuman-151001417.html) |
| Atlassian | Atlassian CEO memo: 'I have made the incredibly difficult decision to reduce the size of our team by ~10% (or ~1,600 employees).' Post does not mention marketing or community. | 2026-03-11 | high | [atlassian.com](https://www.atlassian.com/blog/announcements/atlassian-team-update-march-2026/amp) |
| Apollo GraphQL | Apollo's blog (July 17 2025) says Matt DeBergalis is stepping into the CEO role and co-founder Geoff Schmidt moves to a technology-focused role. | 2025-07-17 | medium | [apollographql.com](https://www.apollographql.com/blog/im-apollos-new-ceo) |
| Vercel | Vercel blog: "Today, we're welcoming Keith Messick as our first Chief Marketing Officer"; he comes from Redis. No mention of Common Room. | 2025-06-23 | medium | [vercel.com](https://vercel.com/blog/keith-messick-joins-vercel-as-cmo) |
| SUSE | SUSE is cutting about 10% of its workforce: 'SUSE, the German Linux company founded in 1992, is cutting about 10% of its workforce.' Roles not specified. | 2026-11-02 | medium | [thenextweb.com](https://thenextweb.com/news/suse-job-cuts-10-percent-ai-automation) |
| GitLab | GitLab restructuring (May 2026): 'We're flattening our organization because eight layers is too deep for a company our size' and plan to cut countries by up to 30 percent. No marketing-specific detail read. | 2026-05-12 | medium | [theregister.com](https://www.theregister.com/devops/2026/05/12/gitlab-promises-a-different-kind-of-layoff-as-biz-pivots-toward-ai/5238422) |
| Census | Fivetran announced it signed an agreement to acquire Census on 2025-05-01; Census brand to be integrated into Fivetran; getcensus.com now redirects to fivetran.com. | 2025-05-01 | medium | [techcrunch.com](https://techcrunch.com/2025/05/01/fivetran-acquires-census-to-become-end-to-end-data-movement-platform/) |
| Census | Fivetran announced on 1 May 2025 an agreement to acquire Census ("Fivetran, the global leader in data movement, today announced that it has signed an agreement to acquire Census"). Census marketing tooling may have been... | 2025-05-01 | high | [fivetran.com](https://www.fivetran.com/press/fivetran-signs-agreement-to-acquire-census-delivering-the-first-end-to-end-data-movement-platform-for-the-ai-era) |

Lower-confidence items are in the database and on each company's profile.

**If Common Room keeps investing in its existing customers:** no evidence either way was found. This scenario can only be tested in interviews.

## Key question C: why choose Reo.Dev?

### C1. What the public record supports (Common Room vs Reo.Dev)

| Dimension | Common Room | Reo.Dev | Kind, confidence | Sources |
|---|---|---|---|---|
| Product capabilities | Sells 'Revenue OS' (commonroom.io home page, read Nov 2026): person-level buyer data 'context layer' unifying CRM, product, marketing and engagement signals; Person360, enrichment, Prospector, AI scoring, buying-committee mapping, RoomieAI research, MCP and CL | Home page: 'Technical GTM Mesh'. Pillars: Accounts, People (claims 100M+ technical profiles), Signals (claims 50+ sources: GitHub, Docker pulls, npm/Python installs, docs, Stack Overflow, Reddit, Slac | fact, high | [CR](https://www.commonroom.io) [Reo](https://www.reo.dev) |
| Feature differences | Broader GTM suite across identity, outreach, coaching and forecasting (the last three via the Zoom bundle); governance features (role permissions, territories, audit trails); signals include product usage, web, GitHub and community activity. | Narrower and deeper on technical/developer intent: open-source and package-registry signals, self-hosted deployment signals, technographics, a documented 'Agent Intent' gateway capturing intent from A | ai interpretation, medium | [CR](https://www.commonroom.io) [Reo](https://www.reo.dev) |
| Customer base and segments | Customers page lists enterprise (Atlassian, Okta, Amazon, Autodesk, HubSpot, Snowflake, Databricks), startups/scaleups (Replit, Vercel, Supabase, Temporal, Semgrep) and community-led orgs (Webflow, dbt Labs, Grafana Labs). Total customer count not stated on th | Logos grouped as AI infrastructure (Nvidia, CoreWeave, LangChain, ElevenLabs), DevTools (Temporal, CircleCI), data infrastructure (ClickHouse, Couchbase), security (Chainguard, Corelight). Pulse2 cove | fact, medium | [CR](https://www.commonroom.io/customers/) [Reo](https://pulse2.com/reo-dev-raises-11-3-million-series-a-to-expand-ai-native-go-to-market-platform/) |
| Company size and geographic presence | Seattle-based (GeekWire/Zoom deal coverage). Founded 2020 by four co-founders; CEO Linda Lian. Funding reported at about $52M total (GeekWire 2021/2022). Current headcount: no source read states it (GeekWire 2021 said under 20 at launch, now outdated). Acquire | Series A of $11.3M led by Elevation Capital (July 2026), total about $15.3M (Pulse2). Search summaries disagree on HQ (San Francisco and/or Bengaluru) and headcount (about 75 to 92, from aggregator li | ai interpretation, low | [CR](https://www.geekwire.com/2022/fueled-by-52m-in-funding-common-room-unveils-intelligent-community-growth-platform/) [Reo](https://pulse2.com/reo-dev-raises-11-3-million-series-a-to-expand-ai-native-go-to-market-platform/) |
| Primary buyer personas and end users | Site names AEs, SDRs, demand gen, RevOps and ABM teams; customers page quotes SDR leaders, RevOps, marketing ops, community/DevRel and customer success. | Site names sales development, sales, marketing and RevOps; motions DevTool ABM, developer PLG and open source. | fact, high | [CR](https://www.commonroom.io/customers/) [Reo](https://www.reo.dev) |
| Industry focus and use cases | Horizontal B2B with strong developer-tool, data, AI, security and productivity software logos. Use cases: prioritising accounts using buying signals, finding economic buyers, deduplicating account data, consolidating GTM tools. | Focused on companies selling software and infrastructure to engineering teams. Use cases: pipeline from developer activity, ready-to-buy accounts, tracking developer evaluation, revealing account test | fact, high | [CR](https://www.commonroom.io/customers/) [Reo](https://www.reo.dev) |
| Pricing and packaging | Pricing page: Essential $2,500/month billed annually (5 seats, up to 100k contacts); Advanced and Enterprise custom, request a demo; add-ons (DataAgent, extra Prospector credits, product signal integration) unpriced. G2 listing is said to show a starting price | Unknown | fact, high | [CR](https://www.commonroom.io/pricing/) |
| Customer reviews and ratings | G2 about 4.5/5, with 106 to 115 reviews depending on snapshot (search results; G2 pages blocked direct fetch, so counts are unverified). TrustRadius 7.3/10 from 8 reviews (search summary). No Capterra listing found. [Not checked on the live page: verify before | G2 4.9/5 from 73 reviews (search summary, G2 blocked direct fetch). TrustRadius 10/10 from 1 review; very small samples elsewhere. No Capterra listing found. | ai interpretation, low | [CR](https://www.g2.com/products/common-room/reviews) [Reo](https://www.g2.com/products/reo-dev-reo-dev/reviews) |
| Recurring complaints | Per G2 review pages as summarised by search: steep learning curve (segmentation/filtering), CRM and integration setup friction (HubSpot noted by rfp.wiki), data accuracy and export issues, limited customisation in reporting and workflows. TrustRadius reviewers | Per G2 summary via search: missing integrations (6 reviews), setup difficulty, some usability and filtering issues. Few reviews overall. | ai interpretation, low | [CR](https://g2.com/products/common-room/reviews?page=3) [Reo](https://www.g2.com/products/reo-dev-reo-dev/reviews) |
| Analyst coverage (Gartner, IDC and others) | No Gartner, IDC or Forrester recognition found in searches. G2 category listing only (Lead Intelligence). Gartner Peer Insights not reached. [Not checked on the live page: verify before citing.] | No Gartner, IDC or Forrester mention found in searches. | ai interpretation, low |  |
| Positioning and differentiation | Positions as the person-level 'context layer' and Revenue OS to replace 8-10+ point tools, now strengthened by the announced Zoom acquisition (Revenue Accelerator). Reading: horizontal, enterprise-leaning, all-in-one. | Positions as built for technical buyers, saying general intent tools were 'never designed to find technical buyers'. Pulse2 says it competes with Common Room and Warmly. Reading: specialist vertical c | ai interpretation, medium | [CR](https://www.commonroom.io) [Reo](https://www.reo.dev) |

**Caveats:** review ratings and complaint themes for both products come from search summaries of pages that could not be read, so they are marked low confidence. Reo.Dev's pricing is unknown (its pricing page returned 404). Neither product has analyst coverage that we could find. Reo.Dev's own statements about its capabilities are **vendor claims**; we have not verified them.

### C2. What can be said credibly, and what should not be said

**Safe to state as fact (each has a named source):** Common Room's published entry price; that Zoom announced a definitive agreement to acquire Common Room; that Common Room by Zoom is described as still sold standalone (as of September 2026, per UC Today); public facts about Reo.Dev's funding.

**Do not state, because they are unverified:** that the acquisition closed on 17 July 2026; that any named customer is leaving or unhappy; that Common Room's roadmap, pricing or support will change; that Zoom will fold or end the product; Reo.Dev review ratings (search-summary only); any claim that Reo.Dev is cheaper or better.

### C3. Proof points, demos, comparisons and incentives

**Not researched yet.** What would make a customer try another tool is a primary-research question. The interview guide and the survey ask it open-ended (pilot on their own data, migration help, proof from similar companies, clear pricing, fit with their CRM, security review) without suggesting an answer.

## Key question D: how to reach and convert?

- **People identified at confirmed customers: 76.** Marketing operations (priority 1): 9; growth and demand generation (priority 2): 12; adjacent roles (priority 3): 8; not target roles: 29; deprioritised (executives, engineers, developer advocates): 18.
- **Companies with a marketing operations or growth contact:** 14 of 35. 21 still need contact discovery.
- **Where the people came from:** Common Room's quotes page and case studies (a vendor-chosen sample that skews to sales-development and community roles), the earlier outreach board, and a third-party org-chart site for some marketing-operations and demand-generation roles. **No contact has a verified LinkedIn URL**; employment and involvement need confirming before outreach. Working at a customer does not mean a person uses Common Room.
- **Outreach so far (from the sending mailbox, checked 12 November 2026):** 32 emails were sent on 10 November to developer-relations, community and growth people; 3 bounced (invalid addresses), 1 returned an out-of-office reply, and no person has replied. No survey response has been received from them. These emails used the developer-team wording; the new marketing operations and growth survey and interview guide have not been used with anyone yet.
- **Channels:** which channels to prioritise is **not established** by secondary research. The only observation is that customers and prospects discuss Common Room in practitioner communities (for example a Clay community thread in May 2026 and a Hacker News thread in 2023), which suggests communities and peer channels matter, but this is one example each, not a finding.

## Key question E: how to turn it into revenue?

### E1. Facts available

- **Common Room list price (fact, high confidence, vendor's own page):** Pricing page: Essential $2,500/month billed annually (5 seats, up to 100k contacts); Advanced and Enterprise custom, request a demo; add-ons (DataAgent, extra Prospector credits, product signal integration) unpriced. G2 listing is said to show a starting price of $12,000/year (search summary, not read directly). [commonroom.io](https://www.commonroom.io/pricing/)
- **Vendor-side estimate (medium confidence, 2026-02):** Vendr marketplace page (Vendr sells negotiation tooling, so self-interested; last updated Feb 2026): 'Median buyer pays $25,000 per year', based on 81 purchases, range about $9.9K-$80K; advises engaging '90-120 days before expiration' and introducing competing alternatives. Page is inconsistent on renewal increases (5-15% in one section, 10-20% in FAQ). [vendr.com](https://www.vendr.com/marketplace/common-room) (a procurement vendor's figures; not independent, and its renewal-uplift ranges conflict).
- **Timing:** the brief identifies a January to February renewal window. We have **no customer-confirmed renewal dates**, so this is an assumption to test, not a finding.

### E2. Not available from secondary research

Daily and weekly activity plans, which accounts to contact first, KPIs per funnel stage, assets to produce, and outcome scenarios all depend on what interviews reveal about buying behaviour and switching barriers. The ranking in A4 and the contact list in D are the starting inputs for sequencing, not a plan.

## Coverage of the six workstreams

| Workstream | What this research supports | What is missing |
|---|---|---|
| 1. Market and competitive intelligence | Acquisition facts with sources (B1); product-level independent findings (B2); a sourced Common Room vs Reo.Dev comparison (C1); changes at customers (B4). | Optimistic, neutral and adverse scenarios; positioning by segment; confirmed switching triggers and barriers (needs interviews); analyst views. |
| 2. Account intelligence and prioritisation | Confirmed customer list with evidence and dates; a transparent six-dimension ranking (A4); contacts by role (D). | A validated switching-propensity model; reliable size for every account; total opportunity estimate; contacts for most accounts. |
| 3. Positioning, messaging and offers | Which claims are safe and which are not (C2). | Messaging pillars, objections, proof points, demos and offers (primary research). |
| 4. Integrated multichannel campaign | Early observations on where practitioners talk (D). | Channel ranking, sequences, scripts, ad copy, landing pages, nurture (not secondary research). |
| 5. Campaign execution plan | Nothing yet beyond the ranking and contact discovery status. | Day-by-day and week-by-week plan, owners, budgets, contingencies. |
| 6. Measurement and revenue modelling | Common Room list price; outreach funnel counts so far (D). | Conversion, acquisition cost and revenue assumptions; dashboard specification; experiment plan. |

## Appendix A: confirmed customers

| Company | Status | Last confirmed usage | Non-Common-Room source | Size | Industry | Tenure category | Switching evidence | Category | Mkt-ops/growth contacts |
|---|---|---|---|---|---|---|---|---|---|
| Airbyte | current customer | 2026-05 | yes | unknown | Data integration / data infrastructure software | Unknown | Hypothesis only | High-value research account | 2 |
| Amsive | historical customer | unknown | Common Room only | unknown | non software | Unknown | Hypothesis only | Insufficient evidence | 0 |
| Anyscale | historical customer | 2025-02 | Common Room only | unknown | AI / distributed computing software | 1.5 to 2 years | Hypothesis only | Useful customer to interview | 1 |
| Apollo GraphQL | historical customer | 2024-11 | Common Room only | unknown | unknown | Above 2 years | Hypothesis only | Useful customer to interview | 0 |
| Asana | historical customer | 2022-09 | yes | unknown | Work management software | Above 2 years | Hypothesis only | Useful customer to interview | 1 |
| Atlan | current customer | 2026-06 | Common Room only | unknown | data or ai platform | Unknown | Hypothesis only | High-value research account | 0 |
| Atlassian | historical customer | 2023-04 | yes | unknown | unknown | Above 2 years | Hypothesis only | Useful customer to interview | 2 |
| CelerData | historical customer | unknown | Common Room only | unknown | Analytics database / data infrastructure software | Unknown | Hypothesis only | Insufficient evidence | 0 |
| Census | historical customer | unknown | Common Room only | unknown | unknown | Unknown | Hypothesis only | Insufficient evidence | 0 |
| ClickHouse | historical customer | 2023-07 | Common Room only | unknown | open source company | Above 2 years | No evidence yet | High-value research account | 0 |
| dbt Labs | historical customer | 2023-10 | yes | unknown | Data transformation / analytics engineering software | Above 2 years | Hypothesis only | Useful customer to interview | 0 |
| Docker | historical customer | unknown | Common Room only | hundreds of people | devtool | Unknown | Hypothesis only | Useful customer to interview | 0 |
| GitLab | historical customer | unknown | yes | unknown | devtool | Unknown | Hypothesis only | Useful customer to interview | 2 |
| Grafana Labs | historical customer | 2023-10 | yes | unknown | open source company | Above 2 years | No evidence yet | Useful customer to interview | 0 |
| Homebot | historical customer | unknown | Common Room only | unknown | Real estate and mortgage technology (homeownership engagement platform) | Unknown | Hypothesis only | Insufficient evidence | 0 |
| Imply | historical customer | 2021-10 | yes | unknown | saas other | Above 2 years | No evidence yet | Useful customer to interview | 0 |
| Incident.io | historical customer | 2025-02 | Common Room only | about 200 employees (Dealroom listing; other sources range 201-500) | devtool | 1.5 to 2 years | No evidence yet | High-value research account | 0 |
| Jasper | historical customer | 2024-12 | Common Room only | 195 (from structured data on the page, not visible text) | AI marketing software | 1.5 to 2 years | Hypothesis only | Useful customer to interview | 1 |
| Moov | historical customer | unknown | Common Room only | unknown | unknown | Unknown | No evidence yet | Useful customer to interview | 0 |
| Northflank | historical customer | unknown | Common Room only | unknown | Cloud infrastructure / developer platform | Unknown | No evidence yet | Useful customer to interview | 0 |
| Notion | historical customer | 2023-05 | yes | unknown | saas other | Above 2 years | Hypothesis only | Useful customer to interview | 0 |
| Pipe | historical customer | unknown | Common Room only | unknown | saas other | Unknown | Hypothesis only | Useful customer to interview | 1 |
| ProjectDiscovery | historical customer | unknown | Common Room only | unknown | Cybersecurity | Unknown | No evidence yet | Useful customer to interview | 0 |
| Pulumi | historical customer | 2024-11 | Common Room only | unknown | open source company | Above 2 years | No evidence yet | High-value research account | 1 |
| Replit | historical customer | 2023-09 | Common Room only | unknown | AI software development platform | Above 2 years | Hypothesis only | High-value research account | 0 |
| Semgrep (also Semgrep semgrep.com) | historical customer | 2024-08 | Common Room only | unknown | devtool | Above 2 years | Hypothesis only | Useful customer to interview | 2 |
| Supabase | historical customer | unknown | Common Room only | 350+ | open source company | Unknown | No evidence yet | High-value research account | 0 |
| Superhuman (also Grammarly grammarly.com) | current customer | 2026-08 | yes | 1,500+ teammates | saas other | Unknown | Hypothesis only | High-value research account | 2 |
| SUSE | historical customer | unknown | Common Room only | unknown | open source company | Unknown | Hypothesis only | Useful customer to interview | 0 |
| Temporal | historical customer | 2023-01 | Common Room only | 570 employees, after the team doubled over the past year | Software infrastructure / developer platform | Above 2 years | Hypothesis only | High-value research account | 0 |
| Vercel | historical customer | unknown | Common Room only | unknown | infrastructure or cloud | Unknown | Hypothesis only | Useful customer to interview | 2 |
| Weaviate | historical customer | 2025-01 | yes | 90+ employees; global remote-first startup | open source company | 1.5 to 2 years | No evidence yet | High-value research account | 0 |
| Webflow | historical customer | 2023-03 | yes | 800+ | Website building / web experience software | Above 2 years | Hypothesis only | High-value research account | 1 |
| Workvivo | historical customer | 2025-02 | Common Room only | about 300 employees worldwide, 150 in Ireland (reported 2024) | saas other | 1.5 to 2 years | Hypothesis only | High-value research account | 2 |
| Zapier | historical customer | 2024-06 | Common Room only | 800+ people across 38 countries | Workflow automation software | Above 2 years | Hypothesis only | High-value research account | 1 |

## Appendix B: review queue (not treated as customers)

**35 companies shown only as a logo on Common Room's customers page:** Airtable, Amazon, Amplitude, Anthropic, Arcade, Astronomer, Autodesk, Circle, ClickUp, Confluent, Couchbase, Cyera, Databricks, Elastic, Figma, Gremlin, HubSpot, Kustomer, Lenses, Material Security, Miro, MongoDB, Okta, Otter AI, Retool, ServiceTitan, Slack, Snowflake, Splunk, Squarespace, Statsig, Trengo, Twilio / Segment, Workato, ZenDesk. A logo alone is a claim by the vendor. Add a case study, a named testimonial or a second independent source on a company's profile to move it to confirmed. A further 34 entries are people's names quoted on the page, not companies.

## Appendix C: where the evidence comes from

Evidence records on confirmed customers (verification, tenure and signals): Common Room (self-reported) 173, other sources 117. Each record in the application carries its source URL; publication and retrieval dates are recorded where the source shows them.

## Next steps for primary research

1. Find marketing operations and growth contacts for the companies that have none, confirm employment and involvement, then send the new survey and interview request.
2. Use the interview guide for marketing operations and growth to test the hypotheses in B2 and the open questions in A3 and B1 without leading.
3. Add independent evidence for the logo-only companies you believe are customers, and for current use at the historical customers.
4. Export review-site evidence manually if you can access G2 or Capterra, and import it so product findings rest on more than one aggregator.
