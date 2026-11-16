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
     "check": "Approximate counts from Reo.Dev's own tracking (7 + 13 + 7 = 27). We do not know which accounts they are, and we should not guess. Useful as a rough shape of the response, not as a rate.", "source": ""},
    {"id": "enrichment", "topic": "Head-to-head enrichment on a 35K-contact sample: 63% (Reo.Dev) vs 24% (Common Room)", "status": "unverified",
     "reported": "On a 35K-contact sample, Reo.Dev enriched 63% of profiles vs Common Room's 24%, with the biggest gap on GitHub, Slack and sign-up data.",
     "check": "A vendor's own test on a sample we have not seen. Do not use it in any competitive message. The method, sample and date are unknown.", "source": ""},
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


def by_status():
    out = {}
    for i in ITEMS:
        out.setdefault(i["status"], []).append(i)
    return out
