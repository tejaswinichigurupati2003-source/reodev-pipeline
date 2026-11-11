"""Load researched evidence, profile facts, signals and comparison rows from JSON files into the research tables.

    python intel_import.py research_verify_1.json research_enrich_1.json research_compare.json

Every item must carry a source link, or it is rejected and listed. Nothing is deleted; a new value for a field supersedes the old one.
"""
import json
import sys

import db
import intel


def main(paths):
    total, bad = {}, []
    with db.connect() as conn:
        for p in paths:
            done, rejected = intel.import_research(conn, json.load(open(p, encoding="utf-8")), origin="research:" + p.replace("\\", "/").rsplit("/", 1)[-1])
            for k, v in done.items():
                total[k] = total.get(k, 0) + v
            bad += rejected
    print("imported:", total)
    for kind, item, why in bad:
        print("REJECTED", kind, why, item)


if __name__ == "__main__":
    main(sys.argv[1:])
