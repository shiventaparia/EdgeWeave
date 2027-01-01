"""Negative controls for the saved two-chip capture and its replay."""
from pathlib import Path
import hashlib
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from unittest.mock import patch

from assemble import assemble
from i2c_pair import CAPTURE, TARGET, bounded_source, routed
from pair_trace import audit, compress, expand, waveform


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
