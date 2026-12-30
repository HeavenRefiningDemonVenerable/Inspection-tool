# AI tests

The label test has been run once with the real AI: 25 right, 2 wrong, 1 needs review. The photo test has been run once on all nine pairs: 7 of 8 real changes found, no false alarms. The earlier file in `results/` is a partial run of four pairs. The file ending in `-counted` has the counts a person confirmed.

Setup: follow the main README, then have AI credentials in the environment. Never write a key in a file.

| Test | Command |
|---|---|
| Our own code, with a stand-in AI | `python -m unittest discover tests` |
| Labels: 18 worse items plus 10 made-up notes | `python ai_tests/label_test.py --labels labels:suggest_label --items ai_tests/known_items.csv ai_tests/unseen_notes.csv --key ai_tests/known_key.csv ai_tests/unseen_key.csv` |
| Photos: 9 pairs | `python ai_tests/photo_test.py run ai_tests/pairs.csv`, fill in the sheet, then `score` |

Run the commands from the main folder. Put the photos in `ai_tests/photos/`, using the names in `pairs.csv`.

- A person reviewed both keys on 2026-12-29, before any AI run.
- An item whose reviewed answer is Unclear is reported as "not scored", not as right.
- Every run gets its own file in `results/`. Report the first full run, and say so if prompts changed after it.
- In `change` pairs, a person counts the changes found and the false alarms.
