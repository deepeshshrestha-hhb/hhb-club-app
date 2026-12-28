"""
February Group Holiday 2027: data/holiday_feb2027.json

A private, unlisted availability poll for a group of 9 families (not a club
feature - nothing on the site links to it; see routes/holiday_routes.py).
Each family says whether they can make each candidate date option and how
many people would come, so the group can pick the option with the most people
(at least MIN_FAMILIES families and MIN_PEOPLE people on the same option
for it to go ahead).

Storage follows vote_service.py's JSON pattern: one record per family keyed
by family name (resubmitting overwrites in place), a lock around every
read-modify-write, and a backgrounded R2 upload. data/ is already an R2
synced prefix, so the file is pulled back down on every startup.
"""
import json
import threading
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from config import Config
from services import r2_service
from services.spond_service import LOCAL_TZ

# ---- Config (edit here) ---------------------------------------------------

# Unlisted URL: /holiday/<HOLIDAY_ID>-<HOLIDAY_SLUG>. HOLIDAY_ID names the
# trip (reuse this page for the next one by changing it, the options and
# DATA_PATH); the slug is the secret part. Changing
# it retires the old link immediately (any other slug 404s).
HOLIDAY_ID = "feb-2027"
HOLIDAY_SLUG = "jzxhburk8"
HOLIDAY_TITLE = "February Group Holiday 2027"

# Absolute site URL for Open Graph tags. Hardcoded rather than built from the
# request, because requests reach Render via the Cloudflare Worker proxy and
# Flask would otherwise build hhb-club.onrender.com links.
SITE_URL = "https://www.hhbclub.co.uk"

WEEKENDS = [
    # One option or several: with a single entry the page drops the
    # "which option" wording and the leading/tied badges.
    {
        "key": "wk1",
        "name": "February mid-term break",
        "dates": "Sat 13 – Tue 16 February 2027",
        "nights": "3 nights: Sat 13, Sun 14 & Mon 15 · take Monday off, home on Tuesday",
        "short": "Sat 13 – Tue 16",
        "label": "",
    },
]

FAMILIES = [
    "Barun Lal and family",
    "Birendra Shrestha and family",
    "Deepak Subedi and family",
    "Deepesh Shrestha and family",
    "Kalyan Bhandari and family",
    "Keshav Bhattarai and family",
    "Keshav Dahal and family",
    "Pujan Rai and family",
    "Ram Aryal and family",
]

# Both needed on the same option for the holiday to go ahead.
MIN_FAMILIES = 3
MIN_PEOPLE = 10
MAX_PER_FAMILY = 15    # upper bound on "number of people" per family/option
NOTE_MAX = 200

# Accommodation (None hides the section): Real Farms' 5 cottages around the
# Stables Courtyard. Costs aren't set here: an admin
# enters the quote on the page (set_booking), which also opens the
# per-family "commit to pay" ticks.
ACCOMMODATION = {
    # Browser tab and link preview (Messenger/WhatsApp) once the place is booked.
    "link_title": "Feb 2027 – Real Farms Holiday",
    "link_description": "Sat 13 – Tue 16 February 2027: who's staying where, costs and payments",
    "name": "Kirkwood – Real Farms",
    "area": "Dalton, near Lockerbie, Dumfriesshire DG11 1DH",
    "url": "https://realfarms.co.uk/stay/cottage-options",
    "map_url": "https://www.google.com/maps/search/?api=1&query=Kirkwood%2C+Dalton%2C+Lockerbie+DG11+1DH",
    # Images under static/ (shown as thumbnails that open in a pop-up).
    "photo": "img/holiday/realfarms_courtyard.jpg",
    "plan_image": "img/holiday/feb-2027-final-cottage-plan.png",
    # The final room plan. "who" is (people, bed). Cottage is NOT the same as
    # paying family: e.g. Hazel and Ojal pay with Barun, Unnabh with Deepesh.
    # Shares come from the families' responses, never from this table.
    "cottages": [
        {"name": "Otter", "sleeps": 6, "people": 5,
         "who": [("Ankita and Khima", "double"), ("Keshav D and Anjana", "twin"), ("Pujan", "twin")],
         "extra": "Large upstairs living & dining room: our gathering spot"},
        {"name": "Hare", "sleeps": 5, "people": 5,
         "who": [("Barun and Archana", "double"), ("Ram and Saroja", "twin"), ("Aama", "single")]},
        {"name": "Fox", "sleeps": 4, "people": 4,
         "who": [("Deepesh and Utsheela", "double"), ("Deelisha and Hazel", "twin")]},
        {"name": "Roe Deer", "sleeps": 4, "people": 4,
         "who": [("Kalyan and Taptika", "double"), ("Nishad and Aarabh", "twin")]},
        {"name": "Red Squirrel", "sleeps": 3, "sleeps_extra": "+ sofa bed + floor mattress", "people": 5,
         "who": [("Deepak and Pratima", "double"), ("Ojal", "single"), ("Ava", "sofa bed"),
                 ("Unnabh", "IKEA mattress we bring")]},
    ],
    "plan_note": "Real Farms confirmed the Red Squirrel sofa bed is suitable for 1 person. "
                 "The £15 charge includes linen and towels.",
    "highlights": [
        "All 5 cottages sit together around the Stables Courtyard.",
        "Shared games room in the courtyard, plus WiFi, laundry and a small children's play area.",
        "Heating, gas and electricity are included (biomass boiler).",
        "A farm estate of about 600 acres, with woodland and cycle trails.",
    ],
    # Shown as a green banner at the top of the Costs card.
    "status": {
        "headline": "Booking secured: the £450 deposit has been paid.",
        "next": "Next: the accommodation payment is due by Sat 2 January 2027.",
    },
    # The group's own deadline. Real Farms agreed 6 Jan; the gap is a buffer, so
    # keep the later date off the page.
    "due_long": "Sat 2 January 2027",
    "due_short": "2 Jan",
    # Charged on top of the quote the admin enters, and split with it.
    "extras": [{"label": "sofa bed, linen and towels", "amount": "15.00"}],
    "terms": [
        "The £450 security deposit has been paid to secure the booking. It's on top of the "
        "accommodation cost (not taken off it) and is refunded after the stay.",
        "The accommodation cost is due by Sat 2 January 2027. It's split equally per person, "
        "across everyone who's coming.",
        "The deposit was split before Ram's family joined, so those figures stay as they were.",
    ],
}

