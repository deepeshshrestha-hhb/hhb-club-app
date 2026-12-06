"""Build the static game recap pages for the Annual Dinner & Gala 2026 archive.

One-off generator. Inputs:
  * services/archive/annual_dinner_2026_games.json - the games' saved state,
    exported from Chrome's localStorage on the laptop the games ran on.
  * the two game HTML files (for their question lists):
      python scripts/build_dinner_game_recaps.py <acronym-game.html> <surprise-game.html>
    The Top 10 questions are already inside the saved state.

Writes acronym-faceoff.html, top10-game.html and surprise-game.html into
static/annual_dinner_2026/. Pages are fully static: no scripts, no storage.
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "services" / "archive" / "annual_dinner_2026_games.json"
OUT = ROOT / "static" / "annual_dinner_2026"
E = html.escape
LET = "ABCD"


# ------------------------------------------------------------ JS -> JSON ----
def js_to_json(src: str):
    """Turn a JS object/array literal (unquoted keys, // comments, trailing
    commas, double-quoted strings) into a Python value."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c == '"':
            j = i + 1
            while src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
        elif src.startswith("//", i):
            i = src.index("\n", i)
        elif c.isalpha() or c == "_":
            m = re.match(r"[A-Za-z_]\w*", src[i:])
            word = m.group(0)
            k = i + len(word)
            rest = src[k:].lstrip()
            if rest.startswith(":"):
                out.append(json.dumps(word))
            else:
                out.append({"true": "true", "false": "false", "null": "null"}.get(word, word))
            i = k
        elif c == ",":
            rest = src[i + 1:].lstrip()
            while rest.startswith("//"):
                rest = rest[rest.index("\n"):].lstrip()
            if not rest.startswith(("]", "}")):
                out.append(c)
            i += 1
        else:
            out.append(c)
            i += 1
    return json.loads("".join(out))


def literal_after(text: str, marker: str):
    start = text.index(marker) + len(marker)
    while text[start] not in "[{":
        start += 1
    depth, i, in_str = 0, start, False
    while True:
        ch = text[i]
        if in_str:
            if ch == "\\":
                i += 1
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
            if depth == 0:
                return js_to_json(text[start:i + 1])
        i += 1


def load(v):
    return json.loads(v) if isinstance(v, str) else v


# ------------------------------------------------------------ page shell ----
CSS = """
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#eef2fb;
 background:radial-gradient(circle at 20% 0,#1d2b55 0,#0b1124 55%,#070b17 100%) fixed;line-height:1.45}
a{color:#7fc4ff}
.wrap{max-width:980px;margin:0 auto;padding:22px 16px 60px}
.top{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;font-size:14px;color:#9fb0d4}
.top a{text-decoration:none;font-weight:600}
h1{font-size:clamp(28px,6vw,46px);margin:18px 0 4px;letter-spacing:.5px}
.sub{color:#9fb0d4;margin:0 0 18px}
.tag{display:inline-block;font-size:12px;font-weight:700;letter-spacing:1px;text-transform:uppercase;
 padding:4px 10px;border-radius:20px;background:rgba(245,197,66,.16);color:#f5c542;border:1px solid rgba(245,197,66,.5)}
.card{background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12);border-radius:16px;padding:16px;margin:14px 0}
.card h2{margin:0 0 10px;font-size:20px}
.card h3{margin:0 0 6px;font-size:16px}
.muted{color:#9fb0d4}.small{font-size:13px}
.winner{text-align:center;padding:22px 16px;border-radius:18px;margin:10px 0 18px;
 background:linear-gradient(135deg,rgba(245,197,66,.28),rgba(245,197,66,.06));border:2px solid #f5c542}
.winner .big{font-size:clamp(30px,7vw,52px);font-weight:900;color:#ffd86b;line-height:1.1}
.winner .score{font-size:clamp(22px,5vw,34px);font-weight:800;margin-top:6px}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{padding:7px 8px;border-bottom:1px solid rgba(255,255,255,.09);text-align:left;vertical-align:top}
th{color:#9fb0d4;font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.6px}
td.n,th.n{text-align:center;white-space:nowrap}
.ok{color:#5fe0a5;font-weight:700}.bad{color:#ff7a8a;font-weight:700}.meh{color:#ffcf6b;font-weight:700}
.pill{display:inline-block;padding:2px 9px;border-radius:12px;font-size:12px;font-weight:700;white-space:nowrap}
.dot{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:6px;vertical-align:middle}
.opt{display:block;padding:6px 10px;margin:4px 0;border-radius:9px;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.08);font-size:14px}
.opt.right{border-color:#5fe0a5;background:rgba(95,224,165,.14)}
.opt.wrongpick{border-color:#ff7a8a;background:rgba(255,122,138,.14)}
.opt b{display:inline-block;width:20px;color:#9fb0d4}
.note{font-size:13px;color:#c7d3ee;margin-top:6px;font-style:italic}
.foot{margin-top:30px;text-align:center;font-size:13px;color:#7e8db0}
"""


