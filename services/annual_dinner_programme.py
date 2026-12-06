"""Programme & menu for the HHB Annual Dinner & Gala 2026 (/annual-dinner/programme).

The one place to edit the running order and the menu. Each slot's time is
24-hour "HH:MM" UK time on the event day; the page shows it as "5:00 pm" and
uses it to mark the current slot as "Now" while the event is on.

highlight=True gives a slot the gold "key moment" accent. link names a file in
static/annual_dinner_2026/ (the slides or the finished game, kept as a record
of the night); the page only shows the link once that file exists. href is
a site page to link to instead (e.g. the Championships 2027 draw). Keep "Surprise Game"
exactly as it is: no sub-line, icon or hint about what it is.
"""

from pathlib import Path

EVENT_DAY = "2026-12-05"  # UK time; GMT in December, so no offset to worry about

SCHEDULE = [
    # As it actually ran on the night (updated 6 Dec 2026). Food arrived late,
    # so the planned 5 pm arrivals & snacks slot was dropped and snacks were
    # served with dinner.
    {"time": "18:00", "title": "Welcome by host", "lead": "Rukhsar", "mins": 5},
    {"time": "18:05", "title": "HHB Club - 2026 round up",
     "sub": "Tournaments, website, annual holiday, annual picnic", "lead": "Deepesh", "mins": 10},
    {"time": "18:15", "title": "Song Performance 1", "sub": "“Tu Thodi Der Hor”",
     "lead": "Rukhsar", "mins": 5},
    {"time": "18:20", "title": "Awards ceremony", "sub": "Tournament Trophies",
     "lead": "Deepesh", "mins": 10, "highlight": True, "link": "awards-tournament-trophies.html"},
    {"time": "18:30", "title": "Under-12s game", "lead": "Deepesh", "mins": 15},
    {"time": "18:45", "title": "Poetry Recital", "lead": "Nawaz", "mins": 5},
    {"time": "18:50", "title": "Awards ceremony", "sub": "Special Awards 1",
     "lead": "Deepesh", "mins": 5, "highlight": True, "link": "awards-special-1.html"},
    {"time": "18:55", "title": "Teens game", "lead": "Deepesh", "mins": 15,
     "link": "acronym-faceoff.html", "link_label": "See the result"},
    {"time": "19:10", "title": "Song Performance 2", "sub": "“Kyon Chalti Hai Pawan”",
     "lead": "Deepesh", "mins": 5},
    {"time": "19:15", "title": "Awards ceremony", "sub": "Special Awards 2",
     "lead": "Deepesh", "mins": 5, "highlight": True, "link": "awards-special-2.html"},
    {"time": "19:20", "title": "Song Performance 3", "sub": "“Jab Koi Baat Bigad Jaye”",
     "lead": "Zaheer", "mins": 5},
    {"time": "19:25", "title": "Dinner served", "sub": "With the snacks, which arrived late",
     "lead": "Zaheer", "mins": 45, "highlight": True},
    {"time": "20:10", "title": "Dessert, music and mingling", "lead": "Everybody", "mins": 15},
    {"time": "20:25", "title": "Family Fortunes (Top 10)", "lead": "Deepesh", "mins": 20,
     "link": "top10-game.html", "link_label": "See the result"},
    {"time": "20:45", "title": "Awards ceremony", "sub": "Special Awards 3",
     "lead": "Deepesh", "mins": 5, "highlight": True, "link": "awards-special-3.html"},
    {"time": "20:50", "title": "Annual Championships 2027 Draw", "lead": "Deepesh", "mins": 10,
     "href": "/tournaments/championships/2027", "link_label": "See the Championships 2027 pairs"},
    {"time": "21:00", "title": "Surprise Game", "lead": "Deepesh", "mins": 15, "highlight": True,
     "link": "surprise-game.html", "link_label": "See the result"},
    {"time": "21:15", "title": "Closing Thanks and Group Photos", "lead": "Rukhsar/Deepesh", "mins": 15},
    {"time": "21:30", "title": "Close", "end": True},
]

# (name, vegetarian)
MENU = [
    {"course": "Starters", "icon": "🥗", "items": [
        ("Chicken Roast", False), ("Dahi Bara", True), ("Aloo Tikki", True)]},
    {"course": "Mains", "icon": "🍛", "items": [
        ("Lamb Qorma", False), ("Chicken Pulao", False), ("Palak Paneer", True),
        ("Tadka Daal", True), ("Naan", True)]},
    {"course": "Desserts", "icon": "🍰", "items": [
        ("Kheer", True), ("Chocolate Cake", False), ("Vanilla Cake", False)]},
]


def _display_time(hhmm: str) -> str:
    h, m = (int(x) for x in hhmm.split(":"))
    return f"{(h - 1) % 12 + 1}:{m:02d} {'am' if h < 12 else 'pm'}"


ARCHIVE_DIR = Path(__file__).resolve().parent.parent / "static" / "annual_dinner_2026"


def get_schedule() -> list[dict]:
    """Slots with a display time, a UTC ISO start (for the "Now" marker) and,
    where its file is in place, a link to that slot's slides or game result."""
    out = []
    for s in SCHEDULE:
        slot = {**s, "display_time": _display_time(s["time"]),
                "start_iso": f"{EVENT_DAY}T{s['time']}:00+00:00"}
        if s.get("link") and not (ARCHIVE_DIR / s["link"]).is_file():
            slot.pop("link")
        out.append(slot)
    return out


def get_menu() -> list[dict]:
    return MENU
