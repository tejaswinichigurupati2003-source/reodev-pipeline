"""Is this company already a Reo.Dev customer? The overlap rule for acquisition.

Reo.Dev's real customer list (about 200 companies) has not been shared with us yet, so verification is incomplete and the screens say so. Until it arrives:
  * a company that only appears as a LOGO or in a quote on Reo.Dev's own public site is a POTENTIAL overlap, never a verified one (a logo alone is not proof);
  * a company can be marked 'verified overlap' or 'existing Reo.Dev customer' only by a person who names the source (for example the customer list from Reo.Dev);
  * a company can be marked 'eligible' only by a person who checked it against the actual Reo.Dev list;
  * everything else is UNKNOWN, which may be researched and ranked, but may not be sent to until its customer status is verified.
Nothing is inferred from absence on a public page.
"""
import re

from ra_common import new_id, now, stem

PUBLIC_PAGES = {"home": "https://www.reo.dev/", "stories": "https://www.reo.dev/customer-stories", "wall": "https://www.reo.dev/wall-of-love"}
READ_ON = "2026-11-21"

# What Reo.Dev's own public pages (read 2026-11-21) show. Logo walls and quotes; none of these pages is dated. This is a list of names that appear, not a customer list.
PUBLIC_MENTIONS = {
    "home": ["Nvidia", "FlexAI", "CoreWeave", "n8n", "LangChain", "ElevenLabs", "CrewAI", "Mastra", "Temporal", "CircleCI", "WSO2", "Buildkite", "Unstructured", "Antithesis", "Unleash", "GrowthBook",
             "Couchbase", "Aerospike", "Ververica", "ClickHouse", "DataHub", "Vespa", "Memgraph", "Cube", "Corelight", "Promptfoo", "Portkey", "Nullify", "Filigran", "Aembit", "Tigera", "Ory"],
    "stories": ["Temporal", "LangChain", "Weights & Biases", "NVIDIA", "n8n", "Nullify", "Unstructured", "Bitrise", "Antithesis", "Akka", "Aerospike", "Gatling", "Memgraph", "ONA", "NodeSource", "Upspun",
                "Unleash", "Galileo", "Tetrate", "DataHub", "Filigran", "KrakenD", "Nx", "Deepset", "Appsmith", "Union AI", "Kubegrade", "Synadia", "Appwrite", "TrueFoundry", "Vespa", "GrowthBook",
                "Volt Active Data", "Netdata", "SigNoz", "Harper", "Saleor", "Kodem", "Fluree", "Chronicle Software"],
    "wall": ["Pinata", "Timeplus", "RavenDB", "Unstructured", "Ververica", "Aerospike", "Fluree", "Kodem", "Unleash", "Saleor", "AgentMail", "Chronicle Software", "Ory", "Kubegrade", "Memgraph", "NodeSource",
             "Paradime", "Appwrite", "HarperDB", "Flagsmith", "Deepset", "Filigran", "Temporal", "NVIDIA", "LangChain", "Antithesis", "Gatling", "Nx", "DataHub", "Upspun"],
}
# Pages with a full case study card (a stronger public signal than a logo, still not the customer list)
CASE_STUDIES = {"Unleash", "KrakenD", "TrueFoundry", "Bitrise", "DataHub", "Vespa", "GrowthBook", "Volt Active Data", "NodeSource", "Netdata", "SigNoz", "Harper", "Unstructured", "Memgraph", "Kubegrade", "Saleor",
                "Kodem", "Fluree", "Chronicle Software"}

STATUS = {
    "verified_overlap": "Verified overlap (customer of both)",
    "existing_reo": "Existing Reo.Dev customer",
    "potential": "Potential overlap (public mention, needs review)",
    "eligible": "Eligible prospect (checked against the Reo.Dev list)",
    "unknown": "Unknown (Reo.Dev customer list not available)",
}
EXCLUDED = ("verified_overlap", "existing_reo")
LABEL_EXCLUDED = "Already Acquired: not an acquisition target"


def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS ra_reo_customers (id TEXT PRIMARY KEY, account_key TEXT, status TEXT, source TEXT, note TEXT, entered_by TEXT, created_at TEXT, superseded INTEGER DEFAULT 0)")
    db.execute("CREATE INDEX IF NOT EXISTS ra_reo_cust_acct ON ra_reo_customers (account_key)")


def mark(db, account_key, status, source, note="", entered_by="manual"):
    """Record a person's finding about customer status. The source is required: 'verified' without a named source is refused."""
    init(db)
    if status not in STATUS or status == "unknown":
        raise ValueError("Unknown status")
    if not (source or "").strip():
        raise ValueError("Name the source (for example 'customer list received from Reo.Dev on <date>')")
    db.execute("UPDATE ra_reo_customers SET superseded = 1 WHERE account_key = ?", [account_key])
    db.execute("INSERT INTO ra_reo_customers (id, account_key, status, source, note, entered_by, created_at, superseded) VALUES (?,?,?,?,?,?,?,0)",
               [new_id(), account_key, status, source.strip()[:400], (note or "")[:400], entered_by, now()])


def manual(db):
    init(db)
    return {r["account_key"]: dict(r) for r in db.rows("SELECT * FROM ra_reo_customers WHERE superseded = 0")}


def public_hits(account):
    """Where Reo.Dev's own public pages mention this company, matched on the normalised name or domain stem. A name match is a lead to check, not a finding."""
    keys = {stem(account.get("name")), stem((account.get("domain") or "").split(".")[0])} - {""}
    hits = []
    for page, names in PUBLIC_MENTIONS.items():
        for n in names:
            if stem(n) in keys:
                hits.append((page, n, "case study card" if n in CASE_STUDIES and page == "stories" else "logo or quote"))
    return hits


def classify(account, manual_rows):
    """{'status', 'label', 'why', 'sources', 'excluded', 'sendable'} for one company."""
    m = manual_rows.get(account["key"])
    hits = public_hits(account)
    src = [PUBLIC_PAGES[p] for p, _, _ in hits]
    if m and m["status"] in STATUS:
        why = f"Marked by a person: {m['source']}" + (f" ({m['note']})" if m.get("note") else "")
        st = m["status"]
    elif hits:
        st = "potential"
        pages = sorted({p for p, _, _ in hits})
        why = (f"Named on Reo.Dev's own public pages ({', '.join(pages)}; read {READ_ON}) as {hits[0][2]}. A logo or quote alone is not proof of a customer relationship, "
               "so this goes to manual review and is not contacted.")
    else:
        st = "unknown"
        why = "Not on Reo.Dev's public pages we read, so no overlap is known. Reo.Dev's customer list is not available. This does not block research or toolkit drafting; before a real send a person records the overlap check."
    return {"status": st, "label": STATUS[st], "why": why, "sources": sorted(set(src)), "excluded": st in EXCLUDED, "review": st == "potential", "sendable": st == "eligible"}   # unknown never blocks research or drafting, only the actual send: a person must record the overlap check
