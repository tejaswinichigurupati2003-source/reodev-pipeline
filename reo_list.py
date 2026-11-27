"""Reo.Dev's official account list ('CR Accounts List - Mesa.xlsx', received 2026-11-27): the fixed universe of the campaign.

The file holds only domains: no names, no tiers, no note on which ones Reo.Dev knows use Common Room. So being on the list means 'Reo.Dev put it in the campaign',
not 'verified Common Room customer'. Reo.Dev has said its list mixes high-probability accounts (a relationship, a discovery call, or Common Room's script detected)
with lower-probability developer-tool companies that have a community, and it did not say which is which.

reo_list.csv keeps the domains exactly as received. ALIASES folds domains that are the same company, so each organisation counts once.
"""
import csv
from pathlib import Path

RECEIVED = "2026-11-27"
SOURCE = "Reo.Dev's official account list (CR Accounts List - Mesa.xlsx), received " + RECEIVED
# domain on the list -> the domain we keep (same company under two domains, or a product of a listed parent)
ALIASES = {"cyera.io": "cyera.com", "dagsterlabs.com": "dagster.io", "segment.com": "twilio.com", "5tran.co": "fivetran.com", "superconductive.com": "greatexpectations.io"}

_FILE = Path(__file__).resolve().parent / "reo_list.csv"   # confidential (Reo.Dev's list): the GitHub repository is private; do not make it public
RECEIVED_DOMAINS = []
if _FILE.exists():
    with open(_FILE, encoding="utf-8", newline="") as _f:
        RECEIVED_DOMAINS = [r["domain"].strip().lower() for r in csv.DictReader(_f) if r["domain"].strip()]
DOMAINS = sorted({ALIASES.get(d, d) for d in RECEIVED_DOMAINS})   # one per organisation
SET = frozenset(DOMAINS)


def listed(domain):
    d = (domain or "").strip().lower()
    return ALIASES.get(d, d) in SET
