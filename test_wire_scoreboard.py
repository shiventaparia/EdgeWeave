import unittest
from wire_scoreboard import Result, check_presence

class TestPresenceCapture(unittest.TestCase):
    def test_min_boundaries(self):
        self.assertEqual(check_presence(0,480000,[(495000,0),(555000,1)],960000),Result("ok"))
    def test_max_boundaries(self):
        self.assertEqual(check_presence(0,480000,[(540000,0),(780000,1)],960000),Result("ok"))
    def test_missing_vs_short_capture(self):
        self.assertEqual(check_presence(0,480000,[],539999),Result("capture_incomplete"))
        self.assertEqual(check_presence(0,480000,[],540000),Result("presence_missing_by_deadline",540000))
    def test_late_and_short_mutations(self):
        self.assertEqual(check_presence(0,480000,[(540001,0)],960000),Result("presence_missing_by_deadline",540000))
        self.assertEqual(check_presence(0,480000,[(495000,0),(554999,1)],960000),Result("presence_too_short",554999))
    def test_stuck_low(self):
        self.assertEqual(check_presence(0,480000,[(500000,0)],960000),Result("presence_stuck_low",740000))
    def test_malformed(self):
        with self.assertRaises(ValueError):
            check_presence(0,480000,[(495000,1)],960000)
