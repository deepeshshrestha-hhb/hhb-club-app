"""Annual Championships 2027 - live pair draw, published from the offline
draw page used at the Annual Dinner (5 Dec 2026).

The 28 players confirmed on Spond for "Championship 2027 Group Matches"
(24 Jan 2027) were split by the Club Rankings into Pool A (top 14) and
Pool B (bottom 14), and each pool into a top-7 half (A1/B1) and a bottom-7
half (A2/B2). Every pair is one player from each half, so the strongest
players never pair together. The draw itself happens in the offline HTML
(Google Drive: Party plans/HHB Club Annual Dinner 2026/
hhb-championships-2027-draw.html); its Publish button opens
/tournaments/championships/2027/publish-draw?d=<draw> on the site, where an
admin confirms it and it is saved here.

Until a scoresheet exists, the 2027 championship page is built from this
draw: the 2026 group schedule (7 teams, 21 matches per pool) mapped onto
the drawn pairs, an all-zero standings table and TBD knockouts. Once a
"HHB Annual Championships - 2027.xlsm" is added, championship_service
reads that instead and this file is no longer used for display.
"""

import base64
import json
import threading
from datetime import datetime
from pathlib import Path

from config import Config
from services import r2_service
from services.spond_service import LOCAL_TZ

DRAW_YEAR = 2027
DATA_PATH = Path(Config.DATA_DIR) / "championship_draw_2027.json"

GROUP_DATE = "24 Jan 2027"
KNOCKOUT_DATE = "31 Jan 2027"

# Halves, in Club Rankings order (from Spond + data/club_rankings.json on
# 30 Nov 2026). The offline draw page carries the same lists.
POOLS = {
    "pool_a": {
        "top": ["Ziad Karamat", "Atul Anand", "Vivek Arora", "Santosh Krishnan",
                "Thomas Jose", "Rukhsar Ahmed", "Sandip Biswas"],
        "bottom": ["Altamash Pervez", "Aahil Ahmed", "Shreya Vargheese", "Zaheer Abbas",
                   "Suraj Suvarna", "Deepesh Shrestha", "Faiyaz Shaik"],
    },
    "pool_b": {
        "top": ["Shaan Suvarna", "Ansh Timalapur", "Rafay Khan", "Prasanna Venkatesan",
                "Hasan Ali", "Jalal Miah", "Mehtab Malik"],
        "bottom": ["Samir Goyal", "Mohammad Tousif", "Vasu Vikram", "Vishal Gupta",
                   "Allah Nawaz Khan", "Asim Khan", "Sengole Gomez"],
    },
}
TEAMS_PER_POOL = 7

# The 2026 Pool A group order, as team numbers 1-7 (team 1 = first pair
# drawn). Every team plays every other once: 21 matches.
SCHEDULE = [
    (1, 2), (3, 4), (5, 6), (7, 2), (1, 6), (3, 5), (7, 4),
    (2, 6), (1, 3), (7, 6), (4, 5), (2, 3), (7, 5), (6, 3),
    (4, 1), (7, 3), (5, 1), (4, 2), (7, 1), (5, 2), (6, 4),
]

RULES = [
    "28 players signed up.",
    "Players are divided into Pool A (14) and Pool B (14) by the Club Rankings.",
    "Each pool is split by ranking into two lists of 7 (A1/A2 and B1/B2). Each team is one A1 player "
    "drawn at random with one A2 player (B1 with B2 in Pool B), forming 7 teams per pool. The draw was "
    "made live at the Annual Dinner & Gala on 5 Dec 2026.",
    "Each team plays one match (of 21 points) against all other teams in the Group Stage: "
    "21 group matches per pool.",
    "At Deuce (20-20) you play on until a team gets a difference of 2 points to win till 29-29, "
    "at which point it's sudden death.",
    "Top 4 teams from each pool's Group Stage compete in knockouts, which will be best of 3 games "
    "(2 Semis, 1 Final and a 3rd Place match).",
    "Three teams finish as Winner, Runner Up and 3rd Place in each pool, so 12 trophies are up for grabs.",
    "All Group Stage games will be played on 24th Jan and all Knockout games on 31st Jan.",
    "If you sign up for this tournament you need to commit your availability for 2 hours on both "
    "24th Jan and 31st Jan.",
]

_lock = threading.Lock()


# Names players go by where it isn't their first name (matches
# player_stats_service.ALIASES, so HHB Score can match them later).
SHORT_NAMES = {"Allah Nawaz Khan": "Nawaz", "Mohammad Tousif": "Tousif", "Altamash Pervez": "Alty"}


