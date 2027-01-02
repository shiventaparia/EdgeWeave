"""Sweep external SCK half-periods for the firmware-only live-reply SPI peripheral."""
import argparse
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from verify import CORE, ROOT, WRAPPER, write_hex

FW = ROOT / "examples/spi_target_live.ew"
BENCH = ROOT / "sim/tb_spi_target_live.v"
SYS_HZ = 12_000_000


def run_case(directory, words, half, mode):
    iv = [os.environ.get("IVERILOG", "iverilog")]
    vv = [os.environ.get("VVP", "vvp")]
    if base := os.environ.get("IVL_BASE"):
        iv.extend(["-B", base])
        vv.extend(["-M", base])
    subprocess.run(
        [*iv, "-g2012", "-s", "tb_spi_target_live",
         f"-Ptb_spi_target_live.WORDS={words}",
         f"-Ptb_spi_target_live.HALF={half}",
         f"-Ptb_spi_target_live.MODE={mode}",
         "-o", "live.vvp", str(BENCH), str(CORE), str(WRAPPER)],
        cwd=directory, check=True,
    )
    out = subprocess.check_output([*vv, "live.vvp"], cwd=directory, text=True, timeout=180)
    return out


def parse_mode_line(out):
    m = re.search(r"PASS=(\d+)/256 FIRST_FAIL_R=(-?\d+) CODE=(\d+) BIT=(-?\d+)", out)
    if not m:
        raise RuntimeError(f"unexpected output:\n{out}")
    return tuple(int(x) for x in m.groups())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--quick", action="store_true", help="run only key rates and fault checks")
    args = p.parse_args()
    halves = [12, 10, 8, 7, 6, 5, 4] if args.quick else list(range(18, 2, -1))
    with TemporaryDirectory(prefix="ew-spi-live-") as tmp:
        d = Path(tmp)
        words = write_hex(d / "spi_target_live.hex", FW.read_text(encoding="utf-8"))
        print(f"examples/spi_target_live.ew: {words} words", flush=True)
        for mode, label in ((0, "pre-queued TX (continuous SCK)"), (1, "live host TX after publish (no pause)")):
            print(f"\n=== {label} ===", flush=True)
            fastest_pass = None
            first_fail = None
            for h in halves:
                freq_khz = SYS_HZ / (2 * h * 1000)
                passes, fail_r, fc, fb = parse_mode_line(run_case(d, words, h, mode))
                status = "PASS" if passes == 256 else f"FAIL (code={fc} bit={fb} first_r={fail_r})"
                print(f"  HALF={h:2d} ticks ({freq_khz:6.1f} kHz): {passes:3d}/256  {status}", flush=True)
                if passes == 256:
                    fastest_pass = (h, freq_khz)
                elif first_fail is None:
                    first_fail = (h, freq_khz, fc, fb)
            print(f"Fastest passing: {fastest_pass}")
            print(f"First failing:   {first_fail}")
        print("\n=== Late host, inter-byte pause (256/256), stopped clock & recovery ===", flush=True)
        print(run_case(d, words, 12, 2), end="", flush=True)


if __name__ == "__main__":
    main()
