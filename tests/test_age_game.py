"""Age Ordering Game rules. Run: python -m unittest tests.test_age_game"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services import age_game_service as ags

LADIES = ags.PLAYERS["ayush"]["answer"]


def with_correct(n):
    """A list with exactly n names in the right spot (n can't be 8)."""
    return LADIES[:n] + LADIES[n + 1:] + LADIES[n:n + 1]


class AgeGameTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (mock.patch.object(ags, "DATA_PATH", Path(tmp.name) / "game.json"),
                  mock.patch.object(ags, "_upload_pending", True)):  # no upload timers
            p.start()
            self.addCleanup(p.stop)

    def join_and_go(self):
        ags.start("ayush", "a")
        ags.start("prakriti", "p")
        self.assertIsNone(ags.host_action("start")[1])

    def at(self, seconds):
        """Pretend it's this many seconds from now."""
        return mock.patch.object(ags.time, "time", return_value=ags.time.time() + seconds)

    def test_host_sets_the_minutes(self):
        for bad in (0, 31, "4", True, float("nan")):
            self.assertIsNotNone(ags.host_action("minutes", minutes=bad)[1], bad)
        self.assertEqual(ags.get_tv_state()["minutes"], 3)
        self.assertIsNone(ags.host_action("minutes", minutes=4)[1])
        for pid in ags.PLAYERS:
            ags.start(pid, "a" * 32)
        ags.host_action("reset", "ayush")
        self.assertEqual(ags.get_tv_state()["minutes"], 4)  # a reset keeps it
        ags.start("ayush", "a" * 32)
        self.assertIsNotNone(ags.host_action("start", minutes=0)[1])
        self.assertIsNone(ags.get_tv_state()["time_left"])
        self.assertIsNone(ags.host_action("start", minutes=4.5)[1])
        self.assertAlmostEqual(ags.get_tv_state()["time_left"], 270, delta=1)
        self.assertIsNone(ags.host_action("minutes", minutes=4.5)[1])
        self.assertIsNotNone(ags.host_action("minutes", minutes=9)[1])  # not mid-game
        self.assertAlmostEqual(ags.get_tv_state()["time_left"], 270, delta=1)

    def test_timer_needs_both_and_gates_play(self):
        ags.start("ayush", "a")
        self.assertIsNotNone(ags.host_action("start")[1])
        self.assertIsNotNone(ags.update("ayush", "a", LADIES)[1])  # not started yet
        self.assertIsNone(ags.get_tv_state()["time_left"])
        self.join_and_go()
        self.assertAlmostEqual(ags.get_tv_state()["time_left"], ags.DEFAULT_MINUTES * 60, delta=1)
        self.assertIsNotNone(ags.host_action("start")[1])  # can't restart a running clock
        self.assertIsNone(ags.update("ayush", "a", LADIES)[1])

    def test_time_up_takes_what_they_have(self):
        self.join_and_go()
        ags.update("prakriti", "p", ags.PLAYERS["prakriti"]["answer"], submit=True)
        ags.update("ayush", "a", with_correct(4))
        with self.at(ags.DEFAULT_MINUTES * 60 + ags.GRACE + 1):
            tv = ags.get_tv_state()
            self.assertEqual([(p["submitted"], p["timed_out"]) for p in tv["players"].values()],
                             [(True, True), (True, False)])
            self.assertIsNotNone(ags.update("ayush", "a", LADIES)[1])
            state, _ = ags.host_action("reveal")
            self.assertEqual(state["players"]["ayush"]["result"]["correct"], 4)
            self.assertIsNone(ags.host_action("reset", "ayush")[0]["time_left"])

    def test_starts_alphabetical_with_nine_each(self):
        for player in ags.get_tv_state()["players"].values():
            self.assertEqual(player["order"], sorted(player["order"]))
            self.assertEqual(len(set(player["order"])), 9)

    def test_pass_mark_is_four_of_nine(self):
        for n, percent, passed in ((0, 0, False), (3, 33, False), (4, 44, True), (9, 100, True)):
            r = ags.score("ayush", with_correct(n))
            self.assertEqual((r["correct"], r["percent"], r["passed"]), (n, percent, passed))

    def test_one_phone_per_player(self):
        self.assertTrue(ags.start("ayush", "a")[0]["mine"])
        self.assertIsNone(ags.start("ayush", "a")[1])  # reload is fine
        self.assertIsNotNone(ags.start("ayush", "b")[1])
        self.assertIsNotNone(ags.update("ayush", "b", LADIES)[1])
        self.assertIsNone(ags.start("prakriti", "b")[1])

    def test_moves_show_live_and_submit_locks(self):
        self.join_and_go()
        ags.update("ayush", "a", with_correct(4))
        tv = ags.get_tv_state()["players"]["ayush"]
        self.assertEqual((tv["order"], tv["result"]), (with_correct(4), None))
        state, _ = ags.update("ayush", "a", with_correct(5), submit=True)
        self.assertTrue(state["submitted"])
        self.assertIsNotNone(ags.update("ayush", "a", LADIES)[1])

    def submit_both(self):
        if ags.get_tv_state()["time_left"] is None:
            self.join_and_go()
        for pid, phone in (("ayush", "a"), ("prakriti", "p")):
            ags.update(pid, phone, ags.PLAYERS[pid]["answer"], submit=True)

    def test_scores_wait_for_the_host_then_the_tv(self):
        self.join_and_go()
        ags.update("ayush", "a", LADIES, submit=True)
        self.assertIsNotNone(ags.host_action("reveal")[1])  # Prakriti isn't done
        self.submit_both()
        tv = ags.get_tv_state()
        self.assertEqual([p["result"] for p in tv["players"].values()], [None, None])
        self.assertIsNone(ags.get_phone_state("ayush", "a")["result"])
        state, _ = ags.host_action("reveal")
        self.assertEqual([p["result"]["percent"] for p in state["players"].values()], [100, 100])
        self.assertIsNotNone(ags.host_action("reveal")[1])  # only once
        self.assertIsNone(ags.get_phone_state("ayush", "a")["result"])  # phone waits for the TV
        later = ags.time.time() + ags.PHONE_RESULT_DELAY
        with mock.patch.object(ags.time, "time", return_value=later):
            self.assertEqual(ags.get_phone_state("ayush", "a")["result"]["correct"], 9)

    def test_bad_lists_rejected(self):
        self.join_and_go()
        for bad in (None, "x", [], LADIES[:8], LADIES[:8] + LADIES[:1], [1] * 9, [{}] * 9):
            self.assertIsNotNone(ags.update("ayush", "a", bad)[1])

    def test_answers_only_after_reveal_and_reset(self):
        self.submit_both()
        self.assertIsNotNone(ags.host_action("show")[1])
        self.assertIsNone(ags.host_action("reveal")[0]["answers"])
        self.assertEqual(ags.host_action("show")[0]["answers"]["ayush"], LADIES)
        state, _ = ags.host_action("reset", "ayush")
        self.assertEqual((state["revealed"], state["answers"]), (False, None))
        self.assertFalse(state["players"]["ayush"]["started"])
        self.assertTrue(state["players"]["prakriti"]["submitted"])
        self.assertIsNone(state["players"]["prakriti"]["result"])


if __name__ == "__main__":
    unittest.main()
