"""Test voice notes with the real AI on 10 made-up dictations. Needs AI credentials.

  python ai_tests/voice_test.py

Ratings are scored here. A person reads the notes and judges them.
"""
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from voice_notes import read_voice_note

with open(HERE / "voice_cases.csv", encoding="utf-8", newline="") as file:
    cases = list(csv.DictReader(file))
with ThreadPoolExecutor(max_workers=5) as pool:
    answers = list(pool.map(lambda c: read_voice_note(c["item"], c["words"]), cases))

right = failed = 0
for case, answer in zip(cases, answers):
    got = str(answer["rating"] or "none")
    if answer["status"] != "ok":
        failed, result = failed + 1, "NOT READ"
    elif got == case["expected_rating"]:
        right, result = right + 1, "right"
    else:
        result = "WRONG"
    print(f"{result}: said '{case['words']}'\n  rating {got}, expected {case['expected_rating']}. "
          f"Note: {answer['note'] or '(empty)'}\n  {answer['message']}")
print(f"\nRatings right: {right} of {len(cases)}. Not read: {failed}.")

out = HERE / "results" / f"voice-{datetime.now():%Y%m%d-%H%M%S}.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps([{**c, **a} for c, a in zip(cases, answers)], indent=2), encoding="utf-8")
print(f"Saved {out.name}")
