"""
"Daiquiri with Deepesh" Rapid Fire vote (Christmas Day 2026):
data/daiquiri_vote_2026.json

A private party game, not a club feature (see routes/daiquiri_routes.py).
Guests scan a QR code on the TV and pick Prakriti or Ayush on their phones; the
host closes voting and reveals the winner from the TV page.

One vote per phone, keyed by a random cookie id, changeable until voting
closes. The split is never sent to any browser - the host's included, since
that screen is on the TV - until the host reveals it.

Storage follows christmas_dinner_service.py: a lock around every
read-modify-write, an atomic save and a background R2 upload.
"""
import json
import threading
import time
from pathlib import Path

from config import Config
from services import r2_service

CONTESTANTS = [
    {"id": "prakriti", "name": "Prakriti", "full_name": "Prakriti Rizal", "role": "Our favourite Buhari"},
    {"id": "ayush", "name": "Ayush", "full_name": "Ayush Adhikari", "role": "Our dashing Jwai"},
]
IDS = [c["id"] for c in CONTESTANTS]

# The TV takes about 14s (static/js/daiquiri_tv.js) to build up to the crown.
# Phones get the result only after this long, so they can't spoil it.
PHONE_REVEAL_DELAY = 18

DATA_PATH = Path(Config.DATA_DIR) / "daiquiri_vote_2026.json"

_lock = threading.Lock()
_upload_lock = threading.Lock()


def _load() -> dict:
    data = {}
    if DATA_PATH.exists():
        try:
            with open(DATA_PATH, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
    data.setdefault("status", "open")  # open -> closed -> revealed
    data.setdefault("revealed_at", None)
    data.setdefault("votes", {})
    return data


def _upload():
    # One at a time, so in a burst of votes an older copy can't land last.
    with _upload_lock:
        r2_service.upload_file(DATA_PATH)


def _save(data: dict):
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATA_PATH.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    tmp.replace(DATA_PATH)
    threading.Thread(target=_upload, daemon=True).start()


def compute_results(votes: dict) -> dict:
    """Percentages (one decimal, always totalling 100) and the winner(s).
    A tie returns both ids. No vote counts: only percentages are ever shown."""
    counts = [sum(1 for v in votes.values() if v == i) for i in IDS]
    total = sum(counts)
    first = round(100 * counts[0] / total, 1) if total else 0.0
    percent = {IDS[0]: first, IDS[1]: round(100 - first, 1) if total else 0.0}
    winners = [i for i, c in zip(IDS, counts) if total and c == max(counts)]
    return {"percent": percent, "winners": winners}


def _state(data: dict, voter=None, is_admin=False) -> dict:
    results = None
    if data["status"] == "revealed" and (
            is_admin or time.time() - (data["revealed_at"] or 0) >= PHONE_REVEAL_DELAY):
        results = compute_results(data["votes"])
    return {
        "status": data["status"],
        "total": len(data["votes"]),
        "my_vote": data["votes"].get(voter) if voter else None,
        "results": results,
    }


def get_state(voter=None, is_admin=False) -> dict:
    with _lock:
        return _state(_load(), voter, is_admin)


def cast_vote(voter: str, choice) -> tuple:
    """Record or change this phone's vote. Returns (state, None) or (None, error)."""
    if choice not in IDS:
        return None, "Please pick Prakriti or Ayush."
    with _lock:
        data = _load()
        if data["status"] != "open":
            return None, "Voting has closed."
        if data["votes"].get(voter) != choice:
            data["votes"][voter] = choice
            _save(data)
        return _state(data, voter), None


def host_action(action: str) -> tuple:
    """Host controls: close, reopen, reveal, reset. Returns (state, error)."""
    with _lock:
        data = _load()
        status = data["status"]
        if action == "close" and status == "open":
            if not data["votes"]:
                return None, "No votes yet."
            data["status"] = "closed"
        elif action == "reopen" and status == "closed":
            data["status"] = "open"
        elif action == "reveal" and status == "closed":
            data["status"] = "revealed"
            data["revealed_at"] = time.time()
        elif action == "reset":
            data = {"status": "open", "revealed_at": None, "votes": {}}
        else:
            return None, "That isn't possible right now."
        _save(data)
        return _state(data, is_admin=True), None
