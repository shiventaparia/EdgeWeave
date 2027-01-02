import unittest
from unittest.mock import Mock

from stream_host import (BUSY, MODE_HI, MODE_LO, MODE_STATUS, RX_VALID, TX_READY,
                         exchange, exchange16, load_verified)


class Adapter:
    """Script status reads separately from the two halves of a stable byte."""
    def __init__(self, statuses=(), data=b"", default=0):
        self.statuses = iter(statuses)
        self.data = iter(data)
        self.default = default
        self.commands = []

    def command(self, nibble):
        self.commands.append(nibble)

    def read(self, mode):
        if mode == MODE_STATUS:
            return next(self.statuses, self.default)
        if mode == MODE_HI:
            self.value = next(self.data)
            return self.value >> 4
        if mode == MODE_LO:
            return self.value & 15
        raise AssertionError(mode)


class HostTest(unittest.TestCase):
    def test_frames_including_final_idle_drain(self):
        for count in (1, 3, 16, 30):
            with self.subTest(count=count):
                payload = bytes(range(count))
                reply = bytes(reversed(payload))
                states, commands = [0], [9]
                for i, value in enumerate(payload):
                    states += [BUSY | TX_READY, BUSY, BUSY,
                               RX_VALID | (BUSY if i + 1 < count else 1)]
                    commands += [6, value >> 4, value & 15, 7]
                io = Adapter(states + [1], reply)
                fn = exchange16 if count == 16 else exchange
                self.assertEqual(fn(io, payload), reply)
                self.assertEqual(io.commands, commands)

    def test_fixed_length(self):
        with self.assertRaises(ValueError):
            exchange16(Adapter(), b"x")

    def test_open_drain_after_halt(self):
        io = Adapter([1], bytes.fromhex("123456"))
        load_verified(io, [0x123456], od=0xA5)
        self.assertEqual(io.commands, [0, 4, 10, 5, 1, 1, 2, 3, 4, 5, 6, 2, 8, 8, 8])

    def test_mismatch(self):
        with self.assertRaisesRegex(IOError, "expected 123456, got 123457"):
            load_verified(Adapter(data=bytes.fromhex("123457")), [0x123456])

    def test_busy_start(self):
        for fn in (load_verified, exchange):
            io = Adapter([BUSY])
            with self.assertRaisesRegex(IOError, "busy"):
                fn(io, [0])
            self.assertFalse(io.commands)

    def test_fail_fast(self):
        for n, phase, error in [(1, "BEGIN", 6), (2, "LOAD_OD", 6), (5, "APPEND", 6),
                                (6, "payload", BUSY), (12, "COMMIT", 6), (13, "readback", BUSY)]:
            with self.subTest(phase=phase):
                io = Adapter([0] * n + [error])
                with self.assertRaisesRegex(IOError, phase):
                    load_verified(io, [0x654321])
                self.assertEqual(len(io.commands), n)

    def test_unknown_ack_never_triggers_another_transfer(self):
        from tt_host import exchange_mp

        # Lose each ACK in turn, including STREAM and POP. A busy engine
        # alone does not tell us whether another toggle is safe.
        for helper in (exchange, exchange_mp):
            for fail in range(5):
                with self.subTest(helper=helper.__name__, fail=fail):
                    io = Adapter([0, BUSY | TX_READY, BUSY, BUSY, BUSY | RX_VALID],
                                 b"h", default=BUSY)

                    def issue(nibble):
                        io.commands.append(nibble)
                        if len(io.commands) == fail + 1:
                            raise OSError("lost ACK")

                    io.command = issue
                    with self.assertRaisesRegex(OSError, "lost ACK"):
                        helper(io, [0x95])
                    self.assertEqual(io.commands, [9, 6, 9, 5, 7][:fail+1])

    def test_late_halt_sends_no_payload(self):
        for state in (1, 6, BUSY | 6):
            io = Adapter([0, BUSY | TX_READY, state])
            with self.assertRaisesRegex(IOError, "LOAD_TX"):
                exchange(io, [0x45])
            self.assertEqual(io.commands, [9, 6])

    def test_halt_between_nibbles(self):
        io = Adapter([0, BUSY | TX_READY, BUSY, 1])
        with self.assertRaisesRegex(IOError, "LOAD_TX"):
            exchange(io, [0x45])
        self.assertEqual(io.commands, [9, 6, 4])

    def test_timeout_only_aborts_busy(self):
        for flags in (BUSY, 1):
            io = Adapter([0, flags])
            with self.assertRaises(TimeoutError):
                exchange(io, [1], timeout=0)
            self.assertEqual(io.commands, [9, 5] if flags == BUSY else [9])

    def test_sleep_and_failure_status(self):
        sleep = Mock()
        io = Adapter([0, BUSY, 4])
        with self.assertRaisesRegex(IOError, "status 4"):
            exchange(io, [1], sleep=sleep, poll_interval=0.01)
        sleep.assert_called_once_with(0.01)
        self.assertEqual(io.commands, [9])

    def test_cleanup_preserves_cause(self):
        io = Adapter([0, BUSY, BUSY])
        io.command = Mock(side_effect=[None, IOError("abort failed")])
        with self.assertRaisesRegex(RuntimeError, "adapter failed"):
            exchange(io, [1], sleep=Mock(side_effect=RuntimeError("adapter failed")))
        io.command.assert_called_with(5)
