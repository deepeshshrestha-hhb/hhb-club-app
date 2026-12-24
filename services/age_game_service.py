"""
Age Ordering Game (Christmas Day 2026): data/age_game_2026.json

A private party game, not a club feature (see routes/age_game_routes.py).
Ayush sorts the ladies and Prakriti sorts the men, oldest first, on their
phones while the TV shows every move. The host starts a timer once both phones
have joined; submitting, or running out of time, locks a list. Once both are in, the host reveals the two scores together.

Only the correct ORDER lives here, never the dates of birth. Neither the order
nor a score is sent to any browser, the host's included, before the reveal.

Storage follows daiquiri_vote_service.py (lock, atomic save, R2 copy), except
that R2 uploads are batched because every single move is saved.
"""
import json
import threading
import time
from pathlib import Path

from config import Config
from services import r2_service

PASS_MARK = 40  # percent, so 4 of 9
DEFAULT_MINUTES = 3  # the host can change it on the TV page
MIN_MINUTES, MAX_MINUTES = 1, 30
GRACE = 1  # seconds after 0:00 for a last move still on its way from a phone

# "answer" is oldest first. Source: "Glasgow Gang DOBs.xlsx" in Deepesh's Drive.
PLAYERS = {
    "ayush": {
        "name": "Ayush", "group": "the ladies",
        "answer": [
            "Anu Shrestha", "Anjana Dahal", "Bandana Bhattarai", "Saroja Aryal", "Pujan Rai",
            "Utsheela Pradhan", "Taptika Bhandari", "Pratima Poudel", "Archana Karna",
        ],
    },
    "prakriti": {
        "name": "Prakriti", "group": "the men",
        "answer": [
            "Birendra Shrestha", "Keshav Bhattarai", "Keshav Dahal", "Ram Aryal", "Kalyan Bhandari",
            "Barun Lal", "Pankaj Shah", "Deepak Subedi", "Deepesh Shrestha",
        ],
    },
}

# The TV takes about 13s (static/js/age_game_tv.js) from the reveal to the scores.
# Phones get theirs only after this long, so they can't spoil it.
PHONE_RESULT_DELAY = 15
UPLOAD_EVERY = 10  # seconds

DATA_PATH = Path(Config.DATA_DIR) / "age_game_2026.json"

_lock = threading.Lock()
_upload_lock = threading.Lock()
_upload_pending = False


def _new_game(pid: str) -> dict:
    return {"phone": None, "order": sorted(PLAYERS[pid]["answer"]), "submitted_at": None}