# ---------------------------------------------------------------------------

# A new file per trip, so earlier trips' responses stay archived in R2
# (data/holiday_nov2026.json) and never show here.
DATA_PATH = Path(Config.DATA_DIR) / "holiday_feb2027.json"

# Same rationale as vote_service._vote_lock: one gunicorn worker, 4 threads,
# all sharing this file.
_lock = threading.Lock()


# Old family name -> new one. Pujan (not Pankaj) is the one actually going.
RENAMED_FAMILIES = {"Pankaj Shah and family": "Pujan Rai and family"}

# Deposit money each family has already sent (entered by hand from the
# admin's records). Shown for reference only: "Balance" on the page is the
# accommodation share alone.
DEPOSITS_PAID = {
    "Deepak Subedi and family": "64.29",
    "Pujan Rai and family": "21.43",
    "Kalyan Bhandari and family": "85.71",
    "Keshav Dahal and family": "85.71",
    "Barun Lal and family": "83.33",
    "Deepesh Shrestha and family": "85.71",
}


# Who covered whatever part of the deposit the families haven't paid.
DEPOSIT_COVERED_BY = "Deepesh"

# The deposit was split over these people, before Ram's family joined. Frozen,
# so a later change in who's coming doesn't re-split money already paid.
DEPOSIT_SPLIT = {
    "Barun Lal and family": 5,
    "Deepak Subedi and family": 3,
    "Deepesh Shrestha and family": 4,
    "Kalyan Bhandari and family": 4,
    "Keshav Dahal and family": 4,
    "Pujan Rai and family": 1,
}


