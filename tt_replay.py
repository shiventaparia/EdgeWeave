"""Replay the real Tiny Tapeout Python demo at V3 wrapper pins, clock by clock."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.tt_demo_spi16 import SPI_STREAM16_WORDS, run_demo
from i2c_pair import ihp_models, routed
from isa_model import EdgeWeaveModel
from tt_host import TTDemoBoardAdapter, exchange16_mp
from verify import ROOT, simulate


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

    def __init__(self, drop_ack=False, write_clocks=4):
        self.model = EdgeWeaveModel()
        self.shuttle = _FakeShuttle()
        self.mode = None
        self.clock_freq = None
        self.rst_n = 0
        self.drop_ack = drop_ack
        self.reset_events = []
        self.write_clocks = write_clocks
        self.trace = []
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
        ui = self.ui_in._value
        # External mode-0 loopback inverts MOSI while CS is asserted.
        prev = self.model.outputs()
        selected = (prev.pad_oe & 8) and not (prev.pad_out & 8)
        miso = 1 - (prev.pad_out & 1) if selected else 0
        out = self.model.step(rst_n=self.rst_n, h_data=ui & 15,
                              h_req=(ui >> 4) & 1, pad_in=miso << 1)
        low = out.status
        if ui & 64:
            low = (out.samples >> (4 if ui & 32 else 0)) & 15
        uo = ((out.samples >> 8) << 6) | (out.h_ack << 5) | (out.busy << 4) | low
        # Record the actual pins before injecting a fault on the host side.
        self.trace.append((self.rst_n << 32) | (ui << 24) | (uo << 16)
                          | (out.pad_out << 8) | out.pad_oe)
        return uo

    def _on_ui_write(self, _val):
        for _ in range(self.write_clocks):
            self._tick()

    def _on_uo_read(self):
        pins = self._tick()
        if self.drop_ack:
            # Hold the old ACK even during the request synchronizer latency.
            return (pins & ~32) | ((~self.ui_in._value & 16) << 1)
        return pins


def capture():
    board = FakeDemoBoard(write_clocks=1)
    first, second = run_demo(board, project_name="tt_um_edgeweave")
    if first != bytes(range(255, 239, -1)) or second != first[::-1]:
        raise ValueError("incorrect inverted loopback response")
    if board.model.cmd_counts.get(8) != 3 * len(SPI_STREAM16_WORDS):
        raise ValueError("missing program readback")
    if board.uio_oe_pico.value or board.model.outputs().pad_oe:
        raise ValueError("Pico or device still driving after demo")

    # A new adapter takes control under reset. Exercise a slower host and
    # an ACK lost after the chip has taken the high nibble of LOAD_TX.
    board.reset_project(True)
    board.write_clocks = 4
    host = TTDemoBoardAdapter(board, rp_mode=1)
    host.reset_and_reload(SPI_STREAM16_WORDS)
    host.command(9)
    host.command(6)
    board.drop_ack = True
    host.ack_timeout_ms = 0
    try:
        host.command(9)
    except OSError as exc:
        if "ACK timeout" not in str(exc):
            raise
    else:
        raise ValueError("missing ACK went undetected")
    board.drop_ack = False
    host.ack_timeout_ms = 50
    host.reset_and_reload(SPI_STREAM16_WORDS)
    payload = bytes((73 * i + 5) & 255 for i in range(16))
    if exchange16_mp(host, payload) != bytes(b ^ 255 for b in payload):
        raise ValueError("wrong data after recovery")
    return board.trace


def check_comparator(directory, trace):
    # Corrupt only the first rising ACK in the expected outputs. Require the
    # exact cycle so that an unrelated compilation or simulation error fails.
    cycle = next(i for i, pins in enumerate(trace) if pins & (1 << 21))
    bad = trace[:cycle + 1]
    bad[cycle] ^= 1 << 21
    write_trace(directory, bad)
    try:
        simulate(directory, "tb_tt_host", f"-DCYCLES={len(bad)}", quiet=True)
    except RuntimeError as exc:
        if f"cycle {cycle} ui=" not in str(exc):
            raise
        print(f"PASS changed ACK detected at cycle {cycle}")
    else:
        raise ValueError("corrupt ACK went undetected")


def write_trace(directory, trace):
    (directory / "host.hex").write_text("".join(f"{v:09x}\n" for v in trace), encoding="ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, help="also check the verified V3 TT ZIP")
    parser.add_argument("--ihp-cells", type=Path, help="IHP UDP and standard-cell model directory")
    parser.add_argument("--inject-fault", action="store_true", help="also corrupt one expected ACK")
    args = parser.parse_args()
    if args.package and not args.ihp_cells:
        parser.error("--package requires --ihp-cells")
    trace = capture()
    with TemporaryDirectory(prefix="ew-tt-host-") as folder:
        directory = Path(folder)
        write_trace(directory, trace)
        options = [directory, "tb_tt_host", f"-DCYCLES={len(trace)}"]
        simulate(*options)
        print(f"PASS RTL matches {len(trace)} host cycles including lost ACK and reset/reload")
        if args.ihp_cells:
            design = directory / "ihp.v"
            sources = [ROOT / "src" / name for name in ("edgeweave.v", "tt_um_edgeweave.v")]
            design.write_bytes(b"\n".join([ihp_models(args.ihp_cells), *(p.read_bytes() for p in sources)]))
            simulate(*options, netlist=design)
            print(f"PASS IHP latch implementation matches {len(trace)} host cycles")
        if args.package:
            design = routed(directory, args.package, args.ihp_cells)
            simulate(*options, netlist=design)
            print(f"PASS routed V3 matches the same {len(trace)} host cycles (no SDF)")
        if args.inject_fault:
            check_comparator(directory, trace)


if __name__ == "__main__":
    main()
