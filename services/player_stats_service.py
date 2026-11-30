"""
Computes per-player tournament statistics and HHB Rating across all three
tournament types. Results are cached in-process after the first call.

Name matching strategy: tournament data uses first names only (or pair format
"Name1 / Name2"). We normalise these to lowercase and apply ALIASES to map
known nickname/spelling variations back to the Spond firstName.
"""
from services.tournament_service import (
    list_doubles_tournament_years, get_doubles_tournament, HISTORIC_DOUBLES_RESULTS,
)
from services.championship_service import list_championship_years, get_championship
from services.league_service import list_league_years, get_league

# Maps tournament first-name → Spond firstName (lowercase).
# Only entries that differ from the Spond name are listed here.
ALIASES = {
    "nawaz": "allah nawaz",  # Allah Nawaz Khan plays as "Nawaz" (Spond firstName is "Allah Nawaz")
    "yogi": "yogeshwar",     # Yogeshwar Chandelia plays as "Yogi"
    "tousif": "mohammad",    # Mohammad Tousif plays as "Tousif"
    "alty": "altamash",      # Altamash Pervez sometimes listed as "Alty"
    "ruksar": "rukhsar",     # Spelling variation of Rukhsar Ahmed
    "rahul j": "rahul",      # Rahul Jagdale (distinguishes from Rahul B)
    "usman": "usman",        # Usman – ex-member, won't match Spond but kept for completeness
}

# Points per best achievement in a season/year.
#
# Tiers mirror the Badminton Scotland / BWF Gold:Silver:Bronze ratio of 30:14:7
# (Gold:Silver = 15/7 ≈ 2.143; Silver:Bronze = 2.0 exactly).
# Source: https://badmintonscotland.org.uk/wp-content/uploads/2025/12/Gradings-and-Values-SCOTLAND-2026.pdf
#
# Doubles Classic is the Silver baseline.  Championships Pool A = Gold (×15/7,
# rounded to nearest 5).  Championships Pool B = Bronze (×0.5, nearest 5).
DT_PTS = {   # Annual Doubles Classic — Silver tier (5 levels; knockout mapped to group)
    "winner": 100, "runner_up": 75, "third": 56,
    "semi": 36, "knockout": 10, "group": 10,
}
CH_A_PTS = {   # Championships Pool A — Gold tier (strongest players)
    "winner": 215, "runner_up": 160, "third": 120,
    "semi": 75, "group": 20,
}
CH_B_PTS = {   # Championships Pool B — Bronze tier (developing players)
    "winner": 50, "runner_up": 40, "third": 30,
    "semi": 20, "group": 5,
}
LG_PTS = {   # Annual Players League — Gold-aligned (season-long consistent match-winning)
    "champion": 200, "runner_up": 150, "third": 105,
    "top5": 65, "top10": 35, "top15": 15,
}

_cache = None


def invalidate_cache():
    """Drop the in-process HHB Score cache so the next request recomputes from
    freshly downloaded files. Called by the admin refresh actions."""
    global _cache
    _cache = None


def _n(name):
    return (name or "").strip().lower()


def _canon(tournament_name):
    n = _n(tournament_name)
    return ALIASES.get(n, n)


def _fns(team_str):
    """'Deepesh / Purvaiz' → ['deepesh', 'purvaiz'] canonicalised."""
    if not team_str:
        return []
    return [_canon(p) for p in team_str.replace(" / ", "/").split("/") if p.strip()]


def _best_knockout_level(fn, knockouts):
    """Return the best knockout achievement string for a player."""
    k = knockouts or {}
    if fn in set(_fns(k.get("winner", ""))): return "winner"
    if fn in set(_fns(k.get("runner_up", ""))): return "runner_up"
    if fn in set(_fns(k.get("third", ""))): return "third"
    sf = set()
    for sf_m in (k.get("semifinals") or []):
        sf |= set(_fns(sf_m.get("team1", ""))) | set(_fns(sf_m.get("team2", "")))
    if fn in sf: return "semi"
    qf = set()
    for qf_m in (k.get("quarterfinals") or []):
        qf |= set(_fns(qf_m.get("team1", ""))) | set(_fns(qf_m.get("team2", "")))
    if fn in qf: return "knockout"
    return "group"