def _load() -> dict:
    data = {}
    if DATA_PATH.exists():
        try:
            with open(DATA_PATH, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
    data.setdefault("show_answers", False)
    data.setdefault("revealed_at", None)
    data.setdefault("ends_at", None)
    data.setdefault("minutes", DEFAULT_MINUTES)
    for pid, player in PLAYERS.items():
        # Start afresh if the list of people has changed since it was saved.
        if sorted(data.get(pid, {}).get("order", [])) != sorted(player["answer"]):
            data[pid] = _new_game(pid)
        # Out of time: whatever they have is their answer.
        if data["ends_at"] and not data[pid]["submitted_at"] and time.time() > data["ends_at"] + GRACE:
            data[pid]["submitted_at"] = data["ends_at"] + GRACE
    return data


def _time_left(data: dict):
    """Seconds on the clock, or None if the host hasn't started it."""
    return max(0, round(data["ends_at"] - time.time(), 2)) if data["ends_at"] else None


def _upload():
    global _upload_pending
    with _upload_lock:
        _upload_pending = False
        r2_service.upload_file(DATA_PATH)


def _save(data: dict):
    global _upload_pending
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATA_PATH.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    tmp.replace(DATA_PATH)
    if not _upload_pending:
        _upload_pending = True
        timer = threading.Timer(UPLOAD_EVERY, _upload)
        timer.daemon = True
        timer.start()


def score(pid: str, order: list) -> dict:
    """Which spots are right, and the percentage. 4 of 9 is the lowest pass."""
    spots = [a == b for a, b in zip(order, PLAYERS[pid]["answer"])]
    exact = 100 * sum(spots) / len(spots)
    return {"spots": spots, "correct": sum(spots), "total": len(spots),
            "percent": round(exact), "passed": exact >= PASS_MARK}


def _player_state(data: dict, pid: str) -> dict:
    game = data[pid]
    return {"started": bool(game["phone"]), "order": game["order"],
            "submitted": bool(game["submitted_at"]),
            "timed_out": bool(game["submitted_at"] and data["ends_at"] and game["submitted_at"] > data["ends_at"]),
            "result": score(pid, game["order"]) if data["revealed_at"] else None}


def _tv_state(data: dict) -> dict:
    state = {"players": {pid: _player_state(data, pid) for pid in PLAYERS},
             "time_left": _time_left(data), "minutes": data["minutes"], "revealed": bool(data["revealed_at"]), "answers": None}
    if data["show_answers"]:
        state["answers"] = {pid: p["answer"] for pid, p in PLAYERS.items()}
    return state


def _phone_state(data: dict, pid: str, phone) -> dict:
    game, state = data[pid], _player_state(data, pid)
    state["mine"] = bool(phone) and game["phone"] == phone
    state["time_left"] = _time_left(data)
    if data["revealed_at"] and time.time() - data["revealed_at"] < PHONE_RESULT_DELAY:
        state["result"] = None
    return state


def get_tv_state() -> dict:
    with _lock:
        return _tv_state(_load())


def get_phone_state(pid: str, phone) -> dict:
    with _lock:
        return _phone_state(_load(), pid, phone)


def start(pid: str, phone: str) -> tuple:
    """The first phone to tap Start gets the list. Returns (state, error)."""
    with _lock:
        data = _load()
        if data[pid]["phone"] not in (None, phone):
            return None, "Another phone is already playing as " + PLAYERS[pid]["name"] + "."
        if data[pid]["phone"] is None:
            data[pid]["phone"] = phone
            _save(data)
        return _phone_state(data, pid, phone), None


def update(pid: str, phone: str, order, submit=False) -> tuple:
    """Save the player's current order, and lock it in if they're submitting."""
    with _lock:
        data = _load()
        game = data[pid]
        if game["phone"] != phone:
            return None, "This phone isn't playing. Ask the host to reset your game."
        if game["submitted_at"]:
            return None, "Your answer is already in."
        if not data["ends_at"]:
            return None, "Wait for the host to start the timer."
        if (not isinstance(order, list) or not all(isinstance(n, str) for n in order)
                or sorted(order) != sorted(PLAYERS[pid]["answer"])):
            return None, "That list doesn't look right. Reload the page."
        if submit:
            game["submitted_at"] = time.time()
        if submit or order != game["order"]:
            game["order"] = order
            _save(data)
        return _phone_state(data, pid, phone), None


def host_action(action: str, pid=None, minutes=None) -> tuple:
    """Host controls: set the minutes, start the timer, reveal both scores, show/hide the right order, reset one player."""
    with _lock:
        data = _load()
        if action in ("minutes", "start") and minutes is not None and not data["ends_at"]:
            if type(minutes) not in (int, float) or not MIN_MINUTES <= minutes <= MAX_MINUTES:
                return None, f"Choose between {MIN_MINUTES} and {MAX_MINUTES} minutes."
            data["minutes"] = minutes
        if action == "minutes" and (not data["ends_at"] or minutes == data["minutes"]):
            pass  # set above, or already what the running clock was started with
        elif action == "reset" and pid in PLAYERS:
            data[pid] = _new_game(pid)
            data["show_answers"] = False
            data["revealed_at"] = None
            data["ends_at"] = None  # the clock starts again once they're back
        elif action == "start" and not all(data[p]["phone"] for p in PLAYERS):
            return None, "Both players need to join first."
        elif action == "start" and not data["ends_at"]:
            data["ends_at"] = time.time() + data["minutes"] * 60
        elif action == "reveal" and not all(data[p]["submitted_at"] for p in PLAYERS):
            return None, "Both players need to submit first."
        elif action == "reveal" and not data["revealed_at"]:
            data["revealed_at"] = time.time()
        elif action == "show" and data["revealed_at"]:
            data["show_answers"] = True
        elif action == "hide":
            data["show_answers"] = False
        else:
            return None, "That isn't possible right now."
        _save(data)
        return _tv_state(data), None
