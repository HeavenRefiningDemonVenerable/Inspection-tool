"""TESTING HELPER. Copies the supplied Move-out tab into rooms nobody has entered yet.

It is not part of the tool and the tool never calls it. It adds ratings and notes
only: no labels and no photos. Rooms you entered yourself are left alone.
Run it with: python tools/fill_other_rooms.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config, storage
from record import MOVE_OUT_COLUMNS, by_room, load_tab

entries = storage.load()
for room, items in by_room(load_tab(config.RECORD_FILE, "Move-out", MOVE_OUT_COLUMNS)).items():
    if any(entries.get(i["id"], {}).get("move_out") for i in items):
        print(f"Skipped {room}: already entered")
        continue
    for i in items:
        storage.save_move_out(entries, i["id"], i["rating"], i["note"])
    print(f"Filled {room}: {len(items)} items")
storage.save(entries)
