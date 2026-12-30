"""Save what the property manager enters: one JSON file and a folder of photos."""
import json
import os
import shutil
import threading
import uuid

from PIL import Image, ImageOps, UnidentifiedImageError

from config import SAVE_FOLDER, SAVED_INSPECTION

DATA_FILE = SAVE_FOLDER / "inspection.json"
PHOTO_FOLDER = SAVE_FOLDER / "photos"
lock = threading.RLock()  # stops two saves from overwriting each other


class PhotoError(Exception):
    """The photo can't be used. The message is shown to the person."""


def open_saved_inspection():
    """On the first start, copy in the finished inspection that comes with the tool.

    It never replaces anything: if there is already an inspection, it does nothing.
    Returns True if it copied one.
    """
    if SAVE_FOLDER.exists() or not (SAVED_INSPECTION / "inspection.json").exists():
        return False
    shutil.copytree(SAVED_INSPECTION, SAVE_FOLDER)
    return True


def load():
    """Return {item id: entry}. An entry can hold move_out, photos, suggestion,
    final_label, retake, photo_check and photo_credits."""
    if not DATA_FILE.exists():
        return {}
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def save(entries):
    SAVE_FOLDER.mkdir(parents=True, exist_ok=True)
    temporary = DATA_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, DATA_FILE)  # all or nothing, so a crash can't leave half a file


def save_move_out(entries, item_id, rating, note):
    """Record the move-out. If it changed, the old suggestion and label no longer apply."""
    entry = entries.setdefault(item_id, {})
    new = {"rating": rating, "note": note}
    if entry.get("move_out") != new:
        entry["move_out"] = new
        entry.pop("suggestion", None)
        entry.pop("final_label", None)
        entry.pop("photo_check", None)


def save_photo(entries, item_id, when, upload):
    """Save a move_in or move_out photo as a fresh JPEG, which drops location data."""
    try:
        picture = ImageOps.exif_transpose(Image.open(upload.stream)).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise PhotoError("That photo could not be read. Please use a JPEG or PNG.")
    picture.thumbnail((1600, 1600))
    clean = Image.new("RGB", picture.size)
    clean.paste(picture)
    PHOTO_FOLDER.mkdir(parents=True, exist_ok=True)
    name = f"item{item_id}_{when}_{uuid.uuid4().hex[:8]}.jpg"
    clean.save(PHOTO_FOLDER / name, "JPEG", quality=85)

    photos = entries.setdefault(item_id, {}).setdefault("photos", {})
    old = photos.get(when)
    photos[when] = name
    entries[item_id].pop("retake", None)  # these were about the old photo
    entries[item_id].pop("photo_check", None)
    if old:
        (PHOTO_FOLDER / old).unlink(missing_ok=True)


def save_credit(entries, item_id, when, credit):
    """Remember who took a photo, when it wasn't the property manager."""
    entries.setdefault(item_id, {}).setdefault("photo_credits", {})[when] = " ".join(credit.split())


def photo_path(entries, item_id, when):
    """Full path of a saved photo, or None."""
    name = entries.get(item_id, {}).get("photos", {}).get(when)
    path = PHOTO_FOLDER / name if name else None
    return path if path and path.exists() else None
