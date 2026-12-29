from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from trace_view import render


class TraceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "report.html"
        self.row = "1 0 03 02 "

    def test_highlight(self):
        for pins, label in (("10", "SCL"), ("01", "SDA"), ("11", "SCL + SDA")):
            with self.subTest(label=label):
                path = self.path.with_name(pins + ".html")
                render(path, [self.row + "00"] * 3,
                       [self.row + p for p in ("00", pins, "01")], 1)
                html = path.read_text(encoding="utf-8")
                self.assertIn(f"First difference on {label}</h1>", html)
                self.assertIn("differences=[1, 2]", html)
                self.assertNotIn("https://", html)

    def test_invalid_rows(self):
        for row in ("", "01", "x 0 00 00 01", "1 0 ab cd x0", "1 0 ff ff 001", None):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "observed row 1"):
                render(self.path, [self.row + "00"], [row], 0)

    def test_invalid_comparison(self):
        a = [self.row + "01"]
        for b, first, reason in ((a, 0, "identical"), ([], 0, "equal length"),
                                 ([self.row + "10"], 1, "cycle 0")):
            with self.assertRaisesRegex(ValueError, reason):
                render(self.path, a, b, first)

    def test_exclusive(self):
        self.path.write_text("keep")
        with self.assertRaises(FileExistsError):
            render(self.path, [self.row + "00"], [self.row + "01"], 0)
        self.assertEqual(self.path.read_text(), "keep")
