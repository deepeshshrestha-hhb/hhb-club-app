/* Player's phone for the Age Ordering Game: arrows or drag to sort, then submit. */
(function () {
  "use strict";
  var game = window.AGE_GAME, state = game.state, order = state.order.slice();
  var API = "/party/age-ordering-game/api/" + game.pid + "/";
  var seq = 0, sending = false, unsent = false, submitting = false, drag = null, armed = null;
  var heading = document.getElementById("heading"), note = document.getElementById("note");
  var error = document.getElementById("error"), list = document.getElementById("rows");
  var startButton = document.getElementById("start"), submitButton = document.getElementById("submit");
  var rows = Array.from(list.querySelectorAll("li"));

  function render() {
    var r = state.result, done = state.mine && state.submitted;
    document.body.dataset.screen = !state.mine ? "start" : done ? "done" : "play";
    if (!state.mine) {
      heading.textContent = "Sort " + game.group + " by age";
      note.textContent = state.started ? "Another phone is already playing as " + game.name + "."
        : "Getting into our Group is tough! Put them in order, oldest at the top. You need " + game.pass_mark + "% to get in.";
      startButton.hidden = state.started;
    } else if (!done) {
      heading.textContent = "Sort " + game.group + " by age";
      note.textContent = "Oldest at the top. Tap the arrows or drag the dots.";
    } else if (r) {
      heading.textContent = r.percent + "%: " + (r.passed ? "you’re in the Group!" : "not in the Group!");
      note.textContent = r.correct + " of " + r.total + " in the right spot.";
    } else {
      heading.textContent = "Your answer is in!";
      note.textContent = "Eyes on the TV for the results.";
    }
    rows.forEach(function (li) {
      var i = order.indexOf(li.dataset.name), right = done && r ? r.spots[i] : null;
      if (!drag || drag.li !== li) li.style.transform = "translateY(" + i * 100 + "%)";
      li.querySelector("b").textContent = i + 1;
      li.classList.toggle("right", right === true);
      li.classList.toggle("wrong", right === false);
      li.querySelector("i").textContent = right === true ? "✓" : right === false ? "✗" : "";
      li.querySelector('[data-step="-1"]').disabled = i === 0 || submitting;
      li.querySelector('[data-step="1"]').disabled = i === rows.length - 1 || submitting;
    });
    submitButton.disabled = submitting;
    submitButton.classList.toggle("armed", !!armed);
    submitButton.textContent = submitting ? "Sending…" : armed ? "Sure? Tap again to submit" : "Submit my answer";
  }

  function post(action, body) {
    seq++;                               // drop any poll already on its way
    return fetch(API + action, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {})
    }).then(function (r) { return r.json(); }).then(function (d) { seq++; return d; });
  }

  /* One request at a time, always with the newest order, so moves can't land out of turn. */
  function send() {
    if (sending) { unsent = true; return; }
    sending = true; unsent = false;
    var submit = submitting;
    post(submit ? "submit" : "move", { order: order }).then(function (d) {
      sending = false;
      if (!d.ok) {
        submitting = false; unsent = false;
        error.textContent = d.error;
        render();
        poll();
        return;
      }
      error.textContent = "";
      state = d.state;
      if (submit) { submitting = false; unsent = false; }
      render();
      if (unsent) send();
    }).catch(function () {
      sending = false;
      error.textContent = "Weak connection. Trying again…";
      setTimeout(send, 1500);
    });
  }

  function move(from, to) {
    if (from < 0 || from >= order.length || to < 0 || to >= order.length || from === to || submitting) return;
    order.splice(to, 0, order.splice(from, 1)[0]);
    clearTimeout(armed); armed = null;
    render();
    send();
  }

  startButton.addEventListener("click", function () {
    startButton.disabled = true;
    error.textContent = "";
    post("start").then(function (d) {
      if (d.ok) { state = d.state; order = state.order.slice(); }
      else error.textContent = d.error;
    }).catch(function () { error.textContent = "No connection. Try again."; })
      .then(function () { startButton.disabled = false; render(); });
  });

  submitButton.addEventListener("click", function () {
    if (!armed) {
      armed = setTimeout(function () { armed = null; render(); }, 4000);
    } else {
      clearTimeout(armed); armed = null;
      submitting = true;
      send();
    }
    render();
  });

  rows.forEach(function (li) {
    li.querySelectorAll("button").forEach(function (b) {
      b.addEventListener("click", function (e) {
        // A tap counts for the slot it lands in: the row drawn there may still
        // be sliding away from the last move. (detail is 0 for keyboard clicks.)
        var i = e.detail ? Math.floor((e.clientY - list.getBoundingClientRect().top) / li.offsetHeight)
                         : order.indexOf(li.dataset.name);
        move(i, i + Number(b.dataset.step));
      });
    });
    var grip = li.querySelector(".grip");
    grip.addEventListener("pointerdown", function (e) {
      if (document.body.dataset.screen !== "play" || submitting || drag) return;
      e.preventDefault();
      grip.setPointerCapture(e.pointerId);
      drag = { li: li, id: e.pointerId, y: e.clientY + scrollY, top: order.indexOf(li.dataset.name) * li.offsetHeight };
      li.classList.add("drag");
    });
    grip.addEventListener("pointermove", function (e) {
      if (!drag || drag.li !== li || e.pointerId !== drag.id) return;
      var h = li.offsetHeight, max = h * (rows.length - 1);
      var y = Math.max(0, Math.min(max, drag.top + e.clientY + scrollY - drag.y));
      li.style.transform = "translateY(" + y + "px)";
      move(order.indexOf(li.dataset.name), Math.round(y / h));
    });
    function drop() {
      if (!drag || drag.li !== li) return;
      drag = null;
      li.classList.remove("drag");
      render();
    }
    grip.addEventListener("pointerup", drop);
    grip.addEventListener("pointercancel", drop);
  });

  function poll() {
    if (sending || submitting || drag || document.hidden) return;
    var mine = seq;
    fetch(API + "state").then(function (r) { return r.json(); }).then(function (s) {
      if (mine !== seq || sending || submitting || drag) return;
      // While playing, this phone's own order is the newest one.
      if (!(s.mine && state.mine && !s.submitted)) order = s.order.slice();
      state = s;
      render();
    }).catch(function () {});
  }
  setInterval(poll, 2000);
  document.addEventListener("visibilitychange", poll);

  function stayAwake() {
    if (navigator.wakeLock && !document.hidden) navigator.wakeLock.request("screen").catch(function () {});
  }
  document.addEventListener("visibilitychange", stayAwake);
  stayAwake();
  render();
})();
