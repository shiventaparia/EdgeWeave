"""Run the EdgeWeave regression with Python 3.10+ and Icarus.
Default: unit tests, store, host, UART, SPI, PS/2, I2C timing and mutation,
1-Wire, concurrent UART/SPI, streaming, watchdog service, peripheral/pixel
and FPGA loader simulations. No physical hardware is required."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from assemble import assemble
from bus_examples import i2c_write_read, spi

ROOT = Path(__file__).resolve().parent
CORE = ROOT / "rtl/edgeweave.v"
WRAPPER = ROOT / "rtl/tt_um_edgeweave.v"


def write_hex(path, source):
    words = assemble(source)
    path.write_text("".join(f"{word:06x}\n" for word in words), encoding="ascii", newline="\n")
    return len(words)


def simulate(directory, name, *options, args=(), quiet=False, netlist=None):
    iv = [os.environ.get("IVERILOG", "iverilog")]
    vv = [os.environ.get("VVP", "vvp")]
    if base := os.environ.get("IVL_BASE"):
        iv.extend(["-B", base])
        vv.extend(["-M", base])
    folder = "fpga" if name == "tb_wrapper" else "sim"
    files = [ROOT / folder / f"{name}.v"]
    files.extend([netlist] if netlist else [CORE, WRAPPER])
    if name == "tb_sensor":
        from sensor_rom import generate
        generate(directory / "sensor.mem")
        files.append(ROOT / "fpga/sensor.v")
    if name == "tb_selftest":
        from fpga.rom import generate
        generate(directory / "commands.mem")
        files.append(ROOT / "fpga/selftest.v")
    if name == "tb_wrapper":
        files.append(ROOT / "fpga/pynq_demo.v")
    subprocess.run([*iv, "-g2012", "-s", name, *options, "-o", "test.vvp", *files],
                   cwd=directory, check=True)
    # The full UART/PS2 sweep clocks the IHP gate models for 3.8M cycles.
    timeout = 120
    if netlist:
        timeout = 1800 if name == "tb_reload" else 480
    print(f"Running {name} (timeout {timeout}s)", flush=True)
    run = subprocess.run([*vv, "test.vvp", *args], cwd=directory, timeout=timeout,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if run.returncode or "ERROR:" in run.stdout or "WARNING:" in run.stdout:
        raise RuntimeError(f"{name} failed:\n{run.stdout}")
    if not quiet:
        print(run.stdout, end="", flush=True)


def mutation_test(directory, reference, report):
    """Inject a timing error into a temporary copy of the compact firmware."""
    source = (ROOT / "examples/i2c_reg_read.ew").read_text(encoding="utf-8")
    prefix, body = source.split("read_bit:\n")
    # Keep the nominal bit duration constant while shifting the rising edge.
    body = body.replace("delay 63", "delay 64", 1).replace("delay 54", "delay 53", 1)
    write_hex(directory / "sim/i2c_reg_read.hex", prefix + "read_bit:\n" + body)
    simulate(directory, "tb_i2c_transfer", "-DTT_TOP", args=["+trace=late.txt"], quiet=True)
    late = (directory / "late.txt").read_text().splitlines()

    def second_frame(rows):
        # Each run ends with a row where busy=0. Frame 2 has no stretch.
        ends = [i for i, row in enumerate(rows) if row.startswith("0 ")]
        return rows[ends[0]+1:ends[1]+1]

    expected = second_frame(reference)
    observed = second_frame(late)
    if len(expected) != len(observed):
        raise ValueError("mutation changed the unstretched frame length")
    first = next((i for i, pair in enumerate(zip(expected, observed)) if pair[0] != pair[1]), None)
    if first is None:
        raise ValueError("timing mutation went undetected")

    def clock(rows):
        return "".join(row[-2] for row in rows[first-5:first+6])

    if first != 3719 or clock(expected) != "00000111111" or clock(observed) != "00000011111":
        raise ValueError(f"unexpected mutation at cycle {first}: {observed[first]}")
    if report:
        from trace_view import render
        render(report, expected, observed, first)
        print(f"Saved offline trace viewer to {report}")
    print(f"PASS mutation detected at run-relative cycle {first} despite matching byte 4C")
    print(f"SCL original  {clock(expected)}\nSCL shifted   {clock(observed)}\n                   ^")


def compare_i2c(directory, report):
    """Both programs see the same targets. Include timeout and NACK paths."""
    image = directory / "sim/i2c_reg_read.hex"
    compact = image.read_bytes()
    original = i2c_write_read(0x52, 0x19, unrolled=True)
    size = write_hex(image, original)
    # Canonical hex of examples/i2c_reg_read.ew in the original 8cbfd78 tree.
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    if digest != "b956b03b4bb0849274278bf6598395acfed1792ba5a1a502ddd226298b3f6151":
        raise ValueError("checkpoint 05 reference image changed")
    print(f"I2C baseline ({size} words)", flush=True)
    simulate(directory, "tb_i2c_transfer", f"-Ptb_i2c_transfer.WORDS={size}",
             args=["+trace=baseline.txt"], quiet=True)
    image.write_bytes(compact)
    print("I2C loop via Tiny Tapeout wrapper", flush=True)
    simulate(directory, "tb_i2c_transfer", "-DTT_TOP", args=["+trace=compact.txt"])
    baseline = (directory / "baseline.txt").read_text().splitlines()
    actual = (directory / "compact.txt").read_text().splitlines()
    if len(baseline) != 22218 or len(actual) != len(baseline):
        raise ValueError(f"expected two 22218-row traces, saw {len(baseline)} and {len(actual)}")
    for index, (before, after) in enumerate(zip(baseline, actual)):
        if before != after or any(c in after.lower() for c in "xz"):
            raise ValueError(f"I2C trace row {index}: {before!r} vs {after!r}")
    print(f"PASS I2C {len(actual)} matching cycles, including final releases", flush=True)
    mutation_test(directory, actual, report)


def verify_onewire(directory, cases, vcd=None, netlist=None):
    """Exercise one frozen Tiny Tapeout wrapper with two protocol images."""
    source = (ROOT / "examples/onewire_read.ew").read_text(encoding="ascii")
    image = directory / "sim/onewire_read.hex"
    words = write_hex(image, source)
    options = (f"-Ptb_onewire.WORDS={words}", f"-Ptb_onewire.CASES={cases}")
    args = [f"+vcd={vcd}"] if vcd else []
    simulate(directory, "tb_onewire", *options, args=args, netlist=netlist)
    if netlist:
        return  # The quick routed run replays the positive and fault cases.
    for label, substitutions, diagnostic in (
        ("missed synchronizer settling", (("delay 8\n", "delay 1\n"),),
         "short reset recovery"),
        ("early sample with unchanged slot length",
         (("delay 83\n", "delay 12\n"), ("delay 682\n", "delay 753\n")),
         "1-Wire payload mismatch"),
    ):
        mutant = source
        for before, after in substitutions:
            if mutant.count(before) != 1:
                raise ValueError(f"ambiguous or missing mutation: {before!r}")
            mutant = mutant.replace(before, after)
        if write_hex(image, mutant) != words:
            raise ValueError("mutation changed firmware length")
        try:
            simulate(directory, "tb_onewire", f"-Ptb_onewire.WORDS={words}",
                     "-Ptb_onewire.CASES=1", quiet=True)
        except RuntimeError as exc:
            if diagnostic not in str(exc):
                raise
            print(f"PASS negative control rejected: {label}", flush=True)
        else:
            raise ValueError(f"1-Wire mutation went undetected: {label}")
    write_hex(image, source)


def verify_parallel(directory, cases=256, vcd=None, netlist=None):
    from parallel_bus import parallel
    source = parallel()
    image = directory / "sim/parallel.hex"
    size = write_hex(image, source)
    print(f"Concurrent UART and SPI: {size} words, {256-size} free", flush=True)
    opts = (f"-Ptb_parallel.WORDS={size}", f"-Ptb_parallel.CASES={cases}")
    args = [f"+vcd={vcd}"] if vcd else []
    simulate(directory, "tb_parallel", *opts, args=args, netlist=netlist)
    if netlist:
        return
    # Move one transition while preserving the entire frame length.
    if "delay 103\n" not in source or "delay 11\n" not in source:
        raise ValueError("unexpected idle period")
    mutant = source.replace("delay 103\n", "delay 104\n", 1).replace("delay 11\n", "delay 10\n", 1)
    if write_hex(image, mutant) != size:
        raise ValueError("mutation changed image length")
    try:
        simulate(directory, "tb_parallel", *opts, quiet=True)
    except RuntimeError as e:
        if "pin mismatch at tick 104 " not in str(e):
            raise
        print("PASS detected one-tick late UART start and SPI select at tick 104")
    else:
        raise ValueError("parallel timing error escaped detection")
    finally:
        write_hex(image, source)


def verify_v2(directory, netlist=None):
    from stream import replay as stream
    from peripherals import replay as peripherals
    stream(directory, netlist)
    peripherals(directory, netlist)
    if netlist is None:
        # tb_service overrides the bare core watchdog. The routed wrapper
        # only exposes pins and has the 1,200,000-cycle budget baked in.
        simulate(directory, "tb_service")
        simulate(directory, "tb_sensor")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--demo", action="store_true", help="replay I2C timing and mutation, plus any requested netlist checks")
    modes.add_argument("--onewire", action="store_true", help="only run the quick 1-Wire wrapper demo")
    modes.add_argument("--parallel", action="store_true", help="run UART TX alongside a 40-bit SPI transaction")
    parser.add_argument("--all-replies", action="store_true", help="use all 256 replies with --parallel")
    parser.add_argument("--vcd", type=Path, help="write a 1-Wire or parallel demo waveform to a new file")
    parser.add_argument("--sweep", action="store_true", help="assemble every I2C address/index pair")
    parser.add_argument("--netlist", type=Path, help="also check store pins, I2C and selftest against a self-contained wrapper (or use it for the selected parallel/1-Wire demo)")
    parser.add_argument("--report", type=Path, help="write an offline HTML trace viewer to a new file")
    parser.add_argument("--ihp-cells", type=Path, help="also run store, host, bus, reload, stream and peripheral tests with IHP CMOS5L UDP and cell Verilog from this directory")
    args = parser.parse_args()
    if args.all_replies and not args.parallel:
        parser.error("--all-replies requires --parallel")
    if args.ihp_cells and args.netlist:
        parser.error("choose --ihp-cells or --netlist")
    if args.vcd:
        if not (args.onewire or args.parallel) or args.vcd.exists():
            parser.error("--vcd requires --onewire or --parallel and a new output path")
        args.vcd = args.vcd.resolve()
    if args.onewire and (args.sweep or args.report or args.ihp_cells):
        parser.error("--onewire accepts --vcd and a self-contained --netlist")
    if args.parallel and (args.sweep or args.report or args.ihp_cells):
        parser.error("--parallel accepts --vcd and a self-contained --netlist")
    if not (args.demo or args.onewire or args.parallel):
        subprocess.run([sys.executable, "-B", "-m", "unittest"], cwd=ROOT, check=True)
    if args.sweep:
        sizes = [len(assemble(i2c_write_read(addr, reg)))
                 for addr in range(128) for reg in range(256)]
        print(f"I2C: {len(sizes)} images, {min(sizes)}..{max(sizes)} words", flush=True)
    # Report the source identity across platforms, including CRLF checkouts.
    for path in (CORE, WRAPPER):
        digest = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        print(path.name, digest, flush=True)
    with TemporaryDirectory(prefix="edgeweave-") as temp:
        directory = Path(temp)
        (directory / "sim").mkdir()
        for source in sorted((ROOT / "examples").glob("*.ew")):
            size = write_hex(directory / "sim" / (source.stem + ".hex"),
                             source.read_text(encoding="utf-8"))
            print(f"{source.name}: {size} words", flush=True)
        if args.parallel:
            verify_parallel(directory, cases=256 if args.all_replies else 6, vcd=args.vcd,
                            netlist=args.netlist.resolve() if args.netlist else None)
            return
        if args.onewire:
            verify_onewire(directory, cases=6, vcd=args.vcd,
                           netlist=args.netlist.resolve() if args.netlist else None)
            return
        for mode in (1, 2, 3):
            write_hex(directory / f"sim/spi_{mode}.hex", spi(0xd6, mode))
        if args.ihp_cells:
            models = [args.ihp_cells / f"sg13cmos5l_{kind}.v" for kind in ("udp", "stdcell")]
            source = CORE.read_text()
            args.netlist = directory / "ihp.v"
            args.netlist.write_text(
                "`define FUNCTIONAL\n`define SIM\n" +
                "\n".join(p.read_text(encoding="utf-8") for p in models) +
                "\n" + source.replace("module edgeweave #", "module edgeweave_ref #") +
                "\n`define EDGEWEAVE_IHP\n" + source + "\n" + WRAPPER.read_text(),
                encoding="utf-8")
            verify_v2(directory, args.netlist)
            for bench in ("tb_store", "tb_capacity", "tb", "tb_buses", "tb_reload"):
                simulate(directory, bench, netlist=args.netlist)
        if args.netlist:
            simulate(directory, "tb_store_pins", netlist=args.netlist.resolve())
            simulate(directory, "tb_i2c_transfer", "-DTT_TOP", args=["+trace=rtl.txt"], quiet=True)
            simulate(directory, "tb_i2c_transfer", "-DTT_TOP", args=["+trace=gates.txt"],
                     netlist=args.netlist.resolve(), quiet=True)
            reference = (directory / "rtl.txt").read_text().splitlines()
            gates = (directory / "gates.txt").read_text().splitlines()
            if len(reference) != 22218 or reference != gates or any(
                    "x" in row.lower() or "z" in row.lower() for row in gates):
                raise ValueError("I2C netlist trace invalid or differs from RTL")
            print("PASS wrapper netlist matches RTL for 22218 I2C cycles", flush=True)
            simulate(directory, "tb_selftest", netlist=args.netlist.resolve())
        if args.demo:
            compare_i2c(directory, args.report)
            return
        for name in ("tb_selftest", "tb_store_pins", "tb", "tb_capacity", "tb_buses", "tb_i2c_transfer", "tb_reload"):
            simulate(directory, name)
        verify_v2(directory)
        verify_onewire(directory, cases=256)
        verify_parallel(directory)
        compare_i2c(directory, args.report)
        for image, source in (("pulse", "pulse_lane1"), ("uart", "uart_a6_125m")):
            write_hex(directory / f"{image}.hex",
                      (ROOT / "fpga" / f"{source}.ew").read_text(encoding="utf-8"))
        simulate(directory, "tb_wrapper", args=["+pulse=pulse.hex", "+uart=uart.hex"])


if __name__ == "__main__":
    main()
