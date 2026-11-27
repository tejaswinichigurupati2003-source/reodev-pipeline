"""Write account-specific sales toolkits automatically for the ranked accounts that have none.

    python make_toolkits.py --tiers 1 2          # Tier 1 and Tier 2 accounts without a toolkit
    python make_toolkits.py --key weaviate-io    # one account (add --force to rewrite)
    python make_toolkits.py --tiers 1 --limit 5
Needs GEMINI_API_KEY (or OPENROUTER_API_KEY) in .env. Each result is checked in code (toolkit_auto.check) and saved to the database; a refused draft is reported, never saved.
Hand-written files in bespoke/ are never overwritten. Nothing is sent anywhere.
"""
import argparse

import db
import intel_views
import llm
import toolkit
import toolkit_auto


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--tiers", type=int, nargs="*", default=[1, 2])
    p.add_argument("--key")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--force", action="store_true")
    a = p.parse_args(argv)
    g = intel_views._gtm()
    rows = [r for r in g["tier1"] + g["tier2"] + g["tier3"] if (r["key"] == a.key if a.key else r["tier"] in a.tiers)]
    done = ok = 0
    for r in rows:
        if (toolkit.bespoke(r["key"]) and not a.force) or (toolkit.BESPOKE_DIR / f"{r['key']}.json").exists():
            continue
        if a.limit and done >= a.limit:
            break
        done += 1
        try:
            d = toolkit_auto.generate(r)
            with db.connect() as conn:
                toolkit_auto.save(conn, r["key"], d, llm.provider())
            ok += 1
            print(f"written  {r['name']} (tier {r['tier']}){' [thin]' if d.get('thin') else ''}", flush=True)
        except (ValueError, RuntimeError) as e:
            print(f"refused  {r['name']}: {e}", flush=True)
            if isinstance(e, RuntimeError) and "No model key" in str(e):
                break
    print(f"{ok} written of {done} tried")


if __name__ == "__main__":
    main()
