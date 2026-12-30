"""Move-in and move-out inspection tool. Start it with: python app.py

To start with nothing entered: python app.py --empty
"""
import base64
import os
import socket
import sys
from concurrent.futures import ThreadPoolExecutor

from flask import Flask, Response, abort, redirect, render_template, request, send_from_directory, url_for

EMPTY = "--empty" in sys.argv
if EMPTY:  # keep a blank inspection in its own folder, so the other one is untouched
    os.environ["INSPECTION_FOLDER"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inspection_empty")

import config
import storage
from compare import compare, has_new_note, is_urgent
from labels import suggest_label
from photo_check import STATUS_TEXT, check_retake, cross_check
from record import RecordError, by_room, load_move_in, read_rating
from voice_notes import read_voice_note

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024
PORT = 5000


def build_items():
    """Join the move-in record, the saved move-out and the comparison, one dict per item.

    The Excel file is read every time, so a new row shows up on refresh.
    """
    entries = storage.load()
    items = []
    for item in load_move_in(config.RECORD_FILE):
        entry = entries.get(item["id"], {})
        move_out = entry.get("move_out")
        result, explanation = compare(item, move_out)
        new_note = has_new_note(item, move_out, result)
        photo_check = entry.get("photo_check")
        photo_flag = bool(photo_check) and photo_check["status"] != "agrees"
        items.append({
            **item,
            "move_out": move_out,
            "result": result,
            "explanation": explanation,
            "urgent": is_urgent(move_out),
            "new_note": new_note,
            "can_label": result == "worse" or new_note,
            "show": result not in ("same", "not_entered") or new_note or photo_flag,
            "suggestion": entry.get("suggestion"),
            "retake": entry.get("retake"),
            "photo_check": photo_check,
            "photo_flag": photo_flag,
            "photo_credits": entry.get("photo_credits", {}),
            "final_label": entry.get("final_label"),
            "move_in_photo": storage.photo_path(entries, item["id"], "move_in"),
            "move_out_photo": storage.photo_path(entries, item["id"], "move_out"),
        })
    return items


def count(items):
    results = [i["result"] for i in items]
    totals = {name: results.count(name) for name in ("worse", "better", "same", "cant_compare", "not_entered")}
    totals["to_label"] = sum(i["result"] == "worse" and not i["final_label"] for i in items)
    totals["new_note"] = sum(i["new_note"] for i in items)
    return totals


@app.context_processor
def shared():
    return {"config": config, "phone_address": phone_address(), "photo_url": photo_url,
            "photo_status": STATUS_TEXT}


@app.errorhandler(RecordError)
def record_problem(error):
    return render_template("problem.html", message=str(error)), 500


# Step 1: the move-in record, by room
@app.get("/")
def home():
    items = build_items()
    return render_template("home.html", rooms=by_room(items), totals=count(items))


# Step 2: enter one room's move-out on a phone
@app.route("/room/<int:number>", methods=["GET", "POST"])
def room(number):
    rooms = list(by_room(build_items()).items())
    if number >= len(rooms):
        abort(404)
    name, items = rooms[number]
    problems = {}
    if request.method == "POST":
        with storage.lock:
            entries = storage.load()
            for item in items:
                key = item["id"]
                # A page opened before the item was added doesn't have its fields.
                if f"note_{key}" not in request.form:
                    continue
                storage.save_move_out(entries, key, read_rating(request.form.get(f"rating_{key}", "")),
                                      request.form[f"note_{key}"].strip())
                for when in ("move_in", "move_out"):
                    if f"{when}_credit_{key}" in request.form:
                        storage.save_credit(entries, key, when, request.form[f"{when}_credit_{key}"])
                    upload = request.files.get(f"{when}_photo_{key}")
                    if upload and upload.filename:
                        try:
                            storage.save_photo(entries, key, when, upload)
                        except storage.PhotoError as error:
                            problems[key] = str(error)
            storage.save(entries)
        if not problems:
            return redirect(url_for("room", number=number, saved=1))
        rooms = list(by_room(build_items()).items())
        name, items = rooms[number]
    return render_template("room.html", rooms=dict(rooms), name=name, items=items, number=number, room_count=len(rooms),
                           problems=problems, saved=request.args.get("saved"),
                           unchecked=sum(needs_retake_check(i) for i in items))


# Extra: spoken words become a rating and a note. The page fills them in, and nothing is saved here.
@app.post("/voice-note/<item_id>")
def voice_note(item_id):
    item = next((i for i in build_items() if i["id"] == item_id), None)
    if not item:
        abort(404)
    return read_voice_note(f"{item['room']}: {item['name']}", request.form.get("words", "")[:2000])


# Extra: AI looks at the photos. It is a second opinion and never changes a rating or label.
def needs_retake_check(item):
    return bool(item["move_out_photo"]) and (item["retake"] or {}).get("status") in (None, "not_checked")


def needs_cross_check(item):
    return (item["result"] != "not_entered" and bool(item["move_out_photo"])
            and (item["photo_check"] or {}).get("status") in (None, "not_checked"))


def run_photo_job(todo, name, job):
    """Run one AI photo job on several items, then save each answer under name."""
    with ThreadPoolExecutor(max_workers=6) as pool:
        answers = list(pool.map(job, todo))
    with storage.lock:
        entries = storage.load()
        for item, answer in zip(todo, answers):
            same_photos = all(storage.photo_path(entries, item["id"], when) == item[f"{when}_photo"]
                              for when in ("move_in", "move_out"))
            # Skip it if a photo or the note was changed while the AI was looking.
            if same_photos and entries.get(item["id"], {}).get("move_out") == item["move_out"]:
                entries[item["id"]][name] = answer
        storage.save(entries)


@app.post("/room/<int:number>/check-photos")
def check_photos(number):
    """During the walkthrough: is each new photo good enough, or is a retake needed?"""
    rooms = list(by_room(build_items()).values())
    if number >= len(rooms):
        abort(404)
    run_photo_job([i for i in rooms[number] if needs_retake_check(i)], "retake",
                  lambda i: check_retake(f"{i['room']}: {i['name']}", i["move_in_photo"], i["move_out_photo"]))
    return redirect(url_for("room", number=number))


@app.post("/cross-check")
def cross_check_photos():
    """At the desk: compare each pair of photos, then compare that with the note."""
    run_photo_job([i for i in build_items() if needs_cross_check(i)], "photo_check",
                  lambda i: cross_check(f"{i['room']}: {i['name']}", i["move_in_photo"], i["move_out_photo"],
                                        i["move_out"]["note"]))
    return redirect(url_for("review"))


# Step 3: what changed, with suggested labels a person can change
@app.get("/review")
def review():
    items = build_items()
    waiting = sum(i["result"] == "worse" and (i["suggestion"] or {}).get("status") in (None, "not_checked")
                  for i in items)
    return render_template("review.html", rooms=by_room(items), items=items, totals=count(items), waiting=waiting,
                           photos_waiting=sum(needs_cross_check(i) for i in items))


@app.post("/suggest")
def suggest():
    """Ask the AI about every worse item that has no suggestion yet, six at a time."""
    todo = [i for i in build_items()
            if i["result"] == "worse" and (i["suggestion"] or {}).get("status") in (None, "not_checked")]

    def ask(item):
        return suggest_label(item["name"], item["age"], item["rating"], item["move_out"]["rating"],
                             item["note"], item["move_out"]["note"])

    with ThreadPoolExecutor(max_workers=6) as pool:
        answers = list(pool.map(ask, todo))
    with storage.lock:
        entries = storage.load()
        for item, answer in zip(todo, answers):
            entry = entries.get(item["id"], {})
            if entry.get("move_out") == item["move_out"]:  # skip if it was edited while the AI was thinking
                entry["suggestion"] = answer
        storage.save(entries)
    return redirect(url_for("review"))


@app.post("/label/<item_id>")
def label(item_id):
    """Save the label the person chose. The AI's suggestion is kept separately."""
    choice = request.form.get("label", "")
    item = next((i for i in build_items() if i["id"] == item_id), None)
    if not item or not item["can_label"] or choice not in config.LABELS + [""]:
        abort(400)
    with storage.lock:
        entries = storage.load()
        entries[item_id]["final_label"] = choice or None
        storage.save(entries)
    return redirect(url_for("review") + f"#item{item_id}")


# Step 4: the finished report
def photo_url(path):
    return url_for("photo", name=path.name)


def render_report(photo_source, saved_copy):
    items = build_items()
    return render_template("report.html", rooms=by_room(items), items=items, totals=count(items),
                           photo_source=photo_source, saved_copy=saved_copy)


@app.get("/report")
def report():
    return render_report(photo_url, saved_copy=False)


@app.get("/report/download")
def download_report():
    """One web page with the photos inside it, ready to add to the repo."""
    page = render_report(lambda path: "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode(),
                         saved_copy=True)
    return Response(page, mimetype="text/html",
                    headers={"Content-Disposition": "attachment; filename=inspection-report.html"})


@app.get("/photos/<name>")
def photo(name):
    return send_from_directory(storage.PHOTO_FOLDER, name)


@app.template_global()
def stylesheet():
    return (config.HERE / "static" / "style.css").read_text(encoding="utf-8")


def phone_address():
    """This computer's address on the Wi-Fi. No data is sent to find it."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 80))
            return f"http://{s.getsockname()[0]}:{PORT}"
        except OSError:
            return ""


if __name__ == "__main__":
    if not EMPTY and storage.open_saved_inspection():
        print("\n  Opened the saved inspection that comes with the tool. You can edit it.")
    print(f"\n  On this computer:        http://localhost:{PORT}")
    print(f"  On a phone, same Wi-Fi:  {phone_address() or 'not found'}\n")
    app.run(host="0.0.0.0", port=PORT)
