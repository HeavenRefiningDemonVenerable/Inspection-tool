"""Test the AI labels against an answer key a person has reviewed.

  python ai_tests/label_test.py --labels app:suggest_label \
      --items known_items.csv ai_tests/unseen_notes.csv \
      --key known_key.csv unseen_key.csv

--labels is module:function, called with the item's details and never the key.
Every run is saved to a new file, so a bad run can't be quietly replaced.
"""
import argparse
import csv
import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

LABELS = ("Normal wear", "Damage", "Maintenance")
FIELDS = ("item", "age", "move_in_rating", "move_out_rating", "move_in_note", "move_out_note")


def read(paths):
    rows = [r for p in paths for r in csv.DictReader(open(p, encoding="utf-8-sig"))]
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        sys.exit(f"The same id appears twice in {paths}")
    return {r["id"]: r for r in rows}


def norm(label):
    return str(label or "").strip().lower().replace("_", " ")


def grade(expected, got):
    """right, wrong, needs review, or not scored when the key itself is unclear."""
    if norm(expected) == "unclear":
        return "not scored"
    if norm(expected) not in map(norm, LABELS):
        sys.exit(f"Answer key has an unknown label: {expected!r}")
    if norm(got) not in map(norm, LABELS):
        return "needs review"
    return "right" if norm(got) == norm(expected) else "wrong"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--labels", required=True)
    p.add_argument("--items", nargs="+", required=True)
    p.add_argument("--key", nargs="+", required=True)
    p.add_argument("--out", default="ai_tests/results")
    a = p.parse_args()

    items, key = read(a.items), read(a.key)
    if set(items) != set(key):
        sys.exit(f"Items and key don't match: {sorted(set(items) ^ set(key))}")
    unreviewed = [i for i, r in key.items() if norm(r.get("reviewed_by_person")) != "yes"]

    sys.path.insert(0, ".")
    module, func = a.labels.split(":")
    suggest = getattr(importlib.import_module(module), func)

    rows = []
    for i, r in items.items():
        try:
            details = {f: r[f] for f in FIELDS}
            for f in ("move_in_rating", "move_out_rating"):
                details[f] = int(details[f])
            got = suggest(**details)
        except Exception as e:
            got = {"label": "needs_review", "status": "not_checked", "reason": type(e).__name__}
        # No answer at all is not the same as an answer that needs review.
        g = "call failed" if got.get("status") == "not_checked" else grade(key[i]["expected"], got.get("label"))
        rows.append({"id": i, "item": r["item"], "expected": key[i]["expected"],
                     "result": g, **got})
        print(f"{i:>4} {r['item'][:24]:24} expected {key[i]['expected']:12} "
              f"got {str(got.get('label')):13} {g}")

    totals = {g: sum(r["result"] == g for r in rows)
              for g in ("right", "wrong", "needs review", "not scored", "call failed")}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"labels-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps({"function": a.labels, "totals": totals,
                                "key_not_reviewed": unreviewed, "rows": rows}, indent=2))
    print("\n" + ", ".join(f"{n} {g}" for g, n in totals.items()))
    if totals["call failed"]:
        print("NOT FINAL. Some AI calls failed, so run it again.")
    if unreviewed:
        print("NOT FINAL. A person hasn't reviewed the key for: " + ", ".join(unreviewed))
    print("Saved", path)


if __name__ == "__main__":
    main()
