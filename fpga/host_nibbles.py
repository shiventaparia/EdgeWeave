"""Print stopped-image commands from one word-per-line assembler output."""
from pathlib import Path
import sys

if __name__ == "__main__":
    p=Path(sys.argv[1])
    words=[int(l,16) for l in p.read_text().splitlines() if l.strip()]
    if not 1 <= len(words) <= 256 or any(not 0 <= v < (1<<24) for v in words):
        raise SystemExit("expected 1-256 24-bit hex words")
    print("0",*(n for w in words for n in ("1",*f"{w:06x}")),"2")
    print("Run command (after arming ILA): 3")
