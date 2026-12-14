"""Generate the PYNQ host's five-bit ROM, including explicit RUN markers."""
from pathlib import Path
import sys
from assemble import assemble
from fpga.host_nibbles import load_commands


def generate(path):
    examples = Path(__file__).resolve().parents[1] / "examples"
    entries = []
    for program in ((examples / "uart_a6.ew").read_text(),
                    "wait 7,1,32\nhalt\n",
                    (examples / "spi_d6.ew").read_text()):
        entries.extend(int(n, 16) for n in load_commands(assemble(program)).split())
        entries.append(0x13)
    if len(entries) > 1024:
        raise ValueError("host ROM overflow")
    entries.extend([0] * (1024 - len(entries)))
    path.write_text("".join(f"{v:02x}\n" for v in entries), encoding="ascii")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
