"""Simulated Tiny Tapeout DemoBoard tests for tt_host.py (NOT hardware evidence)."""
import ast
from pathlib import Path
import unittest

from assemble import assemble
from examples.tt_demo_spi16 import SPI_STREAM16_WORDS, run_demo
from tt_replay import FakeDemoBoard
import tt_host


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
        # The initial demo starts with request low.
        self.assertEqual(board.reset_events[0], (True, 0))
        self.assertEqual(first, bytes(b ^ 0xFF for b in range(16)))
        self.assertEqual(second, bytes(b ^ 0xFF for b in reversed(range(16))))

    def test_ack_timeout_bounded(self):
        board = FakeDemoBoard(drop_ack=True)
        host = tt_host.TTDemoBoardAdapter(board, ack_timeout_ms=5, rp_mode=1)
        with self.assertRaisesRegex(OSError, "ACK timeout"):
            host.command(0)

    def test_timeout_holds_bundle_until_reset(self):
        board = FakeDemoBoard()
        host = tt_host.TTDemoBoardAdapter(board, rp_mode=1, ack_timeout_ms=0)
        host.reset()
        board.drop_ack = True
        with self.assertRaisesRegex(OSError, "ACK timeout"):
            host.command(4)
        held = board.ui_in.value
        self.assertEqual(held, 0x14)
        board.drop_ack = False
        for operation in (host.read, lambda: host.command(5)):
            with self.assertRaisesRegex(OSError, "reset and reload"):
                operation()
            self.assertEqual(board.ui_in.value, held)
        host.reset_and_reload([0x000000], od=3)
        self.assertEqual(board.reset_events[-2:], [(True, held), (False, 0)])
        self.assertEqual(board.model.od, 3)
        self.assertTrue(board.model.committed)

    def test_failed_reset_keeps_adapter_locked(self):
        board = FakeDemoBoard(drop_ack=True)
        host = tt_host.TTDemoBoardAdapter(board, rp_mode=1)
        with self.assertRaisesRegex(OSError, "reset did not clear"):
            host.reset()
        with self.assertRaisesRegex(OSError, "reset and reload"):
            host.command(9)

    def test_invalid_nibble_cannot_become_a_command(self):
        board = FakeDemoBoard()
        host = tt_host.TTDemoBoardAdapter(board, rp_mode=1)
        host.reset()
        for invalid in (-1, 0x14, 0x19, "6"):
            with self.assertRaises(ValueError):
                host.command(invalid)
        self.assertEqual(board.model.cmd_counts, {})

    def test_loader_parity_for_all_masks_and_maximum_depth(self):
        from fpga.host_nibbles import load_commands

        for mask in (None, *range(256)):
            words = [0x654321, 0xFFFFFF, 0] if mask != 255 else [0xF04321] * 256
            frame = [int(n, 16) for n in load_commands(words, mask).split()]
            self.assertEqual(frame[0], 0)
            self.assertEqual(frame, tt_host.encode_load_nibbles(words, mask))

    def test_interrupted_mask_change_invalidates_previous_image(self):
        from fpga.host_nibbles import load_commands

        board = FakeDemoBoard()
        host = tt_host.TTDemoBoardAdapter(board, rp_mode=1)
        host.reset_and_reload([0x100101, 0], od=1)
        for nibble in load_commands([0], 0).split()[:4]:
            host.command(int(nibble, 16))
            self.assertFalse(board.model.committed)
        self.assertEqual(board.model.od, 0)
        host.command(3)
        self.assertEqual(host.read() & 0x1F, 6)
        self.assertEqual(board.model.pad_oe, 0)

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
