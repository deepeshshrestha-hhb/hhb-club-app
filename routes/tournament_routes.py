from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from services.tournament_service import (
    get_all_tournaments,
    get_tournament_by_id,
    create_tournament,
    list_doubles_tournament_years,
    get_doubles_tournament,
    HISTORIC_DOUBLES_RESULTS,
)
from services.championship_service import list_championship_years, get_championship
from services.league_service import list_league_years, get_league, get_overall_stats, get_weekly_stats
from services.league_analytics_service import get_all_time_analytics
from services.podium_service import get_podium_photos, get_podium_photo_pipe
from services.photos_service import has_event_photos

tournament_bp = Blueprint("tournaments", __name__)


@tournament_bp.route("/tournaments")
def tournaments_page():
    tournaments = get_all_tournaments()
    return render_template("tournaments.html", tournaments=tournaments)


@tournament_bp.route("/tournaments/<int:tournament_id>")
def tournament_detail_page(tournament_id):
    tournament = get_tournament_by_id(tournament_id)
    if not tournament:
        return "Tournament not found", 404
    return render_template("tournament_detail.html", tournament=tournament)


@tournament_bp.route("/tournaments/create", methods=["POST"])
def create_tournament_route():
    name = request.form.get("name")
    date = request.form.get("date")
    if not name or not date:
        return redirect(url_for("tournaments.tournaments_page"))

    create_tournament(name, date)
    return redirect(url_for("tournaments.tournaments_page"))


@tournament_bp.route("/tournaments/annual")
def annual_tournaments_hub():
    return render_template("annual_tournaments.html")


# --- HHB Annual Doubles Classic archive ---

@tournament_bp.route("/tournaments/doubles")
def doubles_index():
    years = list_doubles_tournament_years()
    tournaments = []
    for year in years:
        data = get_doubles_tournament(year)
        ready = bool(data and data["groups"])
        tournaments.append({
            "year": year,
            "ready": ready,
            "winner": data["knockouts"]["winner"] if (data and data["knockouts"]) else "",
            "runner_up": data["knockouts"]["runner_up"] if (data and data["knockouts"]) else "",
            "historic": False,
        })
    for year, result in HISTORIC_DOUBLES_RESULTS.items():
        if year not in years:
            tournaments.append({"year": year, "ready": False, "historic": True, **result})
    tournaments.sort(key=lambda t: t["year"], reverse=True)
    return render_template(
        "tournament_doubles_index.html",
        tournaments=tournaments,
        podium_photos=get_podium_photos(),
        photo_urls=get_podium_photo_pipe,
    )


@tournament_bp.route("/tournaments/doubles/<int:year>")
def doubles_detail(year):
    tournament = get_doubles_tournament(year)
    if not tournament:
        return "Tournament not found", 404
    years = sorted(list_doubles_tournament_years())
    idx = years.index(year) if year in years else -1
    prev_year = years[idx - 1] if idx > 0 else None
    next_year = years[idx + 1] if idx >= 0 and idx < len(years) - 1 else None
    event_id = f"doubles_{year}"
    return render_template("tournament_doubles_detail.html", tournament=tournament,
                           prev_year=prev_year, next_year=next_year,
                           podium_photos=get_podium_photos(), photo_urls=get_podium_photo_pipe,
                           event_id=event_id, has_event_photos=has_event_photos(event_id))


# --- HHB Annual Championships ---

@tournament_bp.route("/tournaments/championships")
def championships_index():
    years = list_championship_years()
    championships = []
    for year in years:
        data = get_championship(year)
        championships.append({
            "year": year,
            "pool_a_winner": data["pool_a"]["knockouts"]["winner"] if data else "",
            "pool_a_runner_up": data["pool_a"]["knockouts"]["runner_up"] if data else "",
            "pool_b_winner": data["pool_b"]["knockouts"]["winner"] if data else "",
            "pool_b_runner_up": data["pool_b"]["knockouts"]["runner_up"] if data else "",
        })
    return render_template("championships_index.html", championships=championships,
                           podium_photos=get_podium_photos(), photo_urls=get_podium_photo_pipe)


@tournament_bp.route("/tournaments/championships/<int:year>")
def championships_detail(year):
    championship = get_championship(year)
    if not championship:
        return "Championship not found", 404
    years = sorted(list_championship_years())
    idx = years.index(year) if year in years else -1
    prev_year = years[idx - 1] if idx > 0 else None
    next_year = years[idx + 1] if idx >= 0 and idx < len(years) - 1 else None
    event_id = f"championships_{year}"
    return render_template("championships_detail.html", championship=championship,
                           prev_year=prev_year, next_year=next_year,
                           podium_photos=get_podium_photos(), photo_urls=get_podium_photo_pipe,
                           event_id=event_id, has_event_photos=has_event_photos(event_id))


