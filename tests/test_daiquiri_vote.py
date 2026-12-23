"""Rapid Fire vote rules. Run: python -m unittest tests.test_daiquiri_vote"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services import daiquiri_vote_service as dvs


class DaiquiriVoteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (mock.patch.object(dvs, "DATA_PATH", Path(tmp.name) / "vote.json"),
                  mock.patch.object(dvs, "_upload")):
            p.start()
            self.addCleanup(p.stop)

    def test_one_vote_per_phone_changeable_until_closed(self):
        dvs.cast_vote("a", "ayush")
        state, _ = dvs.cast_vote("a", "prakriti")
        self.assertEqual((state["total"], state["my_vote"]), (1, "prakriti"))
        dvs.host_action("close")
        self.assertEqual(dvs.cast_vote("b", "ayush"), (None, "Voting has closed."))
        dvs.host_action("reopen")
        self.assertIsNone(dvs.cast_vote("b", "ayush")[1])

    def test_split_stays_secret_until_revealed(self):
        for v, c in (("a", "ayush"), ("b", "ayush"), ("c", "prakriti")):
            dvs.cast_vote(v, c)
        self.assertIsNone(dvs.get_state(is_admin=True)["results"])
        self.assertIsNotNone(dvs.host_action("reveal")[1])  # must close first
        self.assertIsNone(dvs.host_action("close")[0]["results"])
        state, _ = dvs.host_action("reveal")
        self.assertEqual(state["results"], {"percent": {"prakriti": 33.3, "ayush": 66.7}, "winners": ["ayush"]})
        self.assertIsNone(dvs.get_state("a")["results"])  # phones wait for the TV
        with mock.patch.object(dvs.time, "time", return_value=dvs.time.time() + dvs.PHONE_REVEAL_DELAY):
            self.assertEqual(dvs.get_state("a")["results"]["winners"], ["ayush"])

    def test_tie_and_empty(self):
        self.assertEqual(dvs.compute_results({"a": "ayush", "b": "prakriti"})["winners"], ["prakriti", "ayush"])
        self.assertEqual(dvs.host_action("close"), (None, "No votes yet."))
        self.assertEqual(dvs.cast_vote("a", "someone")[0], None)

    def test_reset(self):
        dvs.cast_vote("a", "ayush")
        dvs.host_action("close")
        state, _ = dvs.host_action("reset")
        self.assertEqual((state["status"], state["total"]), ("open", 0))


if __name__ == "__main__":
    unittest.main()
