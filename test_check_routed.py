"""Synthetic signoff evidence. These tests do not measure a physical design."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
import unittest
import warnings
from zipfile import ZipFile

from asic.check_routed import CORNERS, PHYSICAL, SDC, evaluate, read_evidence


class RoutedTests(unittest.TestCase):
    def setUp(self):
        self.metrics = dict.fromkeys(PHYSICAL, 0)
        for mode in ("setup", "hold"):
            self.metrics[f"timing__{mode}__ws"] = 0.01
            self.metrics[f"timing__{mode}__tns"] = 0
        self.corners = {}
        for name in CORNERS:
            suffix = "__corner:" + name
            self.corners[name] = ("\n".join(SDC), "No errors\n")
            for mode in ("setup", "hold"):
                self.metrics[f"timing__{mode}__ws" + suffix] = 0.01
                self.metrics[f"timing__{mode}__tns" + suffix] = 0
            for kind in ("fanout", "slew", "cap"):
                self.metrics[f"design__max_{kind}_violation__count" + suffix] = 0

    def archive(self, duplicate=False):
        buf = BytesIO()
        with ZipFile(buf, "w") as z:
            root = "runs/wokwi/"
            state = root + "102-misc-reportmanufacturability/state_out.json"
            z.writestr(state, json.dumps({"metrics": self.metrics}))
            if duplicate:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    z.writestr(state, "{}")
            for name, (sdc, report) in self.corners.items():
                folder = root + "97-openroad-stapostpnr/" + name + "/"
                z.writestr(folder + "resolved.sdc", sdc)
                z.writestr(folder + "checks.rpt", report)
        return buf

    def errors(self):
        with redirect_stdout(StringIO()):
            return evaluate(*read_evidence(self.archive()))

    def test_nominal(self):
        self.assertEqual(self.errors(), [])

    def test_physical_counts(self):
        for metric in PHYSICAL:
            with self.subTest(metric=metric):
                self.metrics[metric] = 1
                self.assertIn(metric, self.errors()[0])
                self.metrics[metric] = 0

    def test_invalid_summary(self):
        self.metrics["timing__setup__ws"] = float("nan")
        self.metrics["timing__hold__tns"] = -1
        self.assertEqual(len(self.errors()), 2)

    def test_corner_failures(self):
        for metric, values in (
            ("timing__setup__ws", (-0.1, None, float("nan"), float("inf"))),
            ("timing__hold__ws", (-0.2,)), ("timing__setup__tns", (-1,)),
            ("timing__hold__tns", (0.1,)),
            ("design__max_cap_violation__count", (2,)),
            ("design__max_slew_violation__count", (1,)),
            ("design__max_fanout_violation__count", (1,)),
        ):
            key = metric + "__corner:" + CORNERS[1]
            original = self.metrics[key]
            for value in values:
                with self.subTest(metric=metric, value=value):
                    if value is None:
                        del self.metrics[key]
                    else:
                        self.metrics[key] = value
                    self.assertIn(key, self.errors()[0])
                    self.metrics[key] = original

    def test_missing_corner(self):
        del self.corners[CORNERS[0]]
        with self.assertRaisesRegex(ValueError, "corners"):
            read_evidence(self.archive())

    def test_duplicate_zip_entry(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            read_evidence(self.archive(duplicate=True))

    def test_reports_and_constraints(self):
        corner = CORNERS[-1]
        sdc, report = self.corners[corner]
        for value in ("83.3300", "0.2500", "8.0000"):
            self.corners[corner] = sdc.replace(value, "9.1234"), report
            self.assertIn("constraints", self.errors()[0])
        for bad in ("", "max fanout\ndriver/X 8 9 (VIOLATED)"):
            self.corners[corner] = sdc, bad
            self.assertIn("checks.rpt", self.errors()[0])
