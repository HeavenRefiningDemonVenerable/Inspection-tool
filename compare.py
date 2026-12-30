"""Step 3, first half: find what changed. Plain rules, no AI."""
import re


def compare(item, move_out):
    """Return (result, explanation) for one item.

    result is one of: not_entered, cant_compare, worse, better, same
    """
    if not move_out:
        return "not_entered", "Move-out has not been entered yet."
    before, after = item["rating"], move_out.get("rating")
    if before is None and after is None:
        return "cant_compare", "Both ratings are missing."
    if before is None:
        return "cant_compare", item.get("rating_problem") or "There is no move-in rating."
    if after is None:
        return "cant_compare", "There is no move-out rating."
    if after < before:
        return "worse", f"Rating went from {before} to {after}."
    if after > before:
        return "better", f"Rating went from {before} to {after}."
    return "same", f"Rated {before} both times."


def words(text):
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def has_new_note(item, move_out, result):
    """Same rating, but the move-out note uses words the move-in note didn't.

    This is a prompt to look, not a finding. It catches a new chip that did
    not change the rating.
    """
    return result == "same" and bool(words(move_out.get("note")) - words(item["note"]))


def is_urgent(move_out):
    """A move-out rating of 1 means unsafe, whatever the label is."""
    return bool(move_out) and move_out.get("rating") == 1
