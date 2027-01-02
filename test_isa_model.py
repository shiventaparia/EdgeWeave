"""Pure-Python unit tests for the cycle-accurate ISA reference model."""
import unittest

from isa_model import (
    EdgeWeaveModel,
    ST_BAD_HOST,
    ST_BAD_OP_OR_ADDR,
    ST_HALT_ERR,
    ST_HALT_OK,
    ST_HOST_STOP,
    ST_IDLE,
    ST_OD_HIGH,
    ST_WAIT_TIMEOUT,
    ST_WATCHDOG,
)


def drive_nibble(m, nib, pad_in=0, req_box=None):
    req = req_box[0] ^ 1
    req_box[0] = req
    m.step(1, nib, req, pad_in)
    m.step(1, nib, req, pad_in)
    return m.step(1, nib, req, pad_in)


def load_and_commit(m, words, od=0, req_box=None):
    drive_nibble(m, 0, req_box=req_box)
    drive_nibble(m, 4, req_box=req_box)
    drive_nibble(m, (od >> 4) & 0xF, req_box=req_box)
    drive_nibble(m, od & 0xF, req_box=req_box)
    for w in words:
        drive_nibble(m, 1, req_box=req_box)
        for s in (20, 16, 12, 8, 4, 0):
            drive_nibble(m, (w >> s) & 0xF, req_box=req_box)
    drive_nibble(m, 2, req_box=req_box)


class IsaModelTests(unittest.TestCase):
    def setUp(self):
        self.m = EdgeWeaveModel(watchdog=20)
        self.req = [0]
        for _ in range(3):
            self.m.step(0, 0, 0, 0)

    def test_uncommitted_run_rejected(self):
        out = drive_nibble(self.m, 3, req_box=self.req)
        self.assertEqual((out.busy, out.status), (0, ST_BAD_HOST))

    def test_all_primary_halt_statuses(self):
        for od, prog, mode, expected in (
            (0, [0x000000], 3, ST_HALT_OK),
            (0, [0x000001], 3, ST_HALT_ERR),
            (0, [0x310002, 0], 3, ST_WAIT_TIMEOUT),
            (1, [0x100101, 0], 3, ST_OD_HIGH),
            (0, [0x2000FF], 3, ST_WATCHDOG),
            (0, [0xF00000], 3, ST_BAD_OP_OR_ADDR),
            (0, [0x900000], 3, ST_BAD_OP_OR_ADDR),
            (1, [0xB00000], 9, ST_OD_HIGH),
        ):
            m = EdgeWeaveModel(watchdog=12)
            req = [0]
            for _ in range(3):
                m.step(0, 0, 0, 0)
            load_and_commit(m, prog, od=od, req_box=req)
            drive_nibble(m, mode, req_box=req)
            for _ in range(25):
                out = m.step(1, 0, req[0], 0)
                if not out.busy:
                    break
            self.assertEqual((out.busy, out.status, out.pad_oe), (0, expected, 0))

    def test_late_tx_frame_discarded(self):
        load_and_commit(self.m, [0x200002, 0x000000], req_box=self.req)
        drive_nibble(self.m, 9, req_box=self.req)
        # Wait until HALT completes, then verify idle cmd 6 sets status 6 and discards 9, 5.
        for _ in range(4):
            self.m.step(1, 0, self.req[0], 0)
        out = drive_nibble(self.m, 6, req_box=self.req)
        self.assertEqual((out.busy, out.status), (0, ST_BAD_HOST))
        out = drive_nibble(self.m, 9, req_box=self.req)
        self.assertEqual((out.busy, out.status), (0, ST_BAD_HOST))
        out = drive_nibble(self.m, 5, req_box=self.req)
        self.assertEqual((out.busy, out.status), (0, ST_BAD_HOST))
        # Next real STREAM succeeds.
        out = drive_nibble(self.m, 9, req_box=self.req)
        self.assertEqual((out.busy, out.status), (1, ST_IDLE))
        out = drive_nibble(self.m, 5, req_box=self.req)
        self.assertEqual((out.busy, out.status), (0, ST_HOST_STOP))

    def test_tx_header_race_with_halt_discards_payload(self):
        load_and_commit(self.m, [0x200002, 0x000000], req_box=self.req)
        drive_nibble(self.m, 9, req_box=self.req)
        # Header 6 lands on the exact cycle HALT executes: status stays 1, 9 and 5 are discarded.
        out = drive_nibble(self.m, 6, req_box=self.req)
        self.assertEqual((out.busy, out.status), (0, ST_HALT_OK))
        out = drive_nibble(self.m, 9, req_box=self.req)
        self.assertEqual((out.busy, out.status), (0, ST_HALT_OK))
        out = drive_nibble(self.m, 5, req_box=self.req)
        self.assertEqual((out.busy, out.status), (0, ST_HALT_OK))
        out = drive_nibble(self.m, 9, req_box=self.req)
        self.assertEqual((out.busy, out.status), (1, ST_IDLE))

    def test_fault_hook_changes_behavior(self):
        m = EdgeWeaveModel(watchdog=20, fault="drop_od_guard")
        req = [0]
        for _ in range(3):
            m.step(0, 0, 0, 0)
        load_and_commit(m, [0x100101, 0x000000], od=1, req_box=req)
        drive_nibble(m, 3, req_box=req)
        out = m.step(1, 0, req[0], 0)
        self.assertEqual((out.busy, out.pad_oe, out.pad_out), (1, 1, 1))


if __name__ == "__main__":
    unittest.main()
