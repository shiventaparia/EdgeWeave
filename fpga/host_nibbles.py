"""Emit load commands with an optional open-drain mask for a halted engine."""
import argparse
from pathlib import Path


def load_commands(words, od=None):
    if not 1 <= len(words) <= 256 or any(not 0 <= w < 1 << 24 for w in words):
        raise ValueError("expected 1-256 24-bit words")
    if od is not None and not 0 <= od <= 255:
        raise ValueError("open-drain mask must be in 0..255")
    # Invalidate the old image before changing its live open-drain mask.
    commands = ["0"]
    if od is not None:
        commands.extend(["4", *f"{od:02x}"])
    for word in words:
        commands.extend(["1", *f"{word:06x}"])
    commands.append("2")
    return " ".join(commands)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--od", type=lambda value: int(value, 0))
    args = parser.parse_args()
    try:
        words = [int(line, 16) for line in args.image.read_text().splitlines() if line.strip()]
        print(load_commands(words, args.od))
    except ValueError as error:
        parser.error(str(error))
    print("Run command (after arming ILA): 3")