def page(title, kicker, body):
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)} · HHB Annual Dinner &amp; Gala 2026</title>
<style>{CSS}</style></head>
<body><div class="wrap">
<div class="top"><a href="/annual-dinner/programme">&laquo; Programme &amp; Menu</a>
<span>HHB Annual Dinner &amp; Gala · Sat 5 Dec 2026</span></div>
<h1>{E(title)}</h1>
<p class="sub"><span class="tag">{E(kicker)}</span></p>
{body}
<div class="foot">A record of the game as it was played on the night, rebuilt from the game's own saved results.</div>
</div></body></html>
"""


# --------------------------------------------------------- Acronym game ----
def build_acronym(state, game_html):
    text = Path(game_html).read_text(encoding="utf-8")
    sets = literal_after(text, "const SETS =")
    res = load(state["hhbAcronymFaceoff2026"])
    teen = sum(r["score"] for k, r in res.items() if sets[k]["side"] == "teen")
    parent = sum(r["score"] for k, r in res.items() if sets[k]["side"] == "parent")
    win = "Teens" if teen > parent else "Parents"

    rows = []
    for k in sorted(res):  # only the sets that were played (no Parent Team 2 on the night)
        s, r = sets[k], res[k]
        asked = sum(a is not None for a in r["answers"])
        rows.append(f"<tr><td>{E(s['team'])}</td><td>{E(s['kind'])}</td>"
                    f"<td class='n'>{asked}</td><td class='n'><b>{r['score']}</b></td></tr>")

    # Prizes went to the two teen teams: highest score first, runners-up second.
    teens = sorted((k for k in res if sets[k]["side"] == "teen"), key=lambda k: -res[k]["score"])
    prizes = "".join(
        f"<div style='margin-top:6px;font-size:18px'>{medal} <b>{label}:</b> {E(sets[k]['team'])} "
        f"({res[k]['score']} points)</div>"
        for medal, label, k in zip(("🥇", "🥈"), ("First prize", "Runners-up"), teens))

    sections = []
    for k, r in sorted(res.items()):
        s = sets[k]
        colour = "#3fb6ff" if s["side"] == "teen" else "#ff7a59"
        qs = []
        for i, q in enumerate(s["questions"]):
            ans = r["answers"][i]
            if ans is None:
                continue
            acr, opts, right = q[0], q[1], q[2]
            note = q[3] if len(q) > 3 else ""
            pick = r["picks"][i]
            o = []
            for j, t in enumerate(opts):
                cls = "right" if j == right else ("wrongpick" if j == pick else "")
                mark = " ✓" if j == right else (" ✗ their answer" if j == pick else "")
                if j == right and j == pick:
                    mark = " ✓ their answer"
                o.append(f"<span class='opt {cls}'><b>{LET[j]}</b>{E(t)}<span class='small'>{mark}</span></span>")
            verdict = "<span class='ok'>Correct +1</span>" if ans == "correct" else "<span class='bad'>Wrong</span>"
            qs.append(f"<div class='card'><h3>{i + 1}. {E(acr)} &nbsp;{verdict}</h3>{''.join(o)}"
                      + (f"<div class='note'>{E(note)}</div>" if note else "") + "</div>")
        asked = len(qs)
        timeout = (f"<p class='muted small'>The 30-second clock ran out after {asked} of 10 acronyms.</p>"
                   if r.get("timeLeft") == 0 and asked < len(s["questions"]) else "")
        sections.append(f"<h2 style='color:{colour};margin-top:28px'>{E(s['team'])}: {r['score']} point"
                        f"{'s' if r['score'] != 1 else ''}</h2><p class='muted'>Set {k} · {E(s['kind'])}</p>"
                        f"{timeout}{''.join(qs)}")

    body = f"""
