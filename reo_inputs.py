"""What Reo.Dev's own team told us (received 2026-11-16, in answer to the mentors' clarifying questions).

This is a company describing its own market and its own sales results. It is useful and it is not independent evidence, so every item is stored as
'reported by Reo.Dev' with whether we have checked it against a public source. Nothing here is shown as fact until it is checked. Where a public source
disagrees or is silent, the item says so.
"""

RECEIVED = "2026-11-16"
SOURCE = "Reo.Dev team, written answers to the mentors' clarifying questions (not public, not independent)"

# status: verified = a public source we read agrees; partly = some of it agrees; unverified = only Reo.Dev says it; conflict = a source we read disagrees
ITEMS = [
    {"id": "plans", "topic": "What customers buy: plans and price", "status": "verified",
     "reported": "Three tiers (Essential, Advanced, Enterprise). Only Essential has a public price: $2,500 a month, billed annually, 5 seats, up to 100k contacts, with credits for the AI research agent (RoomieAI) and the Prospector tool.",
     "check": "Common Room's pricing page (read 16 Nov 2026) shows Essential $2,500/mo billed annually, 5 seats, up to 100k contacts, 5k RoomieAI research credits and 2.5k Prospector credits; Advanced 15 seats and up to 250k contacts; Enterprise 30 seats and up to 750k contacts; Advanced and Enterprise 'Custom'. The page does not say whether $2,500 is a monthly or annual-total figure, or the contract length.",
     "source": "https://www.commonroom.io/pricing/"},
    {"id": "tiers_dropped", "topic": "Cheaper Starter and Team tiers dropped earlier this year, so the entry price went up", "status": "partly",
     "reported": "Common Room dropped its Starter and Team tiers earlier this year.",
     "check": "The current pricing page lists no Starter or Team plan, which fits. It does not say when they ended or why, and it has no date. Not verified as 'earlier this year'. An archived copy of an older pricing page would settle it.",
     "source": "https://www.commonroom.io/pricing/"},
    {"id": "median_contract", "topic": "Median contract about $27K a year (Vendr)", "status": "unverified",
     "reported": "Vendr data puts the median contract at about $27K a year.",
     "check": "A Vendr figure is a vendor-side estimate from a procurement platform, not a Common Room statement. Not yet read by us on Vendr itself.", "source": ""},
    {"id": "acquisition_closed", "topic": "Zoom acquired Common Room in July 2026", "status": "conflict",
     "reported": "Zoom acquired Common Room in July 2026.",
     "check": "Zoom's own blog (2 July 2026) says it entered a definitive agreement to acquire Common Room. We have not found a source that says the deal has closed. Keep the wording 'announced a definitive agreement' until a source shows completion.",
     "source": "https://www.zoom.com/en/blog/"},
    {"id": "main_reason", "topic": "Main reason prospects bought: identifying who is behind website visits, community members and sign-ups", "status": "unverified",
     "reported": "In Reo.Dev's calls, de-anonymisation (working out which people and companies are behind website visits, community members and sign-ups) is usually the main reason people bought Common Room. One Series A prospect said they paid $12 to 16K mostly for this. Other uses: community signals from the company's own Slack, Discord and GitHub; contact enrichment and prospecting for SDRs; some keep it only for community marketing.",
     "check": "From Reo.Dev's sales conversations only. Our own research found sales prospecting and community uses in Common Room's case studies, and website visitor identification at one customer (Northflank). Not tested with customers.", "source": ""},
    {"id": "switching", "topic": "How easy it is to switch", "status": "unverified",
     "reported": "Low technical lock-in because the CRM is the system of record; switching means connecting data sources and re-pointing the CRM sync; Reo.Dev usually gets a customer live in days and can run in parallel before renewal. Real friction: annual contracts (displace only at renewal), workflows already built, and a champion who does not want to look like they chose badly. Many customers run both tools; several added Reo.Dev on top first and replaced Common Room at renewal.",
     "check": "Reo.Dev's own account of its sales motion. Not checked with customers. 'Live in days' and 'replaced at renewal' are Reo.Dev claims.", "source": ""},
    {"id": "switch_triggers", "topic": "What makes a switch more likely", "status": "unverified",
     "reported": "Low adoption (several prospects said Common Room was too complex for their account executives) and doubts after the acquisition announcement; some accounts are 'waiting for the dust to settle'.",
     "check": "Second-hand quotes from prospects to Reo.Dev. Our independent reviews also mention a steep learning curve (low confidence), so the adoption theme is consistent, not confirmed.", "source": ""},
    {"id": "custom_work", "topic": "How much custom building per client", "status": "unverified",
     "reported": "The core product is standard for every customer (same signal sources, scoring and CRM integrations). Custom work sits around it: Reo.Dev's in-house GTM engineers build reports, tools and workflows from Reo data, and paid third-party partners do deeper implementations.",
     "check": "Reo.Dev's description of its own delivery model. Matters for cost to serve and for what a 'standard' pitch can promise.", "source": ""},
    {"id": "outreach_to_date", "topic": "Reo.Dev's outreach to Common Room customers so far", "status": "unverified",
     "reported": "Two outbound email campaigns (August and September 2026) to known Common Room customers plus sales follow-ups. A 4-step sequence: (1) Common Room but built for the developer buying journey; (2) an offer to pull sample intel on their account; (3) a real signal from their data; (4) 'give us a fair shot at your renewal'.",
     "check": "Reo.Dev's own account. Consequence for us: some contacts may already have been emailed by Reo.Dev, so our student outreach must stand apart from it and must not look like another sales email.", "source": ""},
    {"id": "outreach_results", "topic": "Results of that outreach (about 27 accounts engaged, July to September)", "status": "unverified",
     "reported": "About 7 were unhappy with Common Room and open to Reo.Dev (reasons: poor adoption, weak GitHub enrichment, slow support); one became a closed-won deal. About 13 were neutral ('waiting until after the acquisition', 'not buying new tools right now', 'we'll use you alongside Common Room'). About 7 said no (Common Room working fine, or they built their own system).",
     "check": "Approximate counts from Reo.Dev's own tracking (7 + 13 + 7 = 27). We do not know which accounts they are, and we should not guess. Useful as a rough shape of the response, not as a rate. The second response says none of the replacement-campaign deals have closed (the closed-won deals are from earlier campaigns), which corrects the 'one closed-won' above.", "source": ""},
    {"id": "enrichment", "topic": "Head-to-head enrichment on a 35K-contact sample: 63% (Reo.Dev) vs 24% (Common Room)", "status": "unverified",
     "reported": "On a 35K-contact sample, Reo.Dev enriched 63% of profiles vs Common Room's 24%, with the biggest gap on GitHub, Slack and sign-up data.",
     "check": "A vendor's own test on a sample we have not seen. Superseded in part by the second response: it may be quoted subtly once the sample is verified; until then keep it out of prospect-facing text. The method, sample and date are still unknown.", "source": ""},
    {"id": "learned", "topic": "What Reo.Dev says it learned", "status": "unverified",
     "reported": "Switches come from adoption and data-quality pain, not feature checklists. Timing around the renewal date matters more than the message.",
     "check": "A hypothesis worth testing in the interviews: ask about adoption, data quality and the renewal date without suggesting them.", "source": ""},
]

