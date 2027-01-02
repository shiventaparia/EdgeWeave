"""Simulated Tiny Tapeout DemoBoard tests for tt_host.py (NOT hardware evidence)."""
import ast
from pathlib import Path
import unittest

from assemble import assemble
from examples.tt_demo_spi16 import SPI_STREAM16_WORDS, run_demo
from isa_model import EdgeWeaveModel
import tt_host


class _Port:
    def __init__(self, on_write=None, on_read=None, value=0):
        self._value = value
        self._on_write = on_write
        self._on_read = on_read

    @property
    def value(self):
        return self._on_read() if self._on_read else self._value

    @value.setter
    def value(self, v):
        self._value = v & 0xFF
        if self._on_write:
            self._on_write(self._value)


class _FakeProject:
    def __init__(self):
        self.enabled = False

    def enable(self):
        self.enabled = True


class _FakeShuttle:
    def __init__(self):
        self.tt_um_edgeweave = _FakeProject()


class FakeDemoBoard:
    """Simulates DemoBoard wired to EdgeWeaveModel + a simple SPI mode-0 responder."""

    def __init__(self, drop_ack=False):
        self.model = EdgeWeaveModel()
        self.shuttle = _FakeShuttle()
        self.mode = None
        self.clock_freq = None
        self.rst_n = 1
        self.drop_ack = drop_ack
        self.reset_events = []
        self._miso = 0
        self._prev_sck = 0
        self._shift = 0
        self._bit = 0
        self.ui_in = _Port(on_write=self._on_ui_write)
        self.uo_out = _Port(on_read=self._on_uo_read)
        self.uio_oe_pico = _Port()
        self._tick()

    def clock_project_PWM(self, freq):
        self.clock_freq = freq

    def reset_project(self, put_in_reset):
        self.rst_n = 0 if put_in_reset else 1
        self.reset_events.append((bool(put_in_reset), self.ui_in._value))
        for _ in range(8):
            self._tick()

    def _tick(self):
        out = self.model.step(
            rst_n=self.rst_n,
            h_data=self.ui_in._value & 0xF,
            h_req=(self.ui_in._value >> 4) & 1,
            pad_in=(self._miso << 1),
        )
        # Mode-0 SPI loopback returning tx ^ 0xA5 on the next byte.
        if (out.pad_oe & 0x08) and not (out.pad_out & 0x08):
            sck = (out.pad_out >> 2) & 1
            mosi = out.pad_out & 1
            if sck and not self._prev_sck:
                self._shift = ((self._shift << 1) | mosi) & 0xFF
                self._bit = (self._bit + 1) % 8
            elif not sck and self._prev_sck:
                # Present inverted MOSI stream (tx ^ 0xA5) MSB first.
                pass
            self._miso = mosi ^ 1
            self._prev_sck = sck
        else:
            self._prev_sck = 0
            self._bit = 0
            self._miso = 0
        return out

    def _on_ui_write(self, _val):
        for _ in range(4):
            self._tick()

    def _on_uo_read(self):
        out = self._tick()
        mode = (self.ui_in._value >> 5) & 0x3
        low = (out.samples & 0xF) if mode == 2 else (((out.samples >> 4) & 0xF) if mode == 3 else out.status)
        ack = (out.h_ack ^ 1) if self.drop_ack else out.h_ack
        return (((out.samples >> 8) & 0x3) << 6) | (ack << 5) | (out.busy << 4) | low


class TTHostTests(unittest.TestCase):
    def test_embedded_spi_stream16_matches_assembly(self):
        src = (Path(__file__).resolve().parent / "examples/spi_stream16.ew").read_text(encoding="utf-8")
        self.assertEqual(list(SPI_STREAM16_WORDS), assemble(src))

    def test_demo_loads_verifies_and_exchanges_16_bytes(self):
        board = FakeDemoBoard()
        first, second = run_demo(tt=board, project_name="tt_um_edgeweave", clock_hz=12000000)
        self.assertTrue(board.shuttle.tt_um_edgeweave.enabled)
        self.assertEqual(board.uio_oe_pico.value, 0)
        self.assertEqual(board.clock_freq, 12000000)
        # Request (ui_in[4]) must stay low during reset assertion.
        self.assertEqual(board.reset_events[0], (True, 0))
        self.assertEqual(first, bytes(b ^ 0xFF for b in range(16)))
        self.assertEqual(second, bytes(b ^ 0xFF for b in reversed(range(16))))

    def test_ack_timeout_bounded(self):
        board = FakeDemoBoard(drop_ack=True)
        host = tt_host.TTDemoBoardAdapter(board, ack_timeout_ms=5, rp_mode=1)
        with self.assertRaisesRegex(OSError, "ACK timeout"):
            host.command(0)

    def test_reset_and_reload_recovers_after_partial_tx(self):
        board = FakeDemoBoard()
        host = tt_host.TTDemoBoardAdapter(board, rp_mode=1)
        host.reset_and_reload(SPI_STREAM16_WORDS, od=0)
        # Start STREAM and send only the header (6) without tail nibbles.
        host.command(9)
        host.command(6)
        host.reset_and_reload(SPI_STREAM16_WORDS, od=0)
        reply = tt_host.exchange16_mp(host, bytes(range(16)), timeout_ms=2000)
        self.assertEqual(reply, bytes(b ^ 0xFF for b in range(16)))

    def test_micropython_stdlib_compatibility(self):
        forbidden = {"argparse", "pathlib", "dataclasses", "typing", "subprocess", "tempfile"}
        for rel in ("tt_host.py", "examples/tt_demo_spi16.py"):
            tree = ast.parse((Path(__file__).resolve().parent / rel).read_text(encoding="utf-8"))
            imports = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.update(a.name.split(".")[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.add(node.module.split(".")[0])
            self.assertEqual(imports & forbidden, set(), rel)


if __name__ == "__main__":
    unittest.main()
