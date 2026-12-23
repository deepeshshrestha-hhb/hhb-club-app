"""
Age Ordering Game (Christmas Day 2026): data/age_game_2026.json

A private party game, not a club feature (see routes/age_game_routes.py).
Ayush sorts the ladies and Prakriti sorts the men, oldest first, on their
phones while the TV shows every move. Submitting locks the list and scores it.

Only the correct ORDER lives here, never the dates of birth. Neither the order
nor a score is sent to any browser before the player submits.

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

# "answer" is oldest first. Source: "Glasgow Gang DOBs.xlsx" in Deepesh's Drive.
# PLACEHOLDER POSITIONS: Birendra, Anu and Pujan had dummy dates on 2026-12-23.
PLAYERS = {
    "ayush": {
        "name": "Ayush", "group": "the ladies",
        "answer": [
            "Anjana Dahal", "Bandana Bhattarai", "Saroja Aryal", "Anu Shrestha", "Utsheela Pradhan",
            "Taptika Bhandari", "Pratima Poudel", "Archana Karna", "Pujan Rai",
        ],
    },
    "prakriti": {
        "name": "Prakriti", "group": "the men",
        "answer": [
            "Keshav Bhattarai", "Keshav Dahal", "Ram Aryal", "Birendra Shrestha", "Kalyan Bhandari",
            "Barun Lal", "Pankaj Shah", "Deepak Subedi", "Deepesh Shrestha",
        ],
    },
}

# The TV takes about 6s (static/js/age_game_tv.js) to tick off the answers.
# The phone gets the score only after this long, so it can't spoil it.
PHONE_RESULT_DELAY = 8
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
    for pid, player in PLAYERS.items():
        # Start afresh if the list of people has changed since it was saved.
        if sorted(data.get(pid, {}).get("order", [])) != sorted(player["answer"]):
            data[pid] = _new_game(pid)
    return data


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
            "result": score(pid, game["order"]) if game["submitted_at"] else None}


def _tv_state(data: dict) -> dict:
    state = {"players": {pid: _player_state(data, pid) for pid in PLAYERS}, "answers": None}
    if data["show_answers"]:
        state["answers"] = {pid: p["answer"] for pid, p in PLAYERS.items()}
    return state


def _phone_state(data: dict, pid: str, phone) -> dict:
    game, state = data[pid], _player_state(data, pid)
    state["mine"] = bool(phone) and game["phone"] == phone
    if state["submitted"] and time.time() - game["submitted_at"] < PHONE_RESULT_DELAY:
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
        if (not isinstance(order, list) or not all(isinstance(n, str) for n in order)
                or sorted(order) != sorted(PLAYERS[pid]["answer"])):
            return None, "That list doesn't look right. Reload the page."
        if submit:
            game["submitted_at"] = time.time()
        if submit or order != game["order"]:
            game["order"] = order
            _save(data)
        return _phone_state(data, pid, phone), None


def host_action(action: str, pid=None) -> tuple:
    """Host controls: reset one player, or show/hide the right order."""
    with _lock:
        data = _load()
        if action == "reset" and pid in PLAYERS:
            data[pid] = _new_game(pid)
            data["show_answers"] = False
        elif action == "show" and all(data[p]["submitted_at"] for p in PLAYERS):
            data["show_answers"] = True
        elif action == "show":
            return None, "Both players need to submit first."
        elif action == "hide":
            data["show_answers"] = False
        else:
            return None, "That isn't possible right now."
        _save(data)
        return _tv_state(data), None
