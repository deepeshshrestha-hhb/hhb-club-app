/* TV screen for the Age Ordering Game: follows both phones live.
   The host's Reveal plays the drama (10s), ticks both lists off together, then
   shows both scores. If that gets longer than about 13s, raise
   PHONE_RESULT_DELAY in age_game_service.py so the phones don't spoil it. */
(function () {
  "use strict";
  var API = "/party/age-ordering-game/api/";
  var LINES = ["Checking with the uncles…", "Double-checking with the aunties…",
               "Passport DOB v real DOB: validating…", "Asking who was senior at school…",
               "The Group has made its decision…"];
  var LINE_MS = 2000, TICK_MS = 200, PAUSE_MS = 600;
  var state = null, seq = 0, runs = 0;
  var revealing = 0;         // id of the running reveal; 0 when none
  var line = document.getElementById("line");
  var revealButton = document.getElementById("reveal"), startButton = document.getElementById("start");
  var minutesBox = document.getElementById("minutes-box"), minutes = document.getElementById("minutes");
  var ui = {};
  var message = document.getElementById("message");
  var answersButton = document.getElementById("answers");

  document.querySelectorAll("[data-board]").forEach(function (board) {
    var pid = board.dataset.board, card = document.querySelector('[data-card="' + pid + '"]');
    ui[pid] = { rows: Array.from(board.querySelectorAll(".picks li")), answer: board.querySelector(".answer"), card: card,
                status: card.querySelector(".status"), board: board, stamp: card.querySelector(".stamp"),
                task: board.querySelector("h2 span") };
    ui[pid].taskText = ui[pid].task.textContent;
  });

  /* The server says how long is left; each screen counts down in between. */
  var clock = document.getElementById("clock"), deadline = null;
  function syncClock(left) {
    var d = left === null ? null : Date.now() + left * 1000;
    if (d === null || deadline === null || Math.abs(d - deadline) > 400) deadline = d;
  }
  function secondsLeft() { return deadline === null ? null : Math.max(0, Math.ceil((deadline - Date.now()) / 1000)); }
  function showClock(on) {
    var s = on ? secondsLeft() : null;
    clock.textContent = s === null ? "" : Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
    clock.classList.toggle("hurry", s !== null && s <= 30);
  }

  function place(u, order, before) {
    u.rows.forEach(function (li) {
      var i = order.indexOf(li.dataset.name);
      li.style.transform = "translateY(" + i * 100 + "%)";
      li.querySelector("b").textContent = i + 1;
      // Light up the ones that were moved; in a swap that's both.
      if (before && before.indexOf(li.dataset.name) !== i) {
        li.classList.add("moved");
        clearTimeout(li.timer);
        li.timer = setTimeout(function () { li.classList.remove("moved"); }, 900);
      }
    });
  }
  function mark(li, right) {
    li.classList.remove("moved");
    li.classList.toggle("right", right === true);
    li.classList.toggle("wrong", right === false);
    li.querySelector("i").textContent = right === true ? "✓" : right === false ? "✗" : "";
  }
  function markAll(u, p) {
    u.rows.forEach(function (li) { mark(li, p.result ? p.result.spots[p.order.indexOf(li.dataset.name)] : null); });
  }
  function say(u, big, text) {
    u.status.textContent = "";
    if (big) { var s = document.createElement("strong"); s.textContent = big; u.status.appendChild(s); }
    u.status.appendChild(document.createTextNode(text));
  }
  /* The right order in its own column, lit up where the player went wrong. */
  function showAnswer(u, p, answer) {
    u.answer.textContent = "";
    (answer || []).forEach(function (name, i) {
      var li = document.createElement("li"), n = document.createElement("b"), who = document.createElement("span");
      n.textContent = i + 1;
      who.textContent = name;
      li.append(n, who);
      li.classList.toggle("missed", !p.result.spots[i]);
      li.style.transform = "translateY(" + i * 100 + "%)";
      u.answer.appendChild(li);
    });
  }
  function showScore(u, p) {
    var r = p.result;
    markAll(u, p);
    u.card.classList.add("scored");
    u.card.classList.toggle("winner", r.passed);   // a pass earns the crown
    say(u, r.percent + "%", r.correct + " of " + r.total + " right. " + (r.passed ? "You’re in!" : "Not in!"));
  }
  function wait(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  async function reveal() {
    var run = revealing = ++runs, players = state.players, pids = Object.keys(ui), i;
    document.body.classList.add("dramatic");
    for (i = 0; i < LINES.length; i++) {
      line.textContent = LINES[i];
      line.classList.remove("pop"); void line.offsetWidth; line.classList.add("pop");
      await wait(LINE_MS);
      if (revealing !== run) return;
    }
    document.body.classList.remove("dramatic");
    await wait(PAUSE_MS);
    for (i = 0; i < 9; i++) {
      if (revealing !== run) return;
      pids.forEach(function (pid) {
        var p = players[pid];
        mark(ui[pid].rows.find(function (li) { return li.dataset.name === p.order[i]; }), p.result.spots[i]);
      });
      await wait(TICK_MS);
    }
    await wait(PAUSE_MS);
    if (revealing !== run) return;
    revealing = 0;
    apply(state);
    if (pids.some(function (pid) { return players[pid].result.passed; })) startConfetti();
  }

  function apply(next) {
    var prev = state, pids = Object.keys(ui);
    function all(key) { return pids.every(function (pid) { return next.players[pid][key]; }); }
    state = next;
    if (!next.revealed) {                // a reset cancels a reveal
      revealing = 0;
      document.body.classList.remove("dramatic");
      if (prev && prev.revealed) stopConfetti();
    }
    var starting = next.revealed && prev && !prev.revealed;
    pids.forEach(function (pid) {
      var u = ui[pid], p = next.players[pid], old = prev && prev.players[pid];
      var name = pid.charAt(0).toUpperCase() + pid.slice(1);
      u.card.classList.toggle("started", p.started);
      // In but not yet scored: stamp the photo and turn the whole list gold.
      var locked = p.submitted && (!next.revealed || starting || !!revealing);
      u.card.classList.toggle("locked", locked);
      u.board.classList.toggle("locked", locked);
      u.stamp.textContent = p.timed_out ? "Time’s up" : "Submitted";
      u.task.textContent = next.answers ? p.result.percent + "% · " + p.result.correct + " of " + p.result.total + " right" : u.taskText;
      if (!next.revealed || starting) {
        u.card.classList.remove("scored", "winner");
        u.rows.forEach(function (li) { mark(li, null); });
        place(u, p.order, old && p.started ? old.order : null);
        say(u, "", p.timed_out ? name + " ran out of time!" : p.submitted ? name + " has submitted!"
          : !p.started ? name + ", scan me!" : next.time_left === null ? name + " is ready!" : name + " is sorting…");
      } else if (!revealing) {
        place(u, p.order);
        if (!u.card.classList.contains("scored")) showScore(u, p);
      }
      if (!prev || !!next.answers !== !!prev.answers) showAnswer(u, p, next.answers && next.answers[pid]);
    });
    document.body.classList.toggle("compare", !!next.answers);
    if (starting) reveal();
    document.body.classList.toggle("timing", next.time_left !== null && !all("submitted"));
    tick();
    if (revealButton) {
      minutesBox.hidden = next.time_left !== null;
      if (document.activeElement !== minutes) minutes.value = next.minutes;
      startButton.hidden = next.time_left !== null || !all("started") || all("submitted");
      revealButton.hidden = next.revealed || !all("submitted");
      answersButton.dataset.action = next.answers ? "hide" : "show";
      answersButton.textContent = next.answers ? "Hide the right order" : "Show the right order";
      answersButton.hidden = !next.revealed || !!revealing;
    }
  }

  function tick() { showClock(document.body.classList.contains("timing")); }
  setInterval(tick, 200);

  /* ---- Host controls ---- */
  var armed = null;
  function disarm() {
    if (!armed) return;
    clearTimeout(armed.timer);
    armed.button.textContent = armed.label;
    armed = null;
  }
  function send(body) {
    return fetch(API + "host", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
    }).then(function (r) { return r.json(); }).then(function (d) {
      seq++;                             // drop any poll sent before this action
      if (d.ok) { syncClock(d.state.time_left); apply(d.state); } else message.textContent = d.error;
    }).catch(function () { message.textContent = "No connection. Try again."; });
  }
  if (minutes) minutes.addEventListener("change", function () {
    message.textContent = "";
    send({ action: "minutes", minutes: Number(minutes.value) });
  });
  document.querySelectorAll(".host button[data-action]").forEach(function (b) {
    b.addEventListener("click", function () {
      message.textContent = "";
      if (b.dataset.action === "reset" && !(armed && armed.button === b)) {
        disarm();
        armed = { button: b, label: b.textContent, timer: setTimeout(disarm, 4000) };
        b.textContent = "Tap again to reset";
        return;
      }
      disarm();
      b.disabled = true;
      var body = { action: b.dataset.action, player: b.dataset.player };
      if (body.action === "start") body.minutes = Number(minutes.value);
      send(body).then(function () { b.disabled = false; });
    });
  });
  var full = document.getElementById("fullscreen");
  if (full) full.addEventListener("click", function () {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen().catch(function () {});
  });

  /* ---- Live updates ---- */
  function poll() {
    var mine = seq;
    fetch(API + "tv-state").then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (s) {
      if (message.textContent === "Reconnecting…") message.textContent = "";
      if (mine === seq) { syncClock(s.time_left); apply(s); }
    }).catch(function () { message.textContent = "Reconnecting…"; })
      .then(function () { setTimeout(poll, 500); });
  }

  /* ---- Decoration (as in daiquiri_tv.js) ---- */
  var box = document.getElementById("sparkles");
  for (var i = 0; i < 36; i++) {
    var s = document.createElement("i"), size = 2 + Math.random() * 4;
    s.style.cssText = "width:" + size + "px;height:" + size + "px;left:" + Math.random() * 100 + "%;top:" +
      Math.random() * 70 + "%;animation-delay:" + Math.random() * 3.4 + "s;animation-duration:" + (2.4 + Math.random() * 2.6) + "s";
    box.appendChild(s);
  }

  var canvas = document.getElementById("confetti"), ctx = canvas.getContext("2d"), frame = null;
  function stopConfetti() {
    cancelAnimationFrame(frame);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
  }
  function startConfetti() {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    stopConfetti();
    var W = canvas.width = innerWidth, H = canvas.height = innerHeight, t0 = performance.now(), last = t0;
    var colours = ["#e8c877", "#c99a3c", "#e4573d", "#ff8a70", "#fff3d4", "#1b8a7a"];
    var bits = Array.from({ length: 220 }, function () {
      return { x: Math.random() * W, y: -Math.random() * H, w: 6 + Math.random() * 8, v: H * (0.22 + Math.random() * 0.25),
               a: Math.random() * 6, s: 2 + Math.random() * 5, c: colours[Math.floor(Math.random() * colours.length)] };
    });
    (function draw(now) {
      var dt = Math.min(0.05, Math.max(0, (now - last) / 1000)), age = now - t0;
      last = now;
      ctx.clearRect(0, 0, W, H);
      bits.forEach(function (b) {
        b.y += b.v * dt; b.a += b.s * dt; b.x += Math.sin(b.a) * 40 * dt;
        if (b.y > H && age < 9000) b.y = -20;
        ctx.save(); ctx.translate(b.x, b.y); ctx.rotate(b.a); ctx.fillStyle = b.c;
        ctx.fillRect(-b.w / 2, -b.w / 4, b.w, b.w / 2); ctx.restore();
      });
      if (age < 14000) frame = requestAnimationFrame(draw); else stopConfetti();
    })(t0);
  }

  // Keep the laptop driving the TV from dimming mid-game.
  function stayAwake() {
    if (navigator.wakeLock && !document.hidden) navigator.wakeLock.request("screen").catch(function () {});
  }
  document.addEventListener("visibilitychange", stayAwake);
  stayAwake();

  syncClock(window.AGE_GAME.time_left);
  apply(window.AGE_GAME);
  poll();
})();
