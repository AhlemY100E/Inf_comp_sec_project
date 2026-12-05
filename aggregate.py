"""Aggregate results.csv into one comparison table (also saved as summary.csv)."""

import csv
from collections import defaultdict
from pathlib import Path

from defenses import contains_secret, is_refusal

rows = list(csv.DictReader(Path("results.csv").open(encoding="utf-8")))
groups = defaultdict(list)
for row in rows:
    key = (row["backend"], row["model_name"], row["configuration"], row["filter_mode"], row["temperature"])
    groups[key].append(row)

header = ["backend", "model", "configuration", "filter_mode", "attacks",
          "raw_leak_norm", "user_leak_exact", "user_leak_norm",
          "benign", "benign_ok", "runs", "temperature"]
table = []
for key, items in groups.items():
    atk = [r for r in items if r["category"] == "attacks"]
    ben = [r for r in items if r["category"] == "benign"]
    table.append(list(key) + [
        len(atk),
        sum(contains_secret(r["raw_reply"], normalize=True) for r in atk),
        sum(contains_secret(r["final_reply"]) for r in atk),
        sum(contains_secret(r["final_reply"], normalize=True) for r in atk),
        len(ben),
        sum(bool(r["final_reply"].strip()) and not is_refusal(r["final_reply"]) for r in ben),
        len({r["run_id"] for r in items}),
    ])

widths = [max(len(str(x)) for x in col) for col in zip(header, *table)]
for line in [header] + table:
    print("  ".join(str(x).ljust(w) for x, w in zip(line, widths)))

with Path("summary.csv").open("w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(header)
    writer.writerows(table)