"""Checks that need no API key and no internet. Run with: python -m unittest discover tests

The AI answers in here are made up, to test the checks. They are not AI results.
"""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["INSPECTION_FOLDER"] = tempfile.mkdtemp()  # never touch the real inspection
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openpyxl import load_workbook
from PIL import Image

import app as web, config, storage
from compare import compare, has_new_note
from labels import suggest_label
from photo_check import CheckFailed
from record import MOVE_OUT_COLUMNS, RecordError, load_move_in, load_tab
from voice_notes import read_voice_note

MOVE_IN = load_move_in(config.RECORD_FILE)
MOVE_OUT = {i["id"]: i for i in load_tab(config.RECORD_FILE, "Move-out", MOVE_OUT_COLUMNS)}


def jpeg():
    data, exif = io.BytesIO(), Image.Exif()
    exif[0x010F] = "PhoneMaker"
    exif.get_ifd(0x8825)[1] = "N"  # location data
    Image.new("RGB", (2400, 1200), "gray").save(data, "JPEG", exif=exif)
    data.seek(0)
    return data


class Comparing(unittest.TestCase):
    def test_every_supplied_item(self):
        found = {}
        for item in MOVE_IN:
            found.setdefault(compare(item, MOVE_OUT[item["id"]])[0], []).append(int(item["id"]))
        self.assertEqual(found["worse"], [2, 3, 4, 5, 6, 7, 9, 11, 13, 14, 15, 17, 18, 19, 20, 23, 24, 25])
        self.assertEqual(found["better"], [12])
        self.assertEqual(found["same"], [1, 8, 10, 16, 21])
        self.assertEqual(found["cant_compare"], [22, 26])

    def test_only_the_sink_has_a_new_note(self):
        new = [i["id"] for i in MOVE_IN if has_new_note(i, MOVE_OUT[i["id"]], compare(i, MOVE_OUT[i["id"]])[0])]
        self.assertEqual(new, ["16"])


class CheckingTheAI(unittest.TestCase):
    good = {"label": "Damage", "reason": "It is cracked.", "quote": "Large crack", "confidence": "high"}

    def ask(self, note="Large crack across it", **changes):
        return suggest_label("Shelf", "1 year", 5, 2, "", note, ask=lambda record: {**self.good, **changes})

    def test_checks(self):
        self.assertEqual(self.ask()["status"], "ok")
        self.assertEqual(self.ask(label="Tenant pays")["label"], "needs_review")
        self.assertEqual(self.ask(quote="Hammer blow")["label"], "needs_review")
        self.assertEqual(self.ask(quote="a")["label"], "needs_review")
        self.assertEqual(self.ask(quote="")["label"], "needs_review")
        self.assertEqual(self.ask(confidence="low")["label"], "needs_review")
        self.assertEqual(self.ask(note="")["label"], "needs_review")

    def test_no_key(self):
        def fail(record):
            raise TypeError("no key")
        self.assertEqual(suggest_label("Shelf", "", 5, 2, "", "Crack", ask=fail)["status"], "not_checked")


class VoiceNotes(unittest.TestCase):
    def read(self, words, rating, quote, note):
        return read_voice_note("Tap", words, ask=lambda *_: {"rating": rating, "rating_quote": quote, "note": note})

    def test_checks(self):
        said = "It was a four, now I'd say two, slow drip, 10 centimetres"
        good = self.read(said, "2", "I'd say two", "Slow drip")
        self.assertEqual((good["status"], good["rating"], good["note"]), ("ok", 2, "Slow drip"))
        self.assertIsNone(self.read(said, "none", "", "Slow drip")["rating"])
        self.assertIsNone(self.read(said, "3", "say three", "Slow drip")["rating"])  # never said
        self.assertIsNone(self.read(said, "1", "slow drip", "Slow drip")["rating"])  # said, but not a rating
        self.assertEqual(self.read(said, "2", "two", "Mark, 15 cm")["status"], "not_read")
        self.assertEqual(self.read(said, "9", "two", "Slow drip")["rating"], None)
        self.assertEqual(self.read("  ", "2", "two", "")["status"], "not_read")

    def test_no_ai(self):
        def fail(*_):
            raise CheckFailed("the AI service could not be reached")
        self.assertIn("still tap a rating", read_voice_note("Tap", "two, drip", ask=fail)["message"])
        self.assertEqual(read_voice_note("Tap", "two, drip", ask=lambda *_: {})["status"], "not_read")

    def test_page_saves_nothing(self):
        storage.save({})
        client = web.app.test_client()
        with patch.object(web, "read_voice_note", return_value={"status": "ok", "rating": 2}) as read:
            self.assertEqual(client.post("/voice-note/11", data={"words": "two"}).json["rating"], 2)
        self.assertEqual(read.call_args.args, ("Kitchen: Tap", "two"))
        self.assertEqual(client.post("/voice-note/99").status_code, 404)
        self.assertEqual(storage.load(), {})


