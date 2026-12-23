/* TV screen for the Daiquiri with Deepesh Rapid Fire vote.
   Everything follows the server's status, so the host can run it from the TV
   itself or from a phone logged in as admin: the TV plays the reveal when it
   sees the status change. Timing: if the build-up gets longer, raise
   PHONE_REVEAL_DELAY in daiquiri_vote_service.py so phones don't spoil it. */
(function () {
  "use strict";
  var LINES = ["Counting the votes…", "Checking for bribes…", "Consulting the aunties…", "Shaking it one last time…"];
  var LINE_MS = 2200, DRUM_MS = 4200;

  var body = document.body;
  var state = window.DAIQUIRI_STATE;
  var playing = 0;          // id of the running reveal; 0 when none
  var runs = 0;
  var line = document.getElementById("line");
  var message = document.getElementById("message");
  var buttons = Array.prototype.slice.call(document.querySelectorAll(".host button"));

  function each(sel, fn) { Array.prototype.forEach.call(document.querySelectorAll(sel), fn); }
  function wait(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  function setPhase(p) { body.dataset.phase = p; }
  function setGlass(id, pct, label) {
    var g = document.querySelector('[data-glass="' + id + '"]');
    // Bowl is 118 units deep: 100% = brim, 0% = empty.
    g.querySelector(".liquid").style.transform = "translateY(" + (118 * (1 - pct / 100)) + "px)";
    g.querySelector("[data-pct]").textContent = label || "";
  }

  function render() {
    each("[data-total]", function (el) {
      if (el.textContent !== String(state.total)) {
        el.textContent = state.total;
        el.classList.remove("bump"); void el.offsetWidth; el.classList.add("bump");
      }
    });
    each("[data-votes]", function (el) { el.textContent = state.total === 1 ? "vote in" : "votes in"; });
    buttons.forEach(function (b) {
      b.hidden = !!playing || b.dataset.when.split(" ").indexOf(state.status) < 0;
    });
  }

  function apply(next, first) {
    var before = state.status;
    state = next;
    if (state.status !== "revealed") {
      playing = 0;                       // a reset or reopen cancels a reveal
      stopConfetti();
      each(".plate", function (p) { p.classList.remove("winner"); });
      setPhase(state.status === "open" ? "vote" : "closed");
    } else if (first && state.results) {
      showWinner();
    } else if (first || before !== "revealed") {
      reveal();
    }
    render();
  }

  function showWinner() {
    var r = state.results, tie = r.winners.length > 1;
    each(".plate", function (p) { p.classList.toggle("winner", r.winners.indexOf(p.dataset.plate) >= 0); });
    Object.keys(r.percent).forEach(function (id) { setGlass(id, r.percent[id], r.percent[id] + "%"); });
    line.textContent = tie ? "It’s a tie! Two champions!"
      : document.querySelector('[data-glass="' + r.winners[0] + '"] .glass-name').textContent + " wins!";
    setPhase("winner");
  }

  async function reveal() {
    var run = playing = ++runs;
    function stopped() { return playing !== run; }
    each(".plate", function (p) { p.classList.remove("winner"); });
    render();
    setPhase("counting");

    // Random slosh for suspense only; it says nothing about the real split.
    var ids = ["prakriti", "ayush"], turn = Math.round(Math.random());
    ids.forEach(function (id) { setGlass(id, 0); });
    var slosh = setInterval(function () {
      if (stopped()) { clearInterval(slosh); return; }
      turn = 1 - turn;
      setGlass(ids[turn], 58 + Math.random() * 36);
      setGlass(ids[1 - turn], 12 + Math.random() * 36);
    }, 620);
    for (var i = 0; i < LINES.length; i++) {
      line.textContent = LINES[i];
      await wait(LINE_MS);
      if (stopped()) { clearInterval(slosh); return; }
    }
    clearInterval(slosh);

    setPhase("drum");
    await wait(DRUM_MS);
    // Only an admin screen has the result by now; any other waits for it here.
    while (!stopped() && !state.results) await wait(250);
    if (stopped()) return;

    playing = 0;
    showWinner();
    render();
    startConfetti();
  }

  /* ---- Host controls ---- */
  var armed = null;
  function disarm() {
    if (!armed) return;
    clearTimeout(armed.timer);
    armed.button.textContent = armed.label;
    armed = null;
  }
  // Buttons change place between steps, so ignore taps briefly after each one:
  // a double-click on "Close voting" must not also hit "Reveal the winner".
  function lock(on) { buttons.forEach(function (b) { b.disabled = on; }); }

  buttons.forEach(function (b) {
    b.addEventListener("click", function () {
      var action = b.dataset.action;
      message.textContent = "";
      if (b.dataset.local === "replay") { stopConfetti(); reveal(); return; }
      if (b.dataset.local === "fullscreen") {
        if (document.fullscreenElement) document.exitFullscreen();
        else document.documentElement.requestFullscreen().catch(function () {});
        return;
      }
      if (action === "reset" && !(armed && armed.button === b)) {
        disarm();
        armed = { button: b, label: b.textContent, timer: setTimeout(disarm, 4000) };
        b.textContent = "Tap again to clear";
        return;
      }
      disarm();
      lock(true);
      fetch("/party/daiquiri/api/host", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: action })
      }).then(function (r) { return r.json(); }).then(function (d) {
        seq++;                           // drop any poll sent before this action
        if (d.ok) apply(d.state); else message.textContent = d.error;
      }).catch(function () {
        message.textContent = "No connection. Try again.";
      }).then(function () { setTimeout(function () { lock(false); }, 1000); });
    });
  });

  /* ---- Live updates ---- */
  var seq = 0;
  function poll() {
    var mine = seq;
    fetch("/party/daiquiri/api/tv-state").then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (s) {
      if (message.textContent === "Reconnecting…") message.textContent = "";
      if (mine === seq) apply(s);
    }).catch(function () { message.textContent = "Reconnecting…"; })
      .then(function () { setTimeout(poll, 1500); });
  }

  /* ---- Decoration ---- */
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

  // Keep the laptop driving the TV from dimming mid-show.
  function stayAwake() {
    if (navigator.wakeLock && !document.hidden) navigator.wakeLock.request("screen").catch(function () {});
  }
  document.addEventListener("visibilitychange", stayAwake);
  stayAwake();

  apply(state, true);
  setTimeout(poll, 1500);
})();
