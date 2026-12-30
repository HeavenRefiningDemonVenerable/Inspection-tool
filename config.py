"""Settings in one place. There are no passwords or API keys here, on purpose."""
import os
from pathlib import Path

HERE = Path(__file__).parent

# The Excel file supplied with the brief. Add a row to its Move-in tab to add an item.
RECORD_FILE = HERE / "data" / "inspection_record.xlsx"

# Everything entered during the move-out is saved here, photos included.
SAVE_FOLDER = Path(os.environ.get("INSPECTION_FOLDER", HERE / "inspection"))

# A finished inspection that comes with the tool. The first start copies it into
# SAVE_FOLDER, so people edit the copy and this one stays as it was.
SAVED_INSPECTION = HERE / "saved_inspection"

# From the "Read first" tab. The apartment, tenant and results are made up.
PROPERTY = "Apartment 210, Maple Court"
MOVE_IN_DATE = "2024-09-01"
MOVE_OUT_DATE = "2026-12-15"
PHOTO_NOTE = ("Photos are stand-ins for this demo. Some are staged, and any taken by someone "
              "else are credited beside the photo. The dates shown are the made-up inspection "
              "dates, not the day each photo was taken.")

RATINGS = {5: "Excellent", 4: "Good", 3: "Fair", 2: "Poor", 1: "Unsafe"}
LABELS = ["Normal wear", "Damage", "Maintenance"]
AI_MODEL = "claude-opus-5-6"