def short_name(full):
    """First name, as the 2026 scoresheet names teams ("Vivek / Ziad")."""
    if full in SHORT_NAMES:
        return SHORT_NAMES[full]
    return (full or "").split()[0] if full else ""


def _load():
    if not DATA_PATH.exists():
        return None
    try:
        with open(DATA_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def _save(data):
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATA_PATH.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    tmp.replace(DATA_PATH)
    threading.Thread(target=r2_service.upload_file, args=(DATA_PATH,), daemon=True).start()


def get_draw():
    return _load()


def decode_draw(encoded):
    """The offline page sends the draw as URL-safe base64 JSON:
    {"pool_a": [[top, bottom], ...7], "pool_b": [...]}. Returns
    (draw, None) or (None, error)."""
    try:
        raw = base64.urlsafe_b64decode((encoded or "") + "=" * (-len(encoded or "") % 4))
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return None, "The draw link is damaged - publish it again from the draw page."
    return validate_draw(payload)


def validate_draw(payload):
    """Each pool must be 7 pairs, each pair one top-half and one bottom-half
    player of that pool, everyone used exactly once."""
    if not isinstance(payload, dict):
        return None, "No draw found."
    draw = {}
    for key, halves in POOLS.items():
        pairs = payload.get(key)
        label = "Pool A" if key == "pool_a" else "Pool B"
        if not isinstance(pairs, list) or len(pairs) != TEAMS_PER_POOL:
            return None, f"{label} needs {TEAMS_PER_POOL} pairs."
        tops, bottoms = [], []
        clean = []
        for pair in pairs:
            if not isinstance(pair, list) or len(pair) != 2:
                return None, f"{label} has a malformed pair."
            top, bottom = str(pair[0]).strip(), str(pair[1]).strip()
            if top not in halves["top"] or bottom not in halves["bottom"]:
                return None, f"{label}: {top} / {bottom} isn't one player from each list."
            tops.append(top)
            bottoms.append(bottom)
            clean.append([top, bottom])
        if len(set(tops)) != TEAMS_PER_POOL or len(set(bottoms)) != TEAMS_PER_POOL:
            return None, f"{label} uses a player twice."
        draw[key] = clean
    return draw, None


def publish_draw(draw):
    data = dict(draw)
    data["year"] = DRAW_YEAR
    data["published_at"] = datetime.now(LOCAL_TZ).isoformat(timespec="seconds")
    with _lock:
        _save(data)
    return data


def clear_draw():
    with _lock:
        if DATA_PATH.exists():
            DATA_PATH.unlink()
            threading.Thread(target=r2_service.delete_file, args=(DATA_PATH,), daemon=True).start()


def team_name(pair):
    return f"{short_name(pair[0])} / {short_name(pair[1])}"


def _pool(pairs, name):
    teams = [team_name(p) for p in pairs]
    matches = [{
        "no": i, "date": GROUP_DATE,
        "team1": teams[a - 1], "score1": None,
        "team2": teams[b - 1], "score2": None,
        "winner": "", "margin": None,
    } for i, (a, b) in enumerate(SCHEDULE, start=1)]
    standings = [{
        "rank": i, "team": t, "played": 0, "won": 0, "lost": 0,
        "points": 0, "pf": 0, "pa": 0, "nsd": 0,
    } for i, t in enumerate(teams, start=1)]
    tbd = lambda a, b: {"team1": a, "team1_sets": [], "team2": b, "team2_sets": [], "winner": ""}
    knockouts = {
        "semifinals": [tbd("Group 1st", "Group 4th"), tbd("Group 2nd", "Group 3rd")],
        "final": tbd("Winner SF1", "Winner SF2"),
        "third_place": tbd("Loser SF1", "Loser SF2"),
        "winner": "", "runner_up": "", "third": "",
    }
    return {"name": name, "matches": matches, "standings": standings, "knockouts": knockouts,
            "pairs": [{"team": team_name(p), "players": p} for p in pairs]}


def get_draw_championship(year):
    """Championship dict (same shape as championship_service.get_championship)
    built from the published draw, or None if there isn't one."""
    if year != DRAW_YEAR:
        return None
    data = _load()
    if not data:
        return None
    return {
        "year": year,
        "title": f"HHB Annual Championships {year}",
        "important_dates": [{"label": "Group Games", "date": GROUP_DATE},
                            {"label": "Knockouts", "date": KNOCKOUT_DATE}],
        "rules": RULES,
        "pool_a": _pool(data["pool_a"], "Pool A"),
        "pool_b": _pool(data["pool_b"], "Pool B"),
        "is_draw_only": True,
        "published_at": data.get("published_at"),
    }