def _load() -> dict:
    data = {}
    if DATA_PATH.exists():
        try:
            with open(DATA_PATH, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
    data.setdefault("responses", {})
    data.setdefault("booking", {})
    data.setdefault("commitments", {})
    # Family renames: move any saved reply/tick across to the new name.
    for old, new in RENAMED_FAMILIES.items():
        for section in ("responses", "commitments"):
            if old in data[section] and new not in data[section]:
                rec = data[section].pop(old)
                if isinstance(rec, dict) and rec.get("family") == old:
                    rec["family"] = new
                data[section][new] = rec
    return data


def _save(data: dict):
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATA_PATH.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    tmp.replace(DATA_PATH)
    threading.Thread(target=r2_service.upload_file, args=(DATA_PATH,), daemon=True).start()


def _parse_available(value):
    if isinstance(value, bool):
        return value
    v = str(value or "").strip().lower()
    if v in ("yes", "true", "1"):
        return True
    if v in ("no", "false", "0"):
        return False
    return None


def _label(wk: dict) -> str:
    """How validation messages name an option: by name when there are
    several, or just "the trip" when there's only one."""
    return wk["name"] if len(WEEKENDS) > 1 else "the trip"


def save_response(payload: dict):
    """Validate and upsert one family's response. Returns (record, None) on
    success or (None, error message)."""
    family = (payload.get("family") or "").strip()
    if family not in FAMILIES:
        return None, "Please select your family."

    record = {"family": family}
    for wk in WEEKENDS:
        key = wk["key"]
        available = _parse_available(payload.get(f"{key}_available"))
        if available is None:
            return None, f"Please say whether you can make {_label(wk)}."
        if available:
            try:
                people = int(payload.get(f"{key}_people"))
            except (TypeError, ValueError):
                return None, f"Please enter the number of people for {_label(wk)}."
            if not 1 <= people <= MAX_PER_FAMILY:
                return None, f"Number of people for {_label(wk)} must be 1–{MAX_PER_FAMILY}."
        else:
            people = 0
        record[f"{key}_available"] = "yes" if available else "no"
        record[f"{key}_people"] = people

    note = " ".join((payload.get("note") or "").split())
    record["note"] = note[:NOTE_MAX]
    record["updated_at"] = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d %H:%M")

    with _lock:
        data = _load()
        data["responses"][family] = record
        _save(data)
    return record, None


def delete_response(family: str) -> bool:
    """Admin-only (gated in the route). Returns False if there was nothing to delete."""
    with _lock:
        data = _load()
        if family not in data["responses"]:
            return False
        del data["responses"][family]
        data["commitments"].pop(family, None)
        _save(data)
    return True


def clear_all() -> int:
    """Admin-only (gated in the route): wipe every response, e.g. after testing.
    Returns how many were removed."""
    with _lock:
        data = _load()
        n = len(data["responses"])
        data["responses"] = {}
        data["commitments"] = {}
        _save(data)
    return n


# ---- Booking costs + per-family commitment --------------------------------

PENNY = Decimal("0.01")


def _money(value):
    """'2,450.00' / '£2450' / 2450 -> Decimal('2450.00'); blank -> None.
    Raises ValueError on anything else."""
    v = str(value if value is not None else "").replace("£", "").replace(",", "").strip()
    if not v:
        return None
    try:
        d = Decimal(v)
    except InvalidOperation:
        raise ValueError
    if not d.is_finite() or d < 0 or d > 100000:
        raise ValueError
    return d.quantize(PENNY, ROUND_HALF_UP)


def set_booking(payload: dict):
    """Admin-only (gated in the route): save the quoted total and deposit,
    and whether families can now tick to commit. Returns an error or None."""
    try:
        total = _money(payload.get("total"))
        deposit = _money(payload.get("deposit"))
    except ValueError:
        return "Enter amounts as plain numbers, e.g. 2450 or 2450.00."
    confirm_open = bool(payload.get("confirm_open"))
    if confirm_open and total is None:
        return "Enter the total cost before opening confirmations."
    with _lock:
        data = _load()
        data["booking"] = {
            "total": str(total) if total is not None else None,
            "deposit": str(deposit) if deposit is not None else None,
            "confirm_open": confirm_open,
            "updated_at": datetime.now(LOCAL_TZ).strftime("%Y-%m-%d %H:%M"),
        }
        _save(data)
    return None


def _share(amount, people, heads):
    """A share of `amount` for `people` out of `heads`, split equally per head."""
    if amount is None or not heads:
        return None
    return (amount * people / heads).quantize(PENNY, ROUND_HALF_UP)


def _gbp(d):
    return None if d is None else f"£{d:,.2f}"


def _costs(data: dict) -> dict:
    """Split the accommodation (quote + extras) per head over everyone who has
    said Yes (the first option; this is a single-option trip). The refundable
    deposit is separate: split over DEPOSIT_SPLIT, never added to a balance."""
    key = WEEKENDS[0]["key"]
    booking = data["booking"]
    quote = Decimal(booking["total"]) if booking.get("total") else None
    extras = sum((Decimal(x["amount"]) for x in (ACCOMMODATION or {}).get("extras", [])), Decimal(0))
    total = quote + extras if quote is not None else None
    deposit = Decimal(booking["deposit"]) if booking.get("deposit") else None
    going = {f: r[f"{key}_people"] for f, r in data["responses"].items()
             if r.get(f"{key}_available") == "yes"}
    heads = sum(going.values())
    deposit_heads = sum(DEPOSIT_SPLIT.values())
    families = {}
    for f, people in going.items():
        t = _share(total, people, heads)
        # None for a family that wasn't part of the deposit split.
        d = _share(deposit, DEPOSIT_SPLIT[f], deposit_heads) if f in DEPOSIT_SPLIT else None
        families[f] = {"people": people, "total": t, "deposit": d,
                       "paid": Decimal(DEPOSITS_PAID.get(f, "0")), "balance": t}
    return {"quote": quote, "total": total, "deposit": deposit, "heads": heads,
            "per_person": _share(total, 1, heads),
            "per_person_deposit": _share(deposit, 1, deposit_heads),
            "families": families}


def set_commitment(family: str, committed: bool):
    """A family ticks (or unticks) "happy to proceed and commit to paying".
    Only a family that has said Yes, and only once an admin has opened
    confirmations. Returns an error message or None."""
    family = (family or "").strip()
    with _lock:
        data = _load()
        if not data["booking"].get("confirm_open"):
            return "Confirmations aren't open yet: we'll share the costs first."
        fam = _costs(data)["families"].get(family)
        if family not in FAMILIES or fam is None:
            return "Only families who've said they're coming can confirm."
        if committed:
            data["commitments"][family] = {
                "at": datetime.now(LOCAL_TZ).strftime("%Y-%m-%d %H:%M"),
                # Snapshot, so the page can flag it if their amount changes later.
                "amount": str(fam["total"]) if fam["total"] is not None else None,
            }
        else:
            data["commitments"].pop(family, None)
        _save(data)
    return None


def _display_time(iso_local: str) -> str:
    """'2026-10-12 14:05' -> '12 Oct, 14:05' (already UK time)."""
    try:
        dt = datetime.strptime(iso_local, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return iso_local or ""
    return f"{dt.day} {dt.strftime('%b, %H:%M')}"


def get_state() -> dict:
    """Everything the page needs: per-family rows (all 9, alphabetical) and
    per-option totals with the leading option."""
    with _lock:
        data = _load()
    responses = data["responses"]
    costs = _costs(data)
    booking = data["booking"]
    deposits_paid = sum((Decimal(v) for v in DEPOSITS_PAID.values()), Decimal(0))
    deposit_gap = (costs["deposit"] or Decimal(0)) - deposits_paid

    rows = []
    for family in FAMILIES:
        r = responses.get(family)
        if r:
            r = {**r, "updated_display": _display_time(r.get("updated_at"))}
        fam = costs["families"].get(family)
        c = data["commitments"].get(family) if fam else None
        commit = None
        if c:
            snap = Decimal(c["amount"]) if c.get("amount") else None
            commit = {
                "at_display": _display_time(c.get("at")),
                "amount": _gbp(snap),
                # Their share has moved since they ticked (cost or headcount changed).
                "changed": fam["total"] is not None and snap != fam["total"],
            }
        rows.append({
            "family": family,
            "response": r,
            "going": fam is not None,
            "people": fam["people"] if fam else 0,
            "cost": {k: _gbp(fam[k]) for k in ("total", "deposit", "paid", "balance")} if fam else None,
            "commitment": commit,
        })

    totals = []
    for wk in WEEKENDS:
        key = wk["key"]
        people = sum(r[f"{key}_people"] for r in responses.values()
                     if r.get(f"{key}_available") == "yes")
        families = sum(1 for r in responses.values() if r.get(f"{key}_available") == "yes")
        totals.append({
            **wk,
            "people": people,
            "families": families,
            "need_people": max(0, MIN_PEOPLE - people),
            "need_families": max(0, MIN_FAMILIES - families),
            "min_reached": people >= MIN_PEOPLE and families >= MIN_FAMILIES,
        })

    top = max(t["people"] for t in totals)
    leaders = [t["key"] for t in totals if t["people"] == top] if top > 0 else []
    for t in totals:
        t["leading"] = t["key"] in leaders and len(leaders) == 1
        t["tied"] = t["key"] in leaders and len(leaders) > 1

    return {
        "rows": rows,
        "totals": totals,
        "responded": sum(1 for f in FAMILIES if f in responses),
        "family_count": len(FAMILIES),
        "min_people": MIN_PEOPLE,
        "min_families": MIN_FAMILIES,
        "booking": {
            "total": _gbp(costs["total"]),
            "deposit": _gbp(costs["deposit"]),
            "quote": _gbp(costs["quote"]),
            "shares_total": _gbp(sum(f["total"] for f in costs["families"].values()))
                if costs["total"] is not None else None,
            "deposits_paid": _gbp(deposits_paid),
            # None hides the "covered by" line (nothing left to cover).
            "deposit_gap": _gbp(deposit_gap) if deposit_gap > 0 else None,
            "deposit_covered_by": DEPOSIT_COVERED_BY,
            "total_raw": booking.get("total") or "",
            "deposit_raw": booking.get("deposit") or "",
            "heads": costs["heads"],
            "per_person": _gbp(costs["per_person"]),
            "per_person_deposit": _gbp(costs["per_person_deposit"]),
            "confirm_open": bool(booking.get("confirm_open")),
            "going_families": len(costs["families"]),
            "committed": sum(1 for f in costs["families"] if f in data["commitments"]),
        },
    }
