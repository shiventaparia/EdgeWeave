"""Generate the PYNQ host's five-bit ROM, including RUN and COMMIT markers.

Phases 0..2 end with 0x13 (RUN): UART A6, WAIT timeout, SPI D6.
Phase 3 ends with 0x12 (COMMIT): streaming loopback image; selftest.v runs
42-byte command-8 readback, STREAM (9) with TX byte 0xA5, and POP (7).
"""
from pathlib import Path
import sys
from assemble import assemble
from fpga.host_nibbles import load_commands

STREAM_LOOPBACK = "\n".join((
    "drive 13,8",
    "drive 13,0",
    "count 8",
    "bit:",
    "shiftout 0",
    "delay 10",
    "toggle 2",
    "delay 8",
    "sample 1",
    "delay 2",
    "toggle 2",
    "loop bit",
    "publish",
    "drive 13,8",
    "halt",
)) + "\n"


def generate(path):
    examples = Path(__file__).resolve().parents[1] / "examples"
    entries = []
    for program in ((examples / "uart_a6.ew").read_text(),
                    "wait 7,1,32\nhalt\n",
                    (examples / "spi_d6.ew").read_text()):
        entries.extend(int(n, 16) for n in load_commands(assemble(program)).split())
        entries.append(0x13)
    stream_cmds = [int(n, 16) for n in load_commands(assemble(STREAM_LOOPBACK)).split()]
    stream_cmds[-1] = 0x12  # Mark COMMIT so selftest performs readback before STREAM (9).
    entries.extend(stream_cmds)
    if len(entries) > 1024:
        raise ValueError("host ROM overflow")
    entries.extend([0] * (1024 - len(entries)))
    path.write_text("".join(f"{v:02x}\n" for v in entries), encoding="ascii")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
