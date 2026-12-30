# Move-in and move-out inspection tool

**Problem.** Comparing an apartment at move-in and move-out by hand is slow, and ordinary wear is easily mistaken for damage.
**User.** A property manager who walks through with a phone, then finishes the report at a desk.

The tool loads the move-in record, takes the move-out on a phone, finds what changed, and uses AI to suggest a label for anything that got worse. The property manager makes the final call. The tool doesn't say who pays and gives no legal advice.

**Finished report made by the tool:** [inspection-report.html](inspection-report.html). Download it and open it in a browser.

## Run it

You need Python 3.10 or newer. In this folder:

**Mac or Linux**
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python app.py
```

**Windows PowerShell**
```
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
$env:ANTHROPIC_API_KEY = Read-Host "API key"
.venv\Scripts\python app.py
```

On Mac or Linux, to use an API key without it landing in your command history: `read -rs ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY`.

Open http://localhost:5000 on the computer. The tool also prints an address for a phone on the same Wi-Fi. If the phone can't connect, allow Python through the computer's firewall. If port 5000 is taken (AirPlay uses it on some Macs), change `PORT` in `app.py`.

Without a key everything works except the AI label suggestions, photo checks and voice notes. The tool says so and never makes one up.

## It opens with a finished inspection

The first start opens the entrant's own saved inspection: all 26 move-out entries, three pairs of photos, the AI's label suggestions and the labels the entrant chose. All of it was entered or produced in the tool beforehand, not when the tool starts. `inspection-report.html` is the report from these same entries. Photo cross-check results are not saved in it, so press **Cross-check photos** to see them. That needs a key.

You can change anything. Your edits go in a new `inspection` folder, and the original in `saved_inspection` stays as it was.

- **Start with nothing entered:** `python app.py --empty` (Windows: `.venv\Scripts\python app.py --empty`)
- **Ask the AI for labels again:** change an item's rating or note, save, then press **Suggest labels** on Review
- **Go back to the original entries:** stop the tool, delete the `inspection` folder and start it again

## Demo steps

1. **Rooms** shows the move-in record by room, loaded from `data/inspection_record.xlsx`.
2. **Enter move-out** opens one room. Pick a rating, write a note, add photos, save.
3. **Review** shows what changed. Press **Suggest labels**, then choose or correct each label.
4. **Extra, photo cross-check:** after saving photos in a room, press **Check photos** to learn whether one needs a retake. On **Review**, press **Cross-check photos**.
5. **Extra, voice notes:** in a room, open **Speak instead of typing**, tap the box, then use the microphone on your phone's keyboard. Say the rating and what you see. Press **Fill in rating and note**, check both, then save.
6. **Report** is the finished report, with photos from both dates. Save it as a web page or print it to PDF.

To add an item, add a row to the Move-in tab with a new item number, save the file and refresh the page. To start over, see the section above.

## How it works

| File | Job |
|---|---|
| `record.py` | Reads the Excel file and stops with a clear message if something is wrong |
| `compare.py` | Compares ratings with plain rules, no AI |
| `labels.py` | Asks the AI for a label and checks the answer |
| `photo_check.py` | Asks the AI about the photos and checks the answers |
| `voice_notes.py` | Turns spoken words into a rating and note, and checks the answer |
| `storage.py` | Saves entries and photos in the `inspection` folder, and opens the saved inspection on the first start |
| `app.py`, `templates/` | The pages |

## What the AI does, and how it is checked

Whether a rating went down is arithmetic, so plain code does it. Why it went down has to be read from the notes, the age and the kind of item, so AI does that. For each worse item, Claude (`claude-opus-5-6`) returns a label, a reason, a quote and a confidence level.

Code then checks that:
- the label is one of the three allowed
- there is a reason
- the quote really appears in the move-out note
- confidence is not low

If a check fails, the item says "Needs your review" and has no accepted suggestion. The AI's suggestion and the person's label are stored separately, and only the person's label reaches the report.

The three labels, as the brief defines them:
- **Normal wear:** from everyday use or age.
- **Damage:** caused by the tenant beyond everyday use.
- **Maintenance:** something the landlord needs to fix.

Items that got better are shown as a change with no label.

## The photo cross-check

An independent second opinion on the written inspection.

1. **Retake check.** AI says whether a new photo is blurry, too dark or shows a different spot.
2. **Blind comparison.** AI gets both photos and the item name, but not the ratings, notes or suggested label. It lists the changes it can see.
3. **Cross-check.** A second AI step matches those changes with the note. Plain code then sets the result: agrees, not in the note, not visible, or can't tell.
4. **The manager decides.** Anything except "agrees" goes to the top of Review. It never changes a rating or label.

Code rejects answers that quote words missing from the note, skip or invent a change, or say who caused something. If the AI fails, the item says "Photo not checked" and everything else still works. Photos can't show some faults, such as noise, so "not visible" doesn't mean the note is wrong.

## Voice notes

The phone's keyboard turns speech into text, and AI sorts that text into a rating and a note. The tool has no microphone button of its own, because browsers block the microphone on a plain Wi-Fi address.

- The AI is told to use only a rating the person says, never to work one out from the condition. Code checks that the quoted words contain that rating. If not, the rating is left for the person to pick.
- If the note has a number the person didn't say, nothing is filled in.
- Nothing is saved until the person checks it and presses Save. Undo brings back what was there before. Typing always works.

## Tricky cases

- **A rating is missing:** "can't be compared", no label, no guess.
- **Same rating, something new in the note:** flagged for review. This catches a new sink chip that left the rating at 4.
- **Rated 1, unsafe:** listed first, whatever the label.
- **No move-in photo, or a file that isn't a photo:** the tool says so and keeps the rest.

## Test results

`python -m unittest discover tests` runs 27 checks with no key or internet. They cover the photo cross-check, voice notes and all 26 supplied items: 18 worse, 1 better, 5 same rating, 2 can't be compared. The AI answers in those checks are stand-ins.

**AI labels, one full run on 2026-12-29 with the real AI:**

| Notes | Right | Wrong | Needs review |
|---|---|---|---|
| 18 supplied items that got worse | 16 | 1 | 1 |
| 10 made-up notes | 9 | 1 | 0 |
| **Total: 28** | **25** | **2** | **1** |

- **Wrong: smoke alarm.** The AI said Damage and the answer key says Maintenance. The note doesn't say who removed the alarm.
- **Wrong: shower sealant.** The AI said Normal wear and the answer key says Maintenance. This was marked as a close call before the run.
- **Caught by the check: bedroom window.** The AI's answer matched the key, but its confidence was low because the note doesn't give the cause. The tool sent it to a person.
- The checks in code did not catch the two wrong labels. Both had medium confidence, so a person has to catch these on Review. All 19 high-confidence labels were right.

Claude drafted the answer key and the made-up notes. The entrant reviewed the key before the run.

**The finished report differs from the key on three items.** In `inspection-report.html`, the person's final label for the smoke alarm, bedroom window and balcony railing is Damage. The key says Maintenance for all three. These are judgment calls, because none of the notes says what caused the problem. The results above are still scored against the key as it was before the run, and were not changed to fit the report.

This is a small test, not proof of accuracy in other apartments. Every answer is in `ai_tests/results/`.

**AI photo checks, one full run of nine photo pairs on 2026-12-29 with the real AI:**

| Check | Result |
|---|---|
| Real changes found | 7 of 8 |
| False alarms | 0 |
| Blurry or wrong-spot photos caught | 2 of 2 |
| Good photos wrongly sent for a retake | 0 of 7 |
| Cross-check result as expected | 7 of 8 |

- **Missed: wall scuff.** The AI saw the scuff but said it couldn't compare, because the two photos seemed to show different spots. It may be right. Its retake check had accepted the same photo, so the two checks disagreed. We set no expected cross-check result for this pair, because the note only partly fits the photo.
- **Not as expected: kitchen tap.** The note says "slow drip". The AI said the wet basin wasn't in the note, where we expected "agrees".

Five pairs had a real change, two had no change, one was blurry and one showed a different spot. A tenth pair was dropped before the run because it had no suitable second photo. Four of the pairs were also run earlier the same day, with the same results. Claude suggested the counts and the entrant confirmed them. Nine pairs is a small test. The sink photos come from a website, see `ai_tests/photos/CREDITS.txt`. The entrant took the others.

**Voice notes: not measured yet with the real AI.** `python ai_tests/voice_test.py` runs 10 made-up dictations.

## What doesn't work yet, and what is made up

- Voice notes depend on the phone keyboard's dictation, which can mishear. The tool sees only the text.
- The photo cross-check can refuse a fair pair, or flag something a note already implies. It needs both photos taken from the same spot.
- One apartment, one person at a time, no sign-in. Anyone on the same Wi-Fi can open it while it runs, so use a network you trust.
- The entrant tried it on one real phone and reported that it works. Other phones have not been tested.
- iPhone HEIC files can't be read. iPhones normally convert to JPEG when you pick a photo on the page.
- The apartment, tenant and results are made up and came with the brief.
- The photos are stand-ins, and some are staged. The sink photos (item 16) are by [Prudent Reviews](https://prudentreviews.com/cracked-porcelain-sink/), used with permission. They show a sink before and after a repair, used here in reverse order: the repaired sink stands in for move-in and the cracked sink for move-out.
- The cracks in the sink photos are near the drain, so they don't exactly match the supplied note, "New chip on the edge of the sink, 1 cm".
- The move-out notes in the finished report were typed in by the entrant, so some wording differs slightly from the supplied file. One note differs in meaning: the sink says "Mostly good, slight crack in the sink" instead of the supplied note. The photo test above used the supplied note, so the cross-check may give a different result with the report's note.
- Photo credits are typed in by the person, under "Did someone else take a photo?" on the room page. The tool can't tell who took a photo.
- `tools/fill_other_rooms.py` is a testing shortcut that copies the supplied Move-out tab into rooms nobody has entered. The tool never uses it.

## Privacy

Location data is removed when photos are saved. Photos stay on your computer unless you press Check photos or Cross-check photos, which send them to Anthropic with the item name. Cross-check photos also sends the move-out note. Item names, ages, ratings and notes are sent to Anthropic when you press Suggest labels. Fill in rating and note sends the words you spoke or typed, with the item name. Your phone's keyboard may also send your voice to its maker, depending on the phone's settings. The model used requires 30-day data retention. The key is read from the server's environment and never reaches the browser.

## Tools used

| Tool | Used for | Licence or terms |
|---|---|---|
| Claude and Claude Code (Anthropic) | Planning, writing the code and drafting documents | Commercial terms |
| Claude API, `claude-opus-5-6` (Anthropic) | Label suggestions, photo checks and voice notes inside the tool | Commercial terms |
| Python | Language | PSF License |
| Flask | Web pages | BSD-3-Clause |
| openpyxl | Reading the Excel file | MIT |
| Pillow | Reading and saving photos | MIT-CMU |
| Pydantic | Checking the shape of AI answers | MIT |
| Anthropic Python SDK | Calling the Claude API | Apache-2.0 |