<div class="winner"><div class="muted">Winners</div><div class="big">{win}!</div>
<div class="score"><span style="color:#3fb6ff">Teens {teen}</span> &nbsp;–&nbsp; <span style="color:#ff7a59">{parent} Parents</span></div>{prizes}</div>
<p>Teens guessed old-school acronyms, parents guessed teen-speak. Each team had 30 seconds to get through as many
as it could, one point per correct answer.</p>
<div class="card"><h2>Scoreboard</h2><table><thead><tr><th>Team</th><th>Set</th><th class="n">Answered</th><th class="n">Score</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
{''.join(sections)}"""
    (OUT / "acronym-faceoff.html").write_text(
        page("Acronym Faceoff: Teens vs Parents", "Teens game · Final result", body), encoding="utf-8")


# --------------------------------------------------------- Surprise game ----
def build_surprise(state, game_html):
    text = Path(game_html).read_text(encoding="utf-8")
    qs = literal_after(text, "const QUESTIONS =")
    W = [q for q in qs if q["bowler"] == "wasim"]
    B = [q for q in qs if q["bowler"] == "bumrah"]
    s = load(state["hhb-fast-bowler-debate-v1"])
    ra, rt = s["resA"], s["resT"]
    a, t = sum(ra), sum(rt)
    winner = "Altamash" if s["winner"] == "A" else "Thomas"

    def circles(res):
        return " ".join("<span class='ok'>●</span>" if x else "<span class='bad'>●</span>" for x in res)

    def qcard(who, bowler, q, ok):
        o = "".join(f"<span class='opt {'right' if j == q['answer'] else ''}'><b>{LET[j]}</b>{E(x)}"
                    f"{' <span class=small>✓</span>' if j == q['answer'] else ''}</span>"
                    for j, x in enumerate(q["options"]))
        v = "<span class='ok'>Scored ⚽</span>" if ok else "<span class='bad'>Missed ✗</span>"
        return (f"<div class='card'><h3>{E(who)} on {E(bowler)} &nbsp;{v}</h3><p style='margin:0 0 6px'>{E(q['q'])}</p>{o}"
                + (f"<div class='note'>{E(q['note'])}</div>" if q.get("note") else "") + "</div>")

    rounds = []
    for r in range(len(ra)):
        dec = ""
        if s.get("decidedAt") == r:
            dec = f"<p class='meh'>🏆 Winner decided: {E(winner)} could no longer be caught.</p>"
        rounds.append(f"<h2 style='margin-top:26px'>Round {r + 1}</h2>{dec}<div class='grid'>"
                      f"{qcard('Altamash', 'Wasim Akram', W[r], ra[r])}{qcard('Thomas', 'Jasprit Bumrah', B[r], rt[r])}</div>")

    body = f"""
