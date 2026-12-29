"""Emit the fixed-size PYNQ SPI sensor loader ROM."""
from pathlib import Path

from assemble import assemble
from fpga.host_nibbles import load_commands
from peripherals import sensor

ROOT = Path(__file__).resolve().parent
COMMANDS = 724


def generate(path):
    commands = load_commands(assemble(sensor())).split() + ["3"]
    if len(commands) != COMMANDS:
        raise ValueError(f"sensor firmware needs {len(commands)} commands, "
                         f"expected {COMMANDS}. Check COMMANDS in fpga/sensor.v and pointer width.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(commands) + "\n", encoding="ascii", newline="\n")


if __name__ == "__main__":
    generate(ROOT / "build_pynq_sensor/sensor.mem")
