"""Negative controls for the saved two-chip capture and its replay."""
from pathlib import Path
import hashlib
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from unittest.mock import patch

from assemble import assemble
from i2c_pair import BOUNDED_CAPTURE, CAPTURE, TARGET, bounded_source, routed
from pair_trace import audit, audit_bounded, compress, expand, expand_bounded, waveform


class PairTests(unittest.TestCase):
    def setUp(self):
        self.data = CAPTURE.read_text(encoding="ascii")
        self.rows = expand(self.data)

    def test_replay(self):
        self.assertEqual(len(assemble(TARGET.read_text(encoding="utf-8"))), 100)
        self.assertEqual(compress(self.rows), self.data)
        self.assertEqual(audit(self.rows), (3726, 3872))
        self.assertEqual(waveform(self.rows), CAPTURE.with_suffix(".svg").read_text(encoding="utf-8"))

    def test_firmware_images(self):
        # A label added to the original target must not change the shipped image.
        for source, length, digest in (
            (TARGET.read_text(encoding="utf-8"), 100,
             "9b5d66a1b266d0777a49210c0c62b8d520851a67c857d0b714a8a186a10dc9bd"),
            (bounded_source(), 107,
             "1a8844b3e574ac78870aca2b5e4f72d0be0ac7e2334a08aeff8f172bf31d9854"),
        ):
            words = assemble(source)
            self.assertEqual(len(words), length)
            data = b"".join(word.to_bytes(3, "big") for word in words)
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)

    def test_hidden_drive(self):
        # Both pulling SDA low at ACK gives exactly the same decoded bus.
        i = 1187
        self.assertEqual(self.rows[i][:6], "100001")
        self.rows[i] = "100101" + self.rows[i][6:]
        with self.assertRaisesRegex(ValueError, "wrong SDA owner"):
            audit(self.rows)

    def test_missed_stretch(self):
        # Keep SCL low but pretend that the controller released a tick later.
        self.rows[3726] = "01101010"
        with self.assertRaisesRegex(ValueError, "stretching"):
            audit(self.rows)

    def test_invalid_capture(self):
        with self.assertRaises(ValueError):
            expand(self.data.replace("cycles,", "bad,", 1))
        for rows in (self.rows[:-1], ["x" * 8] + self.rows[1:]):
            with self.assertRaises(ValueError):
                audit(rows)

    def test_wrong_netlist(self):
        with TemporaryDirectory() as tmp, patch("i2c_pair.CELLS", {}):
            path = Path(tmp)
            with ZipFile(path / "bad.zip", "w") as z:
                z.writestr("tt_submission/tt_um_edgeweave.v", "module wrong; endmodule")
            with self.assertRaisesRegex(ValueError, "verified V3"):
                routed(path, path / "bad.zip", path)


class BoundedPairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.csv = BOUNDED_CAPTURE.read_text(encoding="ascii")
        cls.capture = expand_bounded(cls.csv)

    def test_bounded_example(self):
        path = TARGET.with_name("i2c_target_bounded.ew")
        self.assertEqual(path.read_bytes(), bounded_source().encode("ascii"))

    def test_complete_capture(self):
        self.assertEqual(len(self.capture), 69203)
        self.assertEqual(compress(self.capture), self.csv)
        self.assertEqual(audit_bounded(self.capture),
                         (147, 195, 0, 195, 0, 195, 0, 195, 0, 0, 0, 203, 0, 195, 0))
        with self.assertRaises(ValueError):
            expand(self.csv)  # original capture retains its own expansion limit

    def reject_change(self, i, replacement, reason):
        rows = self.capture.copy()
        self.assertNotEqual(rows[i], replacement)
        rows[i] = replacement
        with self.assertRaisesRegex(ValueError, reason):
            audit_bounded(rows)

    def test_hidden_controller_drive(self):
        # The first address ACK still decodes low when both sides drive.
        self.reject_change(1187, "10010110", "wrong SDA owner")

    def test_hidden_target_drive(self):
        # Controller already drives a zero, so the bus appears unchanged.
        self.reject_change(322, "10010110", "target changed SDA")

    def test_rejected_ack_release(self):
        # Pull down during the last low sample before the silent-host NACK.
        # SDA looks correct again at the actual ACK rising edge.
        self.reject_change(8910, "00011011", "release SDA for NACK")

    def test_rejected_read_cannot_ack(self):
        # Forge a target ACK over the low setup and entire high phase.
        rows = self.capture.copy()
        for i in range(8910, 8970):
            rows[i] = rows[i][0] + "0" + rows[i][2:5] + "1" + rows[i][6:]
        with self.assertRaisesRegex(ValueError, "release SDA for NACK"):
            audit_bounded(rows)

    def test_missing_stop(self):
        rows = self.capture.copy()
        # The controller never releases SDA at the very last STOP.
        for i in range(69134, len(rows)):
            rows[i] = "100100" + rows[i][6:]
        with self.assertRaisesRegex(ValueError, "STOP"):
            audit_bounded(rows)

    def test_bad_sample_and_length(self):
        for invalid in ("11000x00", "1100000", "110000000", None):
            with self.subTest(row=invalid):
                self.reject_change(50, invalid, "invalid bounded sample")
        for rows in ([], self.capture[:-1], self.capture + ["11000000"]):
            with self.assertRaisesRegex(ValueError, "69203"):
                audit_bounded(rows)
        with self.assertRaises(ValueError):
            expand_bounded(self.csv + "1,1,1,0,0,0,0,0,0\n")

    def test_open_drain_resolution(self):
        self.reject_change(100, "11010010", "open-drain")
        self.reject_change(3601, "11001011", "open-drain")

    def test_controller_releases_one_tick_late(self):
        for i in (3601, 8716, 53640, 63785):
            with self.subTest(sample=i):
                self.reject_change(i, "011010" + self.capture[i][6:], "stretch")

    def test_retries_and_early_pop_do_not_stretch(self):
        # Transfer ownership of one low sample without changing the bus.
        self.reject_change(12768, "00001100", "retry.*stretch")
        self.reject_change(44815, "01001000", "early POP.*stretch")

    def test_mailbox_sequence(self):
        self.reject_change(100, "10010000", "mailbox")
