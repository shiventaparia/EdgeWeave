"""Example: load, verify, and run a 16-byte streaming SPI exchange on a Tiny Tapeout Demo Board.

Status: NOT YET TESTED ON PHYSICAL HARDWARE.
Copy tt_host.py and this file onto the demo board's MicroPython filesystem.
Import run_demo and pass project_name with the actual EdgeWeave shuttle entry.
Running this file directly assumes EdgeWeave is already selected. For a
desktop simulation from the repository root, use python tt_replay.py.
"""
from tt_host import TTDemoBoardAdapter, exchange16_mp

# Pre-assembled 66-word image matching examples/spi_stream16.ew (16-byte mode-0 SPI).
# Kept as integers so MicroPython needs no filesystem assembly step.
SPI_STREAM16_WORDS = (
    0x100D08, 0x20000B, 0x500010, 0x100D00,
    0x900000, 0x20000A, 0xB40000, 0x200008, 0x420000, 0x200002, 0xB40000,
    0x900000, 0x20000A, 0xB40000, 0x200008, 0x420000, 0x200002, 0xB40000,
    0x900000, 0x20000A, 0xB40000, 0x200008, 0x420000, 0x200002, 0xB40000,
    0x900000, 0x20000A, 0xB40000, 0x200008, 0x420000, 0x200002, 0xB40000,
    0x900000, 0x20000A, 0xB40000, 0x200008, 0x420000, 0x200002, 0xB40000,
    0x900000, 0x20000A, 0xB40000, 0x200008, 0x420000, 0x200002, 0xB40000,
    0x900000, 0x20000A, 0xB40000, 0x200008, 0x420000, 0x200002, 0xB40000,
    0x900000, 0x20000A, 0xB40000, 0x200008, 0x420000, 0x200002, 0xB40000,
    0xA00000, 0x600004, 0x20000B, 0x100D08, 0x20000B, 0x000000,
)


def run_demo(tt=None, project_name=None, clock_hz=12000000):
    if tt is None:
        from ttboard.demoboard import DemoBoard
        tt = DemoBoard.get()
    host = TTDemoBoardAdapter(tt, project_name=project_name, clock_hz=clock_hz)
    host.reset_and_reload(SPI_STREAM16_WORDS, od=0)
    first = exchange16_mp(host, bytes(range(16)), timeout_ms=2000)
    second = exchange16_mp(host, bytes(range(15, -1, -1)), timeout_ms=2000)
    print("First RX :", first.hex() if hasattr(first, "hex") else list(first))
    print("Second RX:", second.hex() if hasattr(second, "hex") else list(second))
    return first, second


if __name__ == "__main__":
    run_demo()
