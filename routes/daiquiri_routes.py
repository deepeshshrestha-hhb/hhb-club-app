"""Unlisted "Daiquiri with Deepesh" Rapid Fire vote (Christmas Day 2026).

/party/daiquiri     - the phone ballot the QR code opens
/party/daiquiri/tv  - the TV screen: QR code, live vote count and the reveal, with
                host controls when logged in as admin
/daiquiri[/tv]      - the first address, now redirects to the two above

Deliberately not linked from anywhere on the site and not in robots.txt; every
response carries X-Robots-Tag: noindex.
"""
import re
import uuid

from flask import Blueprint, jsonify, make_response, redirect, render_template, request, session, url_for

from services import daiquiri_vote_service as dvs

daiquiri_bp = Blueprint("daiquiri", __name__, url_prefix="/party/daiquiri")
daiquiri_old_bp = Blueprint("daiquiri_old", __name__, url_prefix="/daiquiri")


@daiquiri_old_bp.route("")
def old_ballot():
    return redirect(url_for("daiquiri.ballot"))


@daiquiri_old_bp.route("/tv")
def old_tv():
    return redirect(url_for("daiquiri.tv"))

COOKIE = "daiquiri_voter"


def _voter():
    value = request.cookies.get(COOKIE, "")
    return value if re.fullmatch(r"[0-9a-f]{32}", value) else None


def _is_admin():
    return bool(session.get("is_admin"))


@daiquiri_bp.after_request
def _headers(response):
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Cache-Control"] = "no-store"
    return response


@daiquiri_bp.route("")
def ballot():
    voter = _voter()
    response = make_response(render_template(
        "daiquiri_vote.html", contestants=dvs.CONTESTANTS, state=dvs.get_state(voter)))
    if not voter:
        response.set_cookie(COOKIE, uuid.uuid4().hex, max_age=30 * 86400, httponly=True, samesite="Lax")
    return response


@daiquiri_bp.route("/tv")
def tv():
    return render_template("daiquiri_tv.html", contestants=dvs.CONTESTANTS,
                           state=dvs.get_state(is_admin=_is_admin()), is_admin=_is_admin())


@daiquiri_bp.route("/api/state")
def api_state():
    """Phones only: never sends the result before PHONE_REVEAL_DELAY is up."""
    return jsonify(dvs.get_state(_voter()))


@daiquiri_bp.route("/api/tv-state")
def api_tv_state():
    return jsonify(dvs.get_state(is_admin=_is_admin()))


@daiquiri_bp.route("/api/vote", methods=["POST"])
def api_vote():
    # The cookie is what makes it one vote per phone, so it's required here
    # rather than handed out: a phone that blocks cookies could vote repeatedly.
    voter = _voter()
    if not voter:
        return jsonify({"ok": False, "error": "Please allow cookies, then reload this page to vote."}), 400
    state, error = dvs.cast_vote(voter, (request.get_json(silent=True) or {}).get("choice"))
    if error:
        return jsonify({"ok": False, "error": error, "state": dvs.get_state(voter)}), 409
    return jsonify({"ok": True, "state": state})


@daiquiri_bp.route("/api/host", methods=["POST"])
def api_host():
    # Not admin_required: its login redirect wouldn't suit fetch().
    if not _is_admin():
        return jsonify({"ok": False, "error": "Please log in as admin again."}), 403
    state, error = dvs.host_action((request.get_json(silent=True) or {}).get("action"))
    if error:
        return jsonify({"ok": False, "error": error}), 409
    return jsonify({"ok": True, "state": state})
