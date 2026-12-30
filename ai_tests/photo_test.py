"""Test the photo comparison on staged pairs.

  python ai_tests/photo_test.py run ai_tests/pairs.csv
  (a person fills in the review sheet it writes)
  python ai_tests/photo_test.py score ai_tests/results/photos-<time>.csv

pairs.csv columns: id, item, move_in, move_out, kind, expected_changes, note, expected_status, ready
  kind: change, no_change, blurry or different_spot
  expected_changes: what was really changed, separated by ;
  expected_status: agrees, not_in_note, not_visible or cant_tell. Blank skips that check.
  ready: "no" when the photos don't show what the row says yet
Pairs that aren't ready or have a missing photo are listed as not tested, never scored.
Photo paths are relative to pairs.csv. The AI never sees kind or the expected columns.

For "change" pairs a person counts matches, because the AI words things its own way.
"""
import csv
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import photo_check  # noqa: E402

KINDS = ("change", "no_change", "blurry", "different_spot")
COLS = ["id", "item", "kind", "expected_changes", "ai_retake", "ai_findings", "ai_status",
        "expected_status", "ai_reason", "total_expected", "found_count", "false_alarm_count"]


def run(pairs_path):
    base, rows, skipped = Path(pairs_path).parent, [], []
    for p in csv.DictReader(open(pairs_path, encoding="utf-8-sig")):
        if p["kind"] not in KINDS:
            sys.exit(f"{p['id']}: kind must be one of {KINDS}")
        before, after = str(base / p["move_in"]), str(base / p["move_out"])
        if p["ready"] != "yes" or not (Path(before).is_file() and Path(after).is_file()):
            skipped.append(p["id"])
            continue
        retake = photo_check.check_retake(p["item"], before, after)
        check = photo_check.cross_check(p["item"], before, after, p["note"])
        expected = [c for c in p["expected_changes"].split(";") if c.strip()]
        # Any finding on a pair with no real change is a false alarm. A failed call isn't.
        auto = p["kind"] != "change"
        checked = check["status"] != "not_checked"
        rows.append({
            "id": p["id"], "item": p["item"], "kind": p["kind"],
            "expected_changes": p["expected_changes"], "ai_retake": retake["status"],
            "ai_findings": "; ".join(f"{f['what']} ({f['where']}, {f['confidence']})"
                                     for f in check["findings"]),
            "ai_status": check["status"], "expected_status": p["expected_status"],
            "ai_reason": f"{retake['reason']} | {check['reason']}",
            "total_expected": len(expected),
            "found_count": 0 if auto else "",
            "false_alarm_count": len(check["findings"]) if auto and checked else 0 if auto else ""})
        print(p["id"], p["kind"], "| retake:", retake["status"], "| cross-check:", check["status"])
    if skipped:
        print("\nNOT TESTED, photos missing or not ready: " + ", ".join(skipped))
    if not rows:
        sys.exit("No pair is ready.")
    out = Path(__file__).parent / "results"
    out.mkdir(exist_ok=True)
    path = out / f"photos-{datetime.now():%Y%m%d-%H%M%S}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"\nSaved {path}\nFill in the blank found_count and false_alarm_count cells, then run score.")


def score(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    blank = [r["id"] for r in rows if not r["found_count"].strip() or not r["false_alarm_count"].strip()]
    if blank:
        sys.exit("Fill in found_count and false_alarm_count first for: " + ", ".join(blank))
    failed = [r["id"] for r in rows if "not_checked" in (r["ai_status"], r["ai_retake"])]
    total = sum(int(r["total_expected"]) for r in rows)
    found = sum(int(r["found_count"]) for r in rows)
    print(f"Pairs tested: {len(rows)}")
    print(f"Real changes found: {found} of {total}. Missed: {total - found}")
    print(f"False alarms: {sum(int(r['false_alarm_count']) for r in rows)}")
    unusable = [r for r in rows if r["kind"] in ("blurry", "different_spot")]
    caught = sum(r["ai_retake"] == "retake" for r in unusable)
    print(f"Blurry or wrong-spot photos caught: {caught} of {len(unusable)}")
    usable = [r for r in rows if r not in unusable]
    print(f"Good photos wrongly sent for a retake: "
          f"{sum(r['ai_retake'] == 'retake' for r in usable)} of {len(usable)}")
    noted = [r for r in rows if r["expected_status"].strip()]
    print(f"Cross-check status as expected: "
          f"{sum(r['ai_status'] == r['expected_status'].strip() for r in noted)} of {len(noted)}")
    print(f"Pairs where an AI call failed: {', '.join(failed) or 'none'}")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("run", "score"):
        sys.exit(__doc__)
    {"run": run, "score": score}[sys.argv[1]](sys.argv[2])