@tournament_bp.route("/tournaments/championships/<int:year>/publish-draw", methods=["GET", "POST"])
def championships_publish_draw(year):
    """Landing page for the offline draw page's Publish button (Annual
    Dinner, 5 Dec 2026). GET shows the draw for an admin to confirm; POST
    saves it, after which the championship page is built from it. Not
    admin_required: that decorator's login redirect drops the query string,
    which here carries the draw itself."""
    from services import championship_draw_service as draws
    if year != draws.DRAW_YEAR:
        return "No draw for this year", 404
    if not session.get("is_admin"):
        return redirect(url_for("admin.login", next=request.full_path))
    if request.method == "POST":
        if request.form.get("action") == "clear":
            draws.clear_draw()
            flash("2027 draw removed.")
            return redirect(url_for("tournaments.championships_index"))
        draw, error = draws.decode_draw(request.form.get("d"))
        if error:
            flash(error)
            return redirect(url_for("tournaments.championships_publish_draw", year=year, d=request.form.get("d")))
        draws.publish_draw(draw)
        return redirect(url_for("tournaments.championships_detail", year=year))
    encoded = request.args.get("d") or ""
    draw, error = draws.decode_draw(encoded) if encoded else (None, None)
    pools = None
    if draw:
        pools = [(label, [draws.team_name(p) for p in draw[key]], draw[key])
                 for key, label in (("pool_a", "Pool A"), ("pool_b", "Pool B"))]
    return render_template("championships_publish_draw.html", year=year, encoded=encoded,
                           pools=pools, error=error, existing=draws.get_draw())


# --- HHB Annual Doubles League ---

@tournament_bp.route("/tournaments/league")
def league_index():
    years = list_league_years()
    leagues = []
    for year in years:
        data = get_league(year)
        leagues.append({
            "year": year,
            "winner": data["winner"] if data else "",
            "runner_up": data["runner_up"] if data else "",
            "season_start": data["season_start"] if data else "",
            "season_end": data["season_end"] if data else "",
            "status": data["status"] if data else "complete",
            "off_dates": data["off_dates"] if data else [],
        })
    return render_template("league_index.html", leagues=leagues,
                           podium_photos=get_podium_photos(), photo_urls=get_podium_photo_pipe)


@tournament_bp.route("/tournaments/league/analytics")
def league_all_time_analytics():
    data = get_all_time_analytics()
    if not data:
        return "League not found", 404
    return render_template("league_analytics.html", a=data)


# Maps a URL tab slug (case-insensitive) to the tab-pane element id it should
# activate, so a link like /tournaments/league/2026/Matches opens directly on
# that tab instead of always landing on the default pane.
LEAGUE_TAB_SLUGS = {
    "standings": "standings-pane",
    "matches": "matches-pane",
    "analytics": "analytics-pane",
    "overall-stats": "overall-stats-pane",
    "overallstats": "overall-stats-pane",
    "weekly-stats": "weekly-stats-pane",
    "individual-weekly-stats": "weekly-stats-pane",
    "weeklystats": "weekly-stats-pane",
    "rules": "rules-pane",
}


@tournament_bp.route("/tournaments/league/<int:year>")
@tournament_bp.route("/tournaments/league/<int:year>/<tab>")
def league_detail(year, tab=None):
    league = get_league(year)
    if not league:
        return "League not found", 404
    years = sorted(list_league_years())
    idx = years.index(year) if year in years else -1
    prev_year = years[idx - 1] if idx > 0 else None
    next_year = years[idx + 1] if idx >= 0 and idx < len(years) - 1 else None
    event_id = f"league_{year}"

    season_not_started = league["status"] == "not_started"
    default_pane = "rules-pane" if season_not_started else "standings-pane"
    active_pane = LEAGUE_TAB_SLUGS.get((tab or "").strip().lower(), default_pane)

    # Unique match dates, in the order they already appear in the sheet
    # (chronological), for the Matches tab's "Filter by date" dropdown.
    match_dates = list(dict.fromkeys(m["date"] for m in league["matches"]))

    return render_template("league_detail.html", league=league,
                           overall_stats=get_overall_stats(year),
                           weekly_stats=get_weekly_stats(year),
                           prev_year=prev_year, next_year=next_year,
                           podium_photos=get_podium_photos(), photo_urls=get_podium_photo_pipe,
                           event_id=event_id, has_event_photos=has_event_photos(event_id),
                           active_pane=active_pane, match_dates=match_dates)