<div class="winner"><div class="muted">Winner</div><div class="big">{E(winner)}</div>
<div class="score">Altamash {a} – {t} Thomas</div></div>
<p>Who Wants to Be a Millionaire meets a penalty shootout. <b style="color:#7fe3a5">Altamash</b> answered on
<b>Wasim Akram</b>, <b style="color:#9cc0ff">Thomas</b> on <b>Jasprit Bumrah</b>. A right answer scores,
a wrong one is a miss. Five rounds.</p>
<div class="card"><table><tbody>
<tr><td><b>Altamash</b> · Wasim Akram</td><td class="n" style="font-size:20px">{circles(ra)}</td><td class="n"><b>{a}</b></td></tr>
<tr><td><b>Thomas</b> · Jasprit Bumrah</td><td class="n" style="font-size:20px">{circles(rt)}</td><td class="n"><b>{t}</b></td></tr>
</tbody></table></div>
{''.join(rounds)}
<p class="muted small">The game saved whether each answer was right, not which wrong option was picked, so misses
show the correct answer only.</p>"""
    (OUT / "surprise-game.html").write_text(
        page("The Great Fast Bowler Debate", "Surprise Game · Final result", body), encoding="utf-8")


# ------------------------------------------------------------ Top 10 game ----
LOG_RE = re.compile(r"^(?P<team>.+?): (?:(?P<hit>.+?) ✓ \+(?P<pts>\d+)|“(?P<guess>.+?)” (?:(?P<close>so close \((?P<rank>.+)\))|✗))$")


def build_top10(state):
    t = load(state["hhb-top10-v1"])
    S, SET = t["S"], t["SET"]
    hist = [json.loads(h) for h in t["history"]]
    teams = S["teams"]
    colour = {x["name"]: x["color"] for x in teams}
    names = [x["name"] for x in teams]

    # The last saved snapshot of each question (pos) still on the undo stack.
    by_pos = {}
    for h in hist:
        by_pos[h["pos"]] = h
    by_pos[S["pos"]] = S
    end_scores = {p: [x["score"] for x in h["teams"]] for p, h in by_pos.items()}

    final = sorted(teams, key=lambda x: -x["score"])
    played = S["pos"] + 1

    def team_html(name):
        return f"<span class='dot' style='background:{colour.get(name, '#888')}'></span>{E(name)}"

    stand = "".join(f"<tr><td class='n'>{i + 1}</td><td>{team_html(x['name'])}</td><td class='n'><b>{x['score']}</b></td></tr>"
                    for i, x in enumerate(final))

    # Running totals table
    first_known = min(by_pos)
    start_first = [s - sum(int(m.group("pts")) for line in by_pos[first_known]["q"]["log"]
                           if (m := LOG_RE.match(line)) and m.group("pts") and m.group("team") == names[i])
                   for i, s in enumerate(end_scores[first_known])]
    head = "".join(f"<th class='n'>Q{p + 1}</th>" for p in range(first_known, played))
    run_rows = []
    for i, nm in enumerate(names):
        cells = "".join(f"<td class='n'>{end_scores[p][i]}</td>" for p in range(first_known, played))
        run_rows.append(f"<tr><td>{team_html(nm)}</td><td class='n'>{start_first[i]}</td>{cells}</tr>")
    run = (f"<div class='card'><h2>Running totals</h2><div style='overflow-x:auto'><table><thead><tr><th>Team</th>"
           f"<th class='n'>After Q{first_known}</th>{head}</tr></thead><tbody>{''.join(run_rows)}</tbody></table></div>"
           f"<p class='muted small'>Totals after each question.</p></div>")

    qhtml = []
    for p in range(played):
        q = SET["questions"][S["order"][p]]
        snap = by_pos.get(p)
        board = []
        if snap:
            rev = snap["q"]["revealed"]
            for rank, ans in enumerate(q["answers"], start=1):
                who = rev.get(str(rank))
                pts = 11 - rank
                if who is None or who == -1:
                    got = "<span class='muted'>Nobody</span>"
                    cls = ""
                else:
                    got = team_html(names[who])
                    cls = " style='background:rgba(95,224,165,.08)'"
                board.append(f"<tr{cls}><td class='n'>{rank}</td><td>{E(ans['answer'])}"
                             f"<div class='muted small'>{E(str(ans.get('stat', '')))}</div></td>"
                             f"<td class='n'>{pts}</td><td>{got}</td></tr>")
            turns = []
            for k, line in enumerate(snap["q"]["log"], start=1):
                m = LOG_RE.match(line)
                if not m:
                    turns.append(f"<tr><td class='n'>{k}</td><td colspan='2'>{E(line)}</td></tr>")
                    continue
                if m.group("hit"):
                    res = f"<span class='ok'>{E(m.group('hit'))} ✓ +{m.group('pts')}</span>"
                elif m.group("close"):
                    res = f"<span class='meh'>“{E(m.group('guess'))}”: so close, {E(m.group('rank'))}</span>"
                else:
                    res = f"<span class='bad'>“{E(m.group('guess'))}” ✗</span>"
                turns.append(f"<tr><td class='n'>{k}</td><td>{team_html(m.group('team'))}</td><td>{res}</td></tr>")
            detail = (f"<div class='grid'><div><h3>The board</h3><table><thead><tr><th class='n'>#</th><th>Answer</th>"
                      f"<th class='n'>Pts</th><th>Found by</th></tr></thead><tbody>{''.join(board)}</tbody></table></div>"
                      f"<div><h3>Every guess, in order</h3><table><thead><tr><th class='n'>Turn</th><th>Team</th><th>Guess</th>"
                      f"</tr></thead><tbody>{''.join(turns)}</tbody></table></div></div>")
        else:
            rows = "".join(f"<tr><td class='n'>{r}</td><td>{E(a['answer'])}<div class='muted small'>{E(str(a.get('stat', '')))}</div></td>"
                           f"<td class='n'>{11 - r}</td></tr>" for r, a in enumerate(q["answers"], start=1))
            detail = (f"<p class='muted small'>This question was played, but the game only kept its last 40 moves, so "
                      f"who found which answer wasn't saved. Here is the full top 10.</p>"
                      f"<table><thead><tr><th class='n'>#</th><th>Answer</th><th class='n'>Pts</th></tr></thead><tbody>{rows}</tbody></table>")
        notes = " ".join(E(x) for x in (q.get("note"), q.get("afterNote")) if x)
        near = "; ".join(f"{E(n["answer"])}, {E(n["rank"])}" for n in q.get("nearMisses", []))
        qhtml.append(f"<div class='card'><div class='muted small'>Question {p + 1} · {E(q['category'])}</div>"
                     f"<h2 style='margin-top:4px'>{E(q['question'])}</h2>"
                     + (f"<p class='note'>{notes}</p>" if notes else "") + detail
                     + (f"<p class='muted small' style='margin-top:10px'>Near misses (just outside the top 10): {near}</p>" if near else "")
                     + f"<p class='muted small'>Source: {E(q.get('source', ''))}</p></div>")

    win = final[0]
    body = f"""
<div class="winner"><div class="muted">Winners</div><div class="big">{E(win['name'])}</div>
<div class="score">{win['score']} points</div></div>
<p>Five teams took turns naming answers from a hidden top 10. The higher an answer sat on the list, the more it
scored: #1 was worth 10 points and #10 was worth 1. {played} questions were played.</p>
<div class="card"><h2>Final standings</h2><table><thead><tr><th class="n">#</th><th>Team</th><th class="n">Points</th></tr></thead>
<tbody>{stand}</tbody></table></div>
{run}
{''.join(qhtml)}"""
    (OUT / "top10-game.html").write_text(page(SET["title"], "Family Fortunes · Final result", body), encoding="utf-8")


if __name__ == "__main__":
    state = json.loads(STATE.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    build_acronym(state, sys.argv[1])
    build_surprise(state, sys.argv[2])
    build_top10(state)
    print("written to", OUT)
