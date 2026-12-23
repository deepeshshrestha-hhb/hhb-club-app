/* Phone ballot for the Daiquiri with Deepesh Rapid Fire vote. */
(function () {
  "use strict";
  var state = window.DAIQUIRI_STATE;
  var busy = false;
  var cards = Array.prototype.slice.call(document.querySelectorAll(".choice"));
  var heading = document.getElementById("heading");
  var note = document.getElementById("note");
  var error = document.getElementById("error");

  function nameOf(id) {
    return document.querySelector('.choice[data-id="' + id + '"] .name').textContent;
  }

  function render() {
    var mine = state.my_vote, results = state.results;
    document.body.classList.toggle("has-result", !!results);
    if (results) {
      var tie = results.winners.length > 1;
      heading.textContent = tie ? "It’s a tie!" : nameOf(results.winners[0]) + " wins!";
      note.textContent = tie ? "Two champions of the Rapid Fire round." : "Champion of the Rapid Fire round.";
    } else if (state.status === "open") {
      heading.textContent = mine ? "Your vote is in for " + nameOf(mine) : "Who won the Rapid Fire?";
      note.textContent = mine ? "Changed your mind? Tap the other one before voting closes."
                              : "Quicker, wittier, cheekier: tap your winner.";
    } else {
      heading.textContent = "Voting is closed";
      note.textContent = (mine ? "You voted for " + nameOf(mine) + ". " : "") + "Eyes on the TV for the result!";
    }
    cards.forEach(function (card) {
      var id = card.dataset.id, picked = mine === id;
      card.classList.toggle("picked", picked);
      card.classList.toggle("winner", !!results && results.winners.indexOf(id) >= 0);
      card.setAttribute("aria-pressed", picked ? "true" : "false");
      card.disabled = busy || state.status !== "open";
      card.querySelector("[data-tag]").textContent =
        results ? results.percent[id] + "%" : picked ? "✓ Your vote" : state.status === "open" ? "Tap to vote" : "";
    });
  }

  function vote(id) {
    if (busy) return;
    busy = true;
    error.textContent = "";
    render();
    note.textContent = "Sending your vote…";
    fetch("/party/daiquiri/api/vote", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ choice: id })
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (d.state) state = d.state;
      if (!d.ok) error.textContent = d.error;
    }).catch(function () {
      error.textContent = "That didn’t send. Check your connection and tap again.";
    }).then(function () { busy = false; render(); });
  }

  cards.forEach(function (card) {
    card.addEventListener("click", function () { vote(card.dataset.id); });
  });

  function poll() {
    if (busy || document.hidden || state.results) return;
    fetch("/party/daiquiri/api/state").then(function (r) { return r.json(); }).then(function (s) {
      if (!busy) { state = s; render(); }
    }).catch(function () {});
  }
  // Jittered so a roomful of phones doesn't hit the free-tier server in step.
  setInterval(poll, 4500 + Math.random() * 1500);
  document.addEventListener("visibilitychange", poll);
  render();
})();
