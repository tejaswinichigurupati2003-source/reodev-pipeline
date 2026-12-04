"""One-off: fill the toolkit summary table from toolkits built before the table existed."""
import json

import db
import sales_toolkit as tk

with db.connect() as conn:
    tk.init(conn)
    n = 0
    for r in conn.rows("SELECT account_key, body FROM sales_toolkit"):
        tk.save_summary(conn, r["account_key"], json.loads(r["body"]))
        n += 1
print("summaries written:", n)
