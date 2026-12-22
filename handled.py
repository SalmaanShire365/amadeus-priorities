"""Owner-done tracking for items.

Stable keys, mark actions, and a view for the dashboard.
No model calls.
"""
import hashlib
import re
import engine


def key(item):
    """Stable id for an item: sha1 of title + all source evidence."""
    parts = [item.get("title", "") or ""]
    for s in item.get("sources") or []:
        parts.append(s.get("evidence", "") or "")
    ev = " ".join(parts)
    ev = " ".join(re.findall(r"[a-z0-9$.,]+", ev.lower()))
    return hashlib.sha1(ev.encode()).hexdigest()[:12]


def item_keys():
    """All item ids currently in state."""
    return [str(it["id"]) for it in engine.state.get("items") or []]


def item_id(key_):
    """Find an item by key (item id). None when it is gone."""
    for it in engine.state.get("items") or []:
        if str(it["id"]) == key_:
            return it
    return None


def view():
    """Handled items with their action records, for the dashboard."""
    actions = engine.state.get("actions") or {}
    items = engine.state.get("items") or []
    return [
        {"item": it, "action": actions.get(str(it["id"]))}
        for it in items
        if str(it["id"]) in actions
    ]


def mark(item_key, action, note=""):
    """Mark an item as done, dismiss, or reopened.

    *done* – owner has dealt with it; stays in handled view.
    *dismiss* – not actionable right now; needs a note explaining why.
    *reopen* – undo a previous done/dismiss.

    Returns True when it was saved, False when nothing changed.
    """
    if action not in ("done", "dismiss", "reopen"):
        return False
    if action == "dismiss" and not (note and note.strip()):
        return False
    item = item_id(item_key)
    if item is None:
        return False
    actions = engine.state.setdefault("actions", {})
    actions[item_key] = {"action": action, "note": note, "at": engine.TODAY.isoformat()}
    engine.save_state()
    return True
