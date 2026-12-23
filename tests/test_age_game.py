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
        ags.start("ayush", "a")
        ags.update("ayush", "a", with_correct(4))
        tv = ags.get_tv_state()["players"]["ayush"]
        self.assertEqual((tv["order"], tv["result"]), (with_correct(4), None))
        state, _ = ags.update("ayush", "a", with_correct(5), submit=True)
        self.assertIsNone(state["result"])  # phone waits for the TV
        self.assertEqual(ags.get_tv_state()["players"]["ayush"]["result"]["correct"], 5)
        self.assertIsNotNone(ags.update("ayush", "a", LADIES)[1])
        later = ags.time.time() + ags.PHONE_RESULT_DELAY
        with mock.patch.object(ags.time, "time", return_value=later):
            self.assertEqual(ags.get_phone_state("ayush", "a")["result"]["correct"], 5)

    def test_bad_lists_rejected(self):
        ags.start("ayush", "a")
        for bad in (None, "x", [], LADIES[:8], LADIES[:8] + LADIES[:1], [1] * 9, [{}] * 9):
            self.assertIsNotNone(ags.update("ayush", "a", bad)[1])

    def test_answers_only_after_both_submit_and_reset(self):
        ags.start("ayush", "a")
        ags.update("ayush", "a", LADIES, submit=True)
        self.assertIsNotNone(ags.host_action("show")[1])
        ags.start("prakriti", "p")
        ags.update("prakriti", "p", ags.PLAYERS["prakriti"]["answer"], submit=True)
        self.assertIsNone(ags.get_tv_state()["answers"])
        self.assertEqual(ags.host_action("show")[0]["answers"]["ayush"], LADIES)
        state, _ = ags.host_action("reset", "ayush")
        self.assertIsNone(state["answers"])
        self.assertFalse(state["players"]["ayush"]["started"])
        self.assertTrue(state["players"]["prakriti"]["submitted"])


if __name__ == "__main__":
    unittest.main()