# What changes in our own material because of this, so the effect is visible and checkable.
EFFECTS = [
    "Interview guide and survey now ask about identifying visitors and sign-ups, who actually uses the tool day to day (account executives), contract term and who signs, running two tools together, and whether another vendor has approached them. They do not mention Reo.Dev's claims, the acquisition or any vendor.",
    "New add-on question sets for sales development and for community and developer-relations people, because the teams found so far are mostly SDR and community.",
    "Hypotheses to test (not findings): identification is the main purchase reason; complexity for account executives; enrichment coverage on GitHub, Slack and sign-ups; switches follow renewals and many teams run two tools.",
    "The research notes file has a section for these answers, labelled as reported by Reo.Dev with what we have and have not checked, and its pricing section now carries the verified plan details.",
    "Our outreach: some contacts may already have had Reo.Dev emails. Student outreach stays separate: it says we are students, asks for 15 minutes, and does not pitch.",
]


RECEIVED_2 = "2026-11-22"
SOURCE_2 = "Reo.Dev team, second written response ('Reo.dev - Common Room Campaign Responses', PDF; not public, not independent)"

ITEMS_2 = [
    {"id": "r2_targets", "topic": "How Reo.Dev built its own target-account list", "status": "partly",
     "reported": "Two approaches. High-probability accounts: its AE/SDR team already has a relationship, earlier discovery calls showed they were evaluating or using Common Room, or Common Room's JavaScript was detected through Bloomberry and Reo.Dev's internal intelligence tool. Lower-probability accounts: developer-tool companies that fit its ICP and have an active community. It will see whether it can share the list.",
     "check": "Our own method matches the high-probability route: we treat a script detection on the company's own site as independent evidence. The list itself has not been received. Lower-probability accounts are exactly what this project does not rank as Common Room customers without evidence.", "source": ""},
    {"id": "r2_known", "topic": "Temporal, n8n and Couchbase are Reo.Dev customers now", "status": "unverified",
     "reported": "Temporal, n8n and Couchbase are known Common Room accounts and are all Reo.Dev customers now. Reo.Dev would need to verify whether they still hold active Common Room contracts and their renewal dates.",
     "check": "Consistent with all three appearing on Reo.Dev's own public pages. They are now marked existing Reo.Dev customers and removed from the acquisition tiers; contract status and renewal dates are unknown. They are customers of both, so useful as references once confirmed.", "source": ""},
    {"id": "r2_offer", "topic": "Switching offer", "status": "unverified",
     "reported": "A free period to ease the transition. Usual trial is 15 days; depending on the opportunity, up to six months of free access. Data imports through S3 and APIs; there is no native Common Room integration. No other standard incentives. A free transition period around the customer's existing Common Room contract can be discussed; the billing start date is worked out per opportunity.",
     "check": "Reo.Dev's own terms, not in writing. Quote them internally only. In anything a prospect sees, say 'a free trial and, depending on the situation, a transition period' until Reo.Dev approves exact wording.", "source": ""},
    {"id": "r2_enrich_def", "topic": "What counts as enriched", "status": "unverified",
     "reported": "A feature-specific metric, not one definition. Identity resolution: the person's LinkedIn profile, personal and business email addresses. Website visitor identification: the person, their organisation and basic contact information. Extra data requirements can be added as add-ons, especially for higher-value contracts.",
     "check": "Reo.Dev's own definitions. Any coverage percentage must name the feature it measures.", "source": ""},
    {"id": "r2_sample", "topic": "The 35K-contact sample", "status": "unverified",
     "reported": "Anonymous GitHub handles that were enriched. Activity signals include website sign-ups and GitHub stars and forks. Reo.Dev needs to verify who owned the original sample and the full source coverage; the information it has does not confirm whether Slack was included.",
     "check": "So the sample's ownership and coverage are still open. This weakens any claim about Slack or sign-up enrichment from it.", "source": ""},
    {"id": "r2_quote", "topic": "Can the 63% vs 24% enrichment result be quoted?", "status": "partly",
     "reported": "Yes, in outreach and campaign materials, but subtly: a direct attempt to undermine a competitor does not come across well. Position it around data quality and coverage, as supporting evidence and not as the whole pitch about Common Room's limitations.",
     "check": "This replaces the earlier 'do not use it'. Until the sample's ownership and coverage are verified (previous item), we keep it out of text a prospect sees and use it only as optional internal supporting evidence about data coverage.", "source": ""},
    {"id": "r2_perf", "topic": "August and September campaign performance", "status": "unverified",
     "reported": "Reo.Dev does not think these numbers can be shared for this problem statement; a more precise ask would help.",
     "check": "So there is no baseline reply or meeting rate from Reo.Dev. Our measurement view starts from zero and reports only what is recorded.", "source": ""},
    {"id": "r2_closed", "topic": "Closed-won deals", "status": "conflict",
     "reported": "None of the deals from the replacement-focused campaign have closed. The closed-won deals Reo.Dev has are from earlier campaigns. Sales cycles have historically been about 4 to 6 weeks, deal sizes are customised, and quarter-end discount offers have been used.",
     "check": "This corrects the earlier answer, which said one of the engaged accounts became a closed-won deal. There is no closed-won evidence for Common Room replacement yet, so nothing we write should imply a track record.", "source": ""},
    {"id": "r2_complaints", "topic": "Recurring complaints about Common Room (the other six unhappy accounts)", "status": "unverified",
     "reported": "Customer support quality; GitHub enrichment not meeting expectations; overall usage and value not justifying the cost. Reo.Dev would need account-level information to establish each account's blocker and whether it is only waiting for renewal.",
     "check": "Themes only, no named accounts, so these are market-level concerns, not verified negative signals about any account.", "source": ""},
    {"id": "r2_both", "topic": "Customers who use both tools", "status": "unverified",
     "reported": "Some companies use both Reo.Dev and Common Room for a period. Reo.Dev would need to check the number, how long they run both and which would act as references.",
     "check": "Supports the 'next to what you run' positioning. Count, duration and references are unknown.", "source": ""},
    {"id": "r2_cycle", "topic": "Sales cycle", "status": "unverified",
     "reported": "Depends on the type and size of the prospect. Enterprise is longer, startups faster. In some replacement opportunities there is a direct comparison of the data. Historically about 4 to 6 weeks. No separate benchmark for Common Room users.",
     "check": "An eight-week campaign fits one cycle at most for early starters. Timeline updated accordingly.", "source": ""},
    {"id": "r2_pricing", "topic": "Pricing and packaging", "status": "unverified",
     "reported": "Customised plans. The startup plan starts at $1,250 a month; larger contracts are customised by company, use cases and data needs. Reo.Dev should confirm the difference between the startup entry price and the roughly $30K starting contract referenced separately before comparing with Common Room's $27K median.",
     "check": "Do not compare Reo.Dev and Common Room prices in any message until that is confirmed.", "source": ""},
    {"id": "r2_lost", "topic": "Does price decide deals lost to Common Room?", "status": "unverified",
     "reported": "Generally no. More common reasons: developer data is not a priority for the prospect at that time, and certain workflows are easier to set up on Common Room (workflow flexibility came up in the VeloDB opportunity).",
     "check": "Gives two real objections: timing and workflow set-up. Both now appear in the objection handling.", "source": ""},
    {"id": "r2_capacity", "topic": "GTM engineering capacity and partners", "status": "unverified",
     "reported": "No fixed cap on accounts per GTM engineer; capacity depends on each account's complexity. Reo.Dev and its implementation partners are separate entities: Reo.Dev can connect customers with partners but does not pay partner implementation fees.",
     "check": "So capacity is an assumption to confirm per account; do not promise partner-funded implementation.", "source": ""},
    {"id": "r2_inhouse", "topic": "Accounts with in-house builds", "status": "unverified",
     "reported": "Not automatically excluded. Reo.Dev can include them and position against their existing setup on the quality and breadth of its enrichment and the value of several use cases together, not on individual data points.",
     "check": "An in-house build is not a reason to drop a Common Room customer from the tiers.", "source": ""},
]

