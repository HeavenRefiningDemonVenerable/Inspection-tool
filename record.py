"""Step 1: load the move-in record from Excel."""
from openpyxl import load_workbook

MOVE_IN_COLUMNS = {
    "Item": "id", "Room": "room", "What to check": "name",
    "Age at move-in": "age", "Rating (1 to 5)": "rating", "Note": "note",
}
MOVE_OUT_COLUMNS = {k: v for k, v in MOVE_IN_COLUMNS.items() if v != "age"}


class RecordError(Exception):
    """The Excel file can't be used. The message is shown to the person."""


def read_rating(value):
    """Return a whole number from 1 to 5, or None. Never guess."""
    try:
        number = float(str(value).strip())
    except ValueError:
        return None
    return int(number) if number in (1, 2, 3, 4, 5) else None


def load_tab(path, tab, columns):
    try:
        book = load_workbook(path, data_only=True)
    except FileNotFoundError:
        raise RecordError(f"The Excel file is missing. Expected it at {path}.")
    except Exception as error:
        raise RecordError(f"The Excel file could not be opened: {error}")
    if tab not in book.sheetnames:
        raise RecordError(f"The Excel file has no tab called '{tab}'.")

    rows = book[tab].iter_rows(values_only=True)
    headings = [str(h or "").strip() for h in next(rows, [])]
    missing = [name for name in columns if name not in headings]
    if missing:
        raise RecordError(f"The {tab} tab has no column called: {', '.join(missing)}.")

    items, seen = [], set()
    for line, row in enumerate(rows, start=2):
        item = {key: row[headings.index(name)] for name, key in columns.items()}
        if all(v is None or str(v).strip() == "" for v in item.values()):
            continue  # blank row
        for key in ("id", "room", "name"):
            if item[key] is None or not str(item[key]).strip():
                raise RecordError(f"Row {line} of the {tab} tab needs an item number, a room and a name.")
        item = {k: "" if v is None else str(v).strip() for k, v in item.items()}
        if not item["id"].isdigit():
            raise RecordError(f"Row {line} of the {tab} tab: the item number must be a whole number.")
        if item["id"] in seen:
            raise RecordError(f"Item number {item['id']} is used twice in the {tab} tab.")
        seen.add(item["id"])
        item["rating_problem"] = ""
        if item["rating"] and read_rating(item["rating"]) is None:
            item["rating_problem"] = f"'{item['rating']}' is not a rating from 1 to 5"
        item["rating"] = read_rating(item["rating"])
        items.append(item)
    if not items:
        raise RecordError(f"The {tab} tab has no items.")
    return items


def load_move_in(path):
    return load_tab(path, "Move-in", MOVE_IN_COLUMNS)


def by_room(items):
    """Group items by room, in the order the rooms first appear."""
    rooms = {}
    for item in items:
        rooms.setdefault(item["room"], []).append(item)
    return rooms