def get_all_player_stats():
    """Return cached dict: {spond_first_name_lower: stats_dict}."""
    global _cache
    if _cache is not None:
        return _cache

    raw = {}  # fn → {dt, ch, lg data}

    def _ensure(fn):
        if fn not in raw:
            raw[fn] = {"dt": {}, "ch": {}, "lg": {}}

    # ── Annual Doubles Classic ─────────────────────────────────────────────
    for year in list_doubles_tournament_years():
        t = get_doubles_tournament(year)
        if not t:
            continue
        participants = set()
        for group in (t.get("groups") or []):
            for match in (group.get("matches") or []):
                for tf in ["team1", "team2"]:
                    for fn in _fns(match.get(tf, "")):
                        participants.add(fn)
                        _ensure(fn)
        for fn in participants:
            raw[fn]["dt"][year] = "group"
        k = t.get("knockouts")
        if k:
            for fn in participants:
                raw[fn]["dt"][year] = _best_knockout_level(fn, k)

    # Early Doubles editions with no scoresheet (2015-2017): only the winners
    # and runners-up are known, so only they are credited. Nobody gets a
    # group-stage credit for these years, since the field isn't recorded.
    sheet_years = set(list_doubles_tournament_years())
    for year, result in HISTORIC_DOUBLES_RESULTS.items():
        if year in sheet_years:
            continue
        for key in ("runner_up", "winner"):
            for fn in _fns(result.get(key, "")):
                _ensure(fn)
                raw[fn]["dt"][year] = key

    # ── Annual Championships ─────────────────────────────────────────────────
    for year in list_championship_years():
        c = get_championship(year)
        if not c or c.get("is_draw_only"):  # drawn, not played yet
            continue
        for pool_key, pool_label in [("pool_a", "A"), ("pool_b", "B")]:
            pool = c.get(pool_key, {})
            participants = set()
            for match in (pool.get("matches") or []):
                for tf in ["team1", "team2"]:
                    for fn in _fns(match.get(tf, "")):
                        participants.add(fn)
                        _ensure(fn)
            k = pool.get("knockouts", {})
            for fn in participants:
                if year not in raw[fn]["ch"]:
                    raw[fn]["ch"][year] = []
                raw[fn]["ch"][year].append({
                    "pool": pool_label,
                    "level": _best_knockout_level(fn, k),
                })

    # ── Annual Doubles League ────────────────────────────────────────────────
    for year in list_league_years():
        l = get_league(year)
        if not l or not l.get("is_complete"):
            continue
        for s in (l.get("standings") or []):
            fn = _canon(s["player"])
            _ensure(fn)
            rank = s["rank"]
            if rank == 1:       level = "champion"
            elif rank == 2:     level = "runner_up"
            elif rank == 3:     level = "third"
            elif rank <= 5:     level = "top5"
            elif rank <= 10:    level = "top10"
            elif rank <= 15:    level = "top15"
            else:               level = "participated"
            raw[fn]["lg"][year] = {"level": level, "rank": rank}

    CURRENT_YEARS = {2024, 2025, 2026}

    # ── Summarise ─────────────────────────────────────────────────────────────
    result = {}
    for fn, d in raw.items():
        dt_ach = d["dt"]   # {year: level}
        ch_ach = d["ch"]   # {year: [{"pool": "A"|"B", "level": str}, ...]}
        lg_ach = d["lg"]   # {year: {level, rank}}

        # Wins / runner-ups / thirds
        def _count(ach_dict, key):
            if isinstance(ach_dict, dict):
                vals = list(ach_dict.values())
            else:
                vals = ach_dict
            count = 0
            for v in vals:
                if isinstance(v, list):
                    count += sum(1 for x in v if x == key)
                elif isinstance(v, dict):
                    count += 1 if v.get("level") == key else 0
                else:
                    count += 1 if v == key else 0
            return count

        dt_wins = _count(dt_ach, "winner")
        dt_ru   = _count(dt_ach, "runner_up")
        dt_3rd  = _count(dt_ach, "third")
        ch_wins = sum(1 for vlist in ch_ach.values() for e in vlist if e["level"] == "winner")
        ch_ru   = sum(1 for vlist in ch_ach.values() for e in vlist if e["level"] == "runner_up")
        ch_3rd  = sum(1 for vlist in ch_ach.values() for e in vlist if e["level"] == "third")
        lg_wins = _count(lg_ach, "champion")
        lg_ru   = _count(lg_ach, "runner_up")
        lg_3rd  = _count(lg_ach, "third")

        def _ch_pts_for(entry):
            pts_map = CH_A_PTS if entry["pool"] == "A" else CH_B_PTS
            return pts_map.get(entry["level"], 0)

        # HHB Score (Cumulative) — all years
        dt_pts = sum(DT_PTS.get(v, 0) for v in dt_ach.values())
        ch_pts = sum(_ch_pts_for(e) for vlist in ch_ach.values() for e in vlist)
        lg_pts = sum(LG_PTS.get(v.get("level", "participated"), 0) for v in lg_ach.values())

        # HHB Score (Current) — last 3 calendar years only
        dt_pts_cur = sum(DT_PTS.get(v, 0) for yr, v in dt_ach.items() if yr in CURRENT_YEARS)
        ch_pts_cur = sum(
            _ch_pts_for(e)
            for yr, vlist in ch_ach.items() if yr in CURRENT_YEARS
            for e in vlist
        )
        lg_pts_cur = sum(
            LG_PTS.get(v.get("level", "participated"), 0)
            for yr, v in lg_ach.items() if yr in CURRENT_YEARS
        )

        _labels = {
            "winner": "Winner", "runner_up": "Runner-up", "third": "3rd Place",
            "semi": "Semi-Final", "knockout": "Knockouts", "group": "Group Stage",
            "champion": "Champion", "top5": "Top 5", "top10": "Top 10",
            "top15": "Top 15", "participated": "Participated",
        }

        breakdown = {
            "doubles": sorted(
                [{"year": yr, "label": _labels.get(lv, lv),
                  "pts": DT_PTS.get(lv, 0), "current": yr in CURRENT_YEARS}
                 for yr, lv in dt_ach.items()],
                key=lambda r: -r["year"]
            ),
            "champ_a": sorted(
                [{"year": yr, "label": _labels.get(e["level"], e["level"]),
                  "pts": CH_A_PTS.get(e["level"], 0), "current": yr in CURRENT_YEARS}
                 for yr, entries in ch_ach.items() for e in entries if e["pool"] == "A"],
                key=lambda r: -r["year"]
            ),
            "champ_b": sorted(
                [{"year": yr, "label": _labels.get(e["level"], e["level"]),
                  "pts": CH_B_PTS.get(e["level"], 0), "current": yr in CURRENT_YEARS}
                 for yr, entries in ch_ach.items() for e in entries if e["pool"] == "B"],
                key=lambda r: -r["year"]
            ),
            "league": sorted(
                [{"year": yr, "label": _labels.get(v["level"], v["level"]),
                  "pts": LG_PTS.get(v["level"], 0), "current": yr in CURRENT_YEARS}
                 for yr, v in lg_ach.items()],
                key=lambda r: -r["year"]
            ),
        }

        # Same counts restricted to the Current window (last 3 years)
        dt_cur = {y: v for y, v in dt_ach.items() if y in CURRENT_YEARS}
        ch_cur = {y: v for y, v in ch_ach.items() if y in CURRENT_YEARS}
        lg_cur = {y: v for y, v in lg_ach.items() if y in CURRENT_YEARS}
        cur_wins = (_count(dt_cur, "winner")
                    + sum(1 for vl in ch_cur.values() for e in vl if e["level"] == "winner")
                    + _count(lg_cur, "champion"))
        cur_ru = (_count(dt_cur, "runner_up")
                  + sum(1 for vl in ch_cur.values() for e in vl if e["level"] == "runner_up")
                  + _count(lg_cur, "runner_up"))
        cur_3rd = (_count(dt_cur, "third")
                   + sum(1 for vl in ch_cur.values() for e in vl if e["level"] == "third")
                   + _count(lg_cur, "third"))

        result[fn] = {
            "dt_count": len(dt_ach),
            "ch_count": len(ch_ach),
            "lg_count": len(lg_ach),
            "total_wins": dt_wins + ch_wins + lg_wins,
            "total_runner_ups": dt_ru + ch_ru + lg_ru,
            "total_thirds": dt_3rd + ch_3rd + lg_3rd,
            "dt_count_cur": len(dt_cur),
            "ch_count_cur": len(ch_cur),
            "lg_count_cur": len(lg_cur),
            "wins_cur": cur_wins,
            "runner_ups_cur": cur_ru,
            "thirds_cur": cur_3rd,
            "hhb_score_cumulative": dt_pts + ch_pts + lg_pts,
            "hhb_score_current": dt_pts_cur + ch_pts_cur + lg_pts_cur,
            "breakdown": breakdown,
        }

    _cache = result
    return result
