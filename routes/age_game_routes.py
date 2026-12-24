"""Unlisted Age Ordering Game (Christmas Day 2026).

/party/age-ordering-game            - the TV screen: both lists live, a QR code
                                      per player, host controls for an admin
/party/age-ordering-game/ayush      - Ayush's phone (sorts the ladies)
/party/age-ordering-game/prakriti   - Prakriti's phone (sorts the men)

Deliberately not linked from anywhere on the site and not in robots.txt; every
response carries X-Robots-Tag: noindex.
"""
import re
import uuid

from flask import Blueprint, abort, jsonify, make_response, render_template, request, session

from services import age_game_service as ags
from services.daiquiri_vote_service import CONTESTANTS

age_game_bp = Blueprint("age_game", __name__, url_prefix="/party/age-ordering-game")

COOKIE = "age_game_phone"
ROLES = {c["id"]: c["role"] for c in CONTESTANTS}  # same taglines as the Daiquiri pages


def _phone():
    value = request.cookies.get(COOKIE, "")
    return value if re.fullmatch(r"[0-9a-f]{32}", value) else None


def _reply(state, error, status=409):
    if error:
        return jsonify({"ok": False, "error": error}), status
    return jsonify({"ok": True, "state": state})


@age_game_bp.after_request
def _headers(response):
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Cache-Control"] = "no-store"
    return response


@age_game_bp.route("")
def tv():
    return render_template("age_game_tv.html", players=ags.PLAYERS, roles=ROLES, pass_mark=ags.PASS_MARK,
                           min_minutes=ags.MIN_MINUTES, max_minutes=ags.MAX_MINUTES, state=ags.get_tv_state(),
                           is_admin=bool(session.get("is_admin")))


@age_game_bp.route("/<pid>")
def phone(pid):
    if pid not in ags.PLAYERS:
        abort(404)
    cookie = _phone()
    response = make_response(render_template(
        "age_game_phone.html", pid=pid, player=ags.PLAYERS[pid],
        pass_mark=ags.PASS_MARK, state=ags.get_phone_state(pid, cookie)))
    if not cookie:
        response.set_cookie(COOKIE, uuid.uuid4().hex, max_age=30 * 86400, httponly=True, samesite="Lax")
    return response


@age_game_bp.route("/api/tv-state")
def api_tv_state():
    return jsonify(ags.get_tv_state())


@age_game_bp.route("/api/<pid>/state")
def api_state(pid):
    if pid not in ags.PLAYERS:
        abort(404)
    return jsonify(ags.get_phone_state(pid, _phone()))


@age_game_bp.route("/api/<pid>/<any(start, move, submit):action>", methods=["POST"])
def api_play(pid, action):
    if pid not in ags.PLAYERS:
        abort(404)
    phone_id = _phone()
    if not phone_id:
        return _reply(None, "Please allow cookies, then reload this page to play.", 400)
    if action == "start":
        return _reply(*ags.start(pid, phone_id))
    body = request.get_json(silent=True)
    order = body.get("order") if isinstance(body, dict) else None
    return _reply(*ags.update(pid, phone_id, order, submit=action == "submit"))


@age_game_bp.route("/api/host", methods=["POST"])
def api_host():
    # Not admin_required: its login redirect wouldn't suit fetch().
    if not session.get("is_admin"):
        return _reply(None, "Please log in as admin again.", 403)
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    return _reply(*ags.host_action(body.get("action"), body.get("player"), body.get("minutes")))