EFFECTS_2 = [
    "Temporal, n8n and Couchbase are now marked as existing Reo.Dev customers (and known Common Room accounts): they leave the acquisition tiers and appear under Existing customers, flagged to verify the Common Room contract and renewal date.",
    "A Common Room script detected on a company's own site (Bloomberry) now counts as independent evidence worth 35 points, because that is how Reo.Dev finds its own high-probability accounts. Companies detected that way move up from the research queue.",
    "Reo.Dev's offer and terms (15-day trial, up to six months free depending on the opportunity, S3 and API imports, no native Common Room integration) are in the internal briefs, the execution page and the playbook; prospect-facing text stays general until Reo.Dev approves exact wording.",
    "Objection handling now covers the two real reasons deals were lost: developer data not being a priority yet, and some workflows being easier to set up on Common Room.",
    "The 63% vs 24% result may be used subtly as supporting evidence about data quality and coverage, never as an attack, and only after Reo.Dev verifies the sample's ownership and coverage. It stays out of prospect-facing text for now.",
    "No replacement-campaign deal has closed, and campaign performance cannot be shared, so the proof of work claims no track record and the measurement view starts from zero. Sales cycles of 4 to 6 weeks are reflected in the timeline.",
]


def by_status():
    out = {}
    for i in ITEMS:
        out.setdefault(i["status"], []).append(i)
    return out
