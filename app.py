import os
import sys
import logging

from flask import Flask, render_template, jsonify, session
from config import Config
from routes.calendar_routes import calendar_bp
from routes.tournament_routes import tournament_bp
from routes.admin_routes import admin_bp
from routes.player_routes import player_bp
from routes.photos_routes import photos_bp
from routes.feedback_routes import feedback_bp
from routes.hours_routes import hours_bp
from routes.rules_routes import rules_bp
from routes.charity_routes import charity_bp
from routes.weekly_score_routes import weekly_bp
from routes.sunday_pools_routes import sunday_pools_bp
from routes.vote_routes import vote_bp
from routes.holiday_routes import holiday_bp
from routes.christmas_dinner_routes import christmas_dinner_bp
from routes.annual_dinner_routes import annual_dinner_bp
from routes.daiquiri_routes import daiquiri_bp, daiquiri_old_bp
from routes.age_game_routes import age_game_bp
from services import r2_service
from services import committee_service
from services import about_content_service
from services.profile_service import name_to_slug, get_profile
from services.charity_service import linkify
from services.weekly_score_service import format_display_date

# Log to stdout so messages (incl. R2 sync) surface in the Render logs.
# force=True is required because under gunicorn the root logger already has
# handlers, which would otherwise make a plain basicConfig() a silent no-op.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stdout,
    force=True,
)


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # Pull the canonical data files from durable storage (R2) into the local
    # data/ and tournaments/ folders before serving. No-op when R2 isn't
    # configured (local dev), in which case the existing local files are used.
    # (The Spond member list is refreshed on demand via the Admin page, not on
    # every startup - it rarely changes.)
    r2_service.download_all()

    app.jinja_env.filters["slugify"] = name_to_slug
    app.jinja_env.filters["linkify"] = linkify
    app.jinja_env.filters["display_date"] = format_display_date

    @app.template_global()
    def asset_version(filename):
        """mtime-based cache-busting token for a static asset (append as
        ?v=... on its URL). The site is fronted by a Cloudflare Worker reverse
        proxy (see CLAUDE.md Deployment), which can cache a static JS/CSS file
        at the edge independently of the origin's own headers, so a fixed
        /static/... URL can keep serving pre-deploy bytes until something
        changes the URL itself. Returns 0 (a harmless constant) if the file
        can't be stat'd, rather than raising and breaking the page."""
        path = os.path.join(app.static_folder, filename)
        try:
            return int(os.path.getmtime(path))
        except OSError:
            return 0

    # Blueprints
    app.register_blueprint(calendar_bp)
    app.register_blueprint(tournament_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(player_bp)
    app.register_blueprint(photos_bp)
    app.register_blueprint(feedback_bp)
    app.register_blueprint(hours_bp)
    app.register_blueprint(rules_bp)
    app.register_blueprint(charity_bp)
    app.register_blueprint(weekly_bp)
    app.register_blueprint(sunday_pools_bp)
    app.register_blueprint(vote_bp)
    app.register_blueprint(holiday_bp)
    app.register_blueprint(christmas_dinner_bp)
    app.register_blueprint(annual_dinner_bp)
    app.register_blueprint(daiquiri_bp)
    app.register_blueprint(daiquiri_old_bp)
    app.register_blueprint(age_game_bp)

    @app.context_processor
    def inject_feedback_players():
        """Member names for the site-wide feedback modal dropdown (rendered on
        every page). Falls back to an empty list so pages still render if the
        member CSV is missing."""
        from services.player_service import get_player_names
        try:
            return {"feedback_player_names": get_player_names()}
        except Exception:
            return {"feedback_player_names": []}

    @app.route("/")
    def dashboard():
        from services.annual_dinner_service import get_banner
        try:
            dinner = get_banner(include_hidden=bool(session.get("is_admin")))
        except Exception:
            dinner = None  # never let the banner break the homepage
        return render_template("dashboard.html", dinner=dinner)

    @app.route("/about")
    def about():
        about_content = about_content_service.get_about_content()
        committee = committee_service.get_committee()
        is_admin = bool(session.get("is_admin"))
        if not committee["visible"] and not is_admin:
            return render_template(
                "about.html", committee_visible=False, committee_members=[],
                about_content=about_content, about_sections=about_content_service.SECTION_ORDER,
                about_section_titles=about_content_service.SECTION_TITLES,
            )

        members = []
        for m in committee["members"]:
            slug = name_to_slug(m.get("linked_player") or m["name"])
            profile = get_profile(slug)
            photo_filename = profile.get("photo_filename") if profile else None
            members.append({**m, "slug": slug, "photo_filename": photo_filename})

        player_names = []
        if is_admin:
            from services.player_service import get_player_names
            player_names = get_player_names()

        return render_template(
            "about.html",
            committee_visible=committee["visible"],
            committee_members=members,
            committee_player_names=player_names,
            about_content=about_content,
            about_sections=about_content_service.SECTION_ORDER,
            about_section_titles=about_content_service.SECTION_TITLES,
        )

    @app.route("/health")
    def health():
        return jsonify({"status": "ok"})

    return app


# Exposed at module level so the production server can find it:
#   gunicorn app:app
app = create_app()


if __name__ == "__main__":
    # Local development server only. Never enable debug in production.
    app.run()
