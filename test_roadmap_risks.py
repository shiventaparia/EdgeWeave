"""Roadmap risk reproduction tests (report-only; RTL is frozen).

Exercises two documented follow-up items in docs/v3_roadmap.md against
the independent cycle-accurate ISA model (isa_model.py):
  1. Command 4 (LOAD_OD) remains accepted after COMMIT without clearing
     committed or invalidating the committed image.
  2. The behavioral reset contract clears length/committed/loading, while
     leaving mem[] untouched; the IHP store's pending/row registers are
     discussed and checked separately against rtl/edgeweave.v in
     docs/roadmap_checks.md.

These tests assert the CURRENT frozen V3 behavior so they pass without
modifying RTL. They document real risks for a future V4 revision.
"""
import unittest

from isa_model import (
    EdgeWeaveModel,
    ST_BAD_HOST,
    ST_HALT_OK,
    ST_OD_HIGH,
)


def step(m, rst_n=1, h_data=0, h_req=0, pad_in=0):
    return m.step(rst_n=rst_n, h_data=h_data, h_req=h_req, pad_in=pad_in)


class RoadmapRiskTests(unittest.TestCase):
    def setUp(self):
        self.m = EdgeWeaveModel(watchdog=200)
        self.req = 0
        for _ in range(4):
            step(self.m, rst_n=0, h_req=self.req)
        step(self.m, rst_n=1, h_req=self.req)

    def send_nibble(self, nib):
        self.req ^= 1
        out = None
        for _ in range(10):
            out = step(self.m, rst_n=1, h_data=nib & 0xF, h_req=self.req)
            if out.h_ack == self.req:
                return out
        self.fail(f"ACK timeout on nibble {nib:#x}")

    def send_word(self, word):
        self.send_nibble(0x1)
        for shift in (20, 16, 12, 8, 4, 0):
            self.send_nibble((word >> shift) & 0xF)

    def send_od(self, mask):
        self.send_nibble(0x4)
        self.send_nibble((mask >> 4) & 0xF)
        self.send_nibble(mask & 0xF)

    def load_and_commit(self, words, od=0x00):
        self.send_nibble(0x0)  # BEGIN
        for w in words:
            self.send_word(w)
        self.send_od(od)
        self.send_nibble(0x2)  # COMMIT
        self.assertEqual(self.m.committed, 1)

    def run_until_halt(self, max_cycles=40):
        out = None
        for _ in range(max_cycles):
            out = step(self.m, rst_n=1, h_data=0, h_req=self.req)
            if not out.busy:
                return out
        self.fail("Program did not halt within budget")

    def test_load_od_after_commit_breaks_push_pull_image(self):
        # DRIVE lane 0 high (oe=0x01, data=0x01), then HALT 0.
        self.load_and_commit([0x100101, 0x000000], od=0x00)

        # First run succeeds with push-pull mask 0x00.
        self.send_nibble(0x3)
        out = self.run_until_halt()
        self.assertEqual(out.status, ST_HALT_OK)

        # Change OD mask to 0x01 AFTER COMMIT without re-committing.
        self.send_od(0x01)
        self.assertEqual(self.m.committed, 1)
        self.assertEqual(self.m.od, 0x01)

        # Second run of the same committed image now fails with ST_OD_HIGH (3).
        self.send_nibble(0x3)
        out = self.run_until_halt()
        self.assertEqual(out.status, ST_OD_HIGH)

    def test_load_od_after_commit_removes_open_drain_protection(self):
        # DRIVE lane 0 high (oe=0x01, data=0x01), then HALT 0.
        self.load_and_commit([0x100101, 0x000000], od=0x01)

        # First run is blocked by the OD guard (status 3).
        self.send_nibble(0x3)
        out = self.run_until_halt()
        self.assertEqual(out.status, ST_OD_HIGH)

        # Clearing OD mask AFTER COMMIT silently allows active high drive.
        self.send_od(0x00)
        self.assertEqual(self.m.committed, 1)
        self.assertEqual(self.m.od, 0x00)

        saw_active_high = False
        self.send_nibble(0x3)
        for _ in range(40):
            out = step(self.m, rst_n=1, h_data=0, h_req=self.req)
            if (out.pad_oe & 0x01) and (out.pad_out & 0x01):
                saw_active_high = True
            if not out.busy:
                break
        self.assertTrue(saw_active_high)
        self.assertEqual(out.status, ST_HALT_OK)

    def test_reset_clears_committed_and_length_immediately(self):
        # Verify reset across one clock edge clears committed/length even right
        # after an APPEND completes, blocking RUN with ST_BAD_HOST.
        self.send_nibble(0x0)  # BEGIN
        self.send_word(0x100101)
        self.send_nibble(0x2)  # COMMIT
        self.req = 0
        step(self.m, rst_n=0, h_req=self.req)
        self.assertEqual(self.m.committed, 0)
        self.assertEqual(self.m.length, 0)
        step(self.m, rst_n=1, h_req=self.req)
        out = self.send_nibble(0x3)  # RUN without reload
        self.assertEqual(out.status, ST_BAD_HOST)


if __name__ == "__main__":
    unittest.main()