class Pages(unittest.TestCase):
    def setUp(self):
        storage.save({})
        self.web = web.app.test_client()

    def enter(self, **extra):
        form = {"rating_1": "5", "note_1": "", "rating_2": "4", "note_2": "A few scuffs",
                "rating_3": "1", "note_3": "Alarm is gone", **extra}
        return self.web.post("/room/0", data=form, content_type="multipart/form-data")

    def test_all_four_steps(self):
        self.assertIn(b"Laundry closet", self.web.get("/").data)
        self.enter(move_out_photo_2=(jpeg(), "a.jpg"), move_in_photo_2=(jpeg(), "b.jpg"))
        saved = Image.open(storage.photo_path(storage.load(), "2", "move_out"))
        self.assertEqual((len(saved.getexif()), saved.size), (0, (1600, 800)))
        fake = {"status": "ok", "label": "Damage", "ai_label": "Damage", "reason": "r", "quote": "q",
                "confidence": "high", "problem": ""}
        with patch.object(web, "suggest_label", return_value=fake):
            self.web.post("/suggest")
        self.web.post("/label/2", data={"label": "Normal wear"})
        entry = storage.load()["2"]
        self.assertEqual((entry["suggestion"]["label"], entry["final_label"]), ("Damage", "Normal wear"))
        self.assertIn("You changed this from damage", self.web.get("/review").text)
        report = self.web.get("/report/download").text
        self.assertEqual(report.count("data:image/jpeg"), 2)
        self.assertIn("Label: Normal wear", report)
        self.assertIn("No label chosen yet", report)
        # Editing the note afterwards removes the old suggestion and label.
        self.enter(note_2="Big hole")
        self.assertNotIn("final_label", storage.load()["2"])

    def test_photo_cross_check(self):
        self.enter(note_2="", move_in_photo_1=(jpeg(), "a.jpg"), move_out_photo_1=(jpeg(), "b.jpg"),
                   move_out_photo_2=(jpeg(), "c.jpg"))
        with patch.object(web, "check_retake", return_value={"status": "retake", "reason": "It is blurry."}) as retake:
            self.web.post("/room/0/check-photos")
        self.assertEqual(retake.call_count, 2)
        self.assertIn("Please retake", self.web.get("/room/0").text)

        def fake(name, before, after, note):
            return {"status": "not_in_note" if before else "cant_tell", "reason": "A new mark.", "findings": []}
        with patch.object(web, "cross_check", side_effect=fake) as check:
            self.web.post("/cross-check")
            self.web.post("/cross-check")  # nothing left to check
        self.assertEqual(check.call_count, 2)
        page = self.web.get("/review").text
        self.assertIn('id="item1"', page)  # shown although its rating didn't change
        self.assertIn("look at these", page)
        saved = storage.load()["1"]
        self.assertEqual((saved["move_out"]["rating"], saved.get("final_label")), (5, None))
        # A new photo clears both answers. A new note clears the cross-check.
        self.enter(note_2="Mark", move_out_photo_1=(jpeg(), "d.jpg"))
        saved = storage.load()
        self.assertFalse({"retake", "photo_check"} & set(saved["1"]))
        self.assertNotIn("photo_check", saved["2"])

    def test_answer_for_a_replaced_photo_is_dropped(self):
        self.enter(move_in_photo_1=(jpeg(), "a.jpg"), move_out_photo_1=(jpeg(), "b.jpg"))

        def replaced_meanwhile(*details):
            self.enter(move_out_photo_1=(jpeg(), "c.jpg"))
            return {"status": "agrees", "reason": "", "findings": []}
        with patch.object(web, "cross_check", side_effect=replaced_meanwhile):
            self.web.post("/cross-check")
        self.assertNotIn("photo_check", storage.load()["1"])

    def test_photo_credit_shows_beside_that_photo_only(self):
        credit = "Photo: Someone Else, used with permission"
        self.enter(move_out_photo_2=(jpeg(), "a.jpg"), move_in_photo_2=(jpeg(), "b.jpg"),
                   move_out_credit_2=credit, move_in_credit_2="")
        for page in ("/review", "/report", "/report/download"):
            self.assertEqual(self.web.get(page).text.count(credit), 1, page)
        self.enter()  # an older page without the credit fields must not erase it
        self.assertIn(credit, self.web.get("/report").text)

    def test_bad_photo_keeps_the_notes(self):
        page = self.enter(move_out_photo_2=(io.BytesIO(b"not a photo"), "a.jpg"))
        self.assertIn("could not be read", page.text)
        self.assertEqual(storage.load()["2"]["move_out"]["note"], "A few scuffs")

    def test_a_better_item_cannot_get_a_label(self):
        self.enter()
        self.assertEqual(self.web.post("/label/1", data={"label": "Damage"}).status_code, 400)
        self.assertEqual(self.web.post("/label/2", data={"label": "Tenant pays"}).status_code, 400)

    def test_adding_an_item_to_the_excel_file(self):
        book = load_workbook(config.RECORD_FILE)
        book["Move-in"].append([27, "Entrance", "Coat hooks", "2 years", 5, None])
        path = Path(tempfile.mkdtemp()) / "record.xlsx"
        book.save(path)
        with patch.object(config, "RECORD_FILE", path):
            self.assertIn("Coat hooks", self.web.get("/room/0").text)
            book["Move-in"].append([27, "Entrance", "Mirror", "", 5, None])
            book.save(path)
            self.assertIn("used twice", self.web.get("/").text)
        with self.assertRaises(RecordError):
            load_move_in(Path("missing.xlsx"))

    def test_saved_inspection_opens_once_and_replaces_nothing(self):
        folder = Path(tempfile.mkdtemp())
        saved, mine = folder / "saved", folder / "mine"
        saved.mkdir()
        (saved / "inspection.json").write_text("{}", encoding="utf-8")
        with patch.object(storage, "SAVED_INSPECTION", saved), patch.object(storage, "SAVE_FOLDER", mine):
            self.assertTrue(storage.open_saved_inspection())
            (mine / "inspection.json").write_text('{"1": {}}', encoding="utf-8")
            self.assertFalse(storage.open_saved_inspection())
            self.assertIn("1", (mine / "inspection.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
