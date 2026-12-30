"""Checks our own code with a STAND-IN for the AI. These are not AI accuracy results.

  python -m unittest discover tests
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

os.environ["INSPECTION_FOLDER"] = tempfile.mkdtemp()  # never touch the real inspection
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import photo_check as pc  # noqa: E402

CHIP = {"what": "small chip", "where": "left rim", "confidence": "high"}


def fake(*answers):
    """Returns the given answers in order and records what the AI would have been sent."""
    left, sent = list(answers), []

    def ask(system, content, schema):
        sent.append(content)
        answer = left.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    ask.sent = sent
    return ask


def seen(*changes):
    return {"comparable": True, "reason": "", "changes": list(changes)}


class PhotoCheck(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.a, self.b = (os.path.join(self.dir.name, n) for n in ("a.jpg", "b.jpg"))
        exif = Image.Exif()
        exif[0x8825] = {1: "N", 2: (43.0, 39.0, 0.0)}
        exif[0x010F] = "SecretCamera"
        for p in (self.a, self.b):
            Image.new("RGB", (2000, 1000), "white").save(p, exif=exif)

    def check(self, note, *answers):
        self.ask = fake(*answers)
        return pc.cross_check("Sink", self.a, self.b, note, ask=self.ask)

    def test_agrees(self):
        r = self.check("New chip on rim.", seen(CHIP), {
            "changes": [{"number": 1, "note_quote": "new chip"}],
            "claims": [{"note_quote": "New chip on rim", "photo": "seen"}]})
        self.assertEqual(r["status"], "agrees")

    def test_not_in_note(self):
        r = self.check("Tap works.", seen(CHIP), {
            "changes": [{"number": 1, "note_quote": ""}], "claims": []})
        self.assertEqual(r["status"], "not_in_note")
        self.assertIn("small chip", r["reason"])

    def test_empty_note_needs_no_second_call(self):
        self.assertEqual(self.check("", seen(CHIP))["status"], "not_in_note")

    def test_noise_is_not_visible(self):
        r = self.check("Fan is noisy.", seen(), {
            "changes": [], "claims": [{"note_quote": "Fan is noisy", "photo": "not_photographable"}]})
        self.assertEqual(r["status"], "not_visible")
        self.assertIn("doesn't mean the note is wrong", r["reason"])

    def test_no_move_in_photo_makes_no_ai_call(self):
        ask = fake()
        r = pc.cross_check("Sink", None, self.b, "Chip.", ask=ask)
        self.assertEqual((r["status"], ask.sent), ("cant_tell", []))

    def test_not_comparable(self):
        r = self.check("x", {"comparable": False, "reason": "Too dark.", "changes": []})
        self.assertEqual((r["status"], r["reason"]), ("cant_tell", "Too dark."))

    def test_first_call_is_blind(self):
        self.check("SECRET-NOTE", seen(), {"changes": [], "claims": []})
        self.assertNotIn("SECRET-NOTE", str(self.ask.sent[0]))

    def test_bad_answers_are_rejected(self):
        blame = dict(CHIP, what="chip made by the tenant")
        ok = seen(CHIP)
        for answers in (
            [seen(blame)],
            [ok, {"changes": [], "claims": []}],
            [ok, {"changes": [{"number": 1, "note_quote": "invented words"}], "claims": []}],
            [seen(), {"changes": [], "claims": [{"note_quote": "made up", "photo": "seen"}]}],
            [{"unexpected": 1}],
            [pc.CheckFailed("down")],
        ):
            self.assertEqual(self.check("Tap works.", *answers)["status"], "not_checked")

    def test_retake(self):
        for result, status in (("usable", "ok"), ("blurry", "retake"), ("different_spot", "retake")):
            r = pc.check_retake("Sink", self.a, self.b, ask=fake({"result": result, "reason": "x"}))
            self.assertEqual(r["status"], status)

    def test_unreadable_photo(self):
        Path(self.b).write_text("not a photo")
        self.assertEqual(pc.check_retake("Sink", self.a, self.b, ask=fake())["status"], "not_checked")
        self.assertEqual(self.check("x")["status"], "not_checked")

    def test_photo_is_shrunk_and_cleaned(self):
        import base64, io
        raw = base64.b64decode(pc._image_block(self.a)["source"]["data"])
        img = Image.open(io.BytesIO(raw))
        self.assertEqual((max(img.size), len(img.getexif())), (1568, 0))
        self.assertNotIn(b"SecretCamera", raw)

    def test_real_client_without_credentials_fails_safely(self):
        with mock.patch.dict(os.environ, {"HOME": self.dir.name}, clear=True):
            r = pc.cross_check("Sink", self.a, self.b, "x")
        self.assertEqual(r["status"], "not_checked")


if __name__ == "__main__":
    unittest.main()
