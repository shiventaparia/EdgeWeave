"""Connect two EdgeWeave chips at their pins and replay one register read."""
import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from assemble import assemble
from bus_examples import i2c_write_read
from pair_trace import audit, compress, expand, waveform
from verify import ROOT, simulate

TARGET = ROOT / "examples/i2c_target.ew"
CAPTURE = ROOT / "results/i2c-pair.csv"
NETLIST = "dc328225206d4f21aaaf80a36b3150df25e2619731a4e92a92dc4f1171dcb858"
CELLS = {
    "udp": "5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055",
    "stdcell": "485945f1b167daa68354548f46c95bdbff7d931516fc5b4edd47f2e2cd555735",
}


def routed(directory, package, models):
    parts = [b"`define FUNCTIONAL\n`define SIM"]
    for kind, expected in CELLS.items():
        data = (models / f"sg13cmos5l_{kind}.v").read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"unexpected {kind} model")
        parts.append(data)
    with ZipFile(package) as z:
        netlist = z.read("tt_submission/tt_um_edgeweave.v")
    if hashlib.sha256(netlist).hexdigest() != NETLIST:
        raise ValueError("expected the verified V3 functional netlist")
    design = directory / "design.v"
    design.write_bytes(b"\n".join([*parts, netlist]))
    return design


def run(directory, sweep=False, netlist=None):
    target = assemble(TARGET.read_text(encoding="utf-8"))
    programs = [target, assemble(i2c_write_read(0x52, 0x19)),
                assemble(i2c_write_read(0x53, 0x19)), assemble(i2c_write_read(0x52, 0xe7))]
    if sweep:
        programs.extend(assemble(i2c_write_read(0x52, i)) for i in range(256))
    words = [w for program in programs for w in (len(program), *program)]
    (directory / "pair.hex").write_text("".join(f"{w:06x}\n" for w in words), encoding="ascii")
    print(f"Target {len(target)} words, controller {len(programs[1])} words", flush=True)
    simulate(directory, "tb_i2c_pair", f"-DWORDS={len(words)}",
             f"-DSWEEP={256 if sweep else 0}", netlist=netlist)
    rows = (directory / "pins.txt").read_text(encoding="ascii").splitlines()
    describe(rows)
    return rows


def describe(rows):
    start, stop = audit(rows)
    print("PASS START A4 ACK 19 ACK RESTART A5 ACK 4C NACK STOP")
    print(f"Target alone held SCL low for {stop-start} clocks "
          f"({(stop-start)/12:.2f} us), samples [{start}, {stop})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sweep", action="store_true", help="also test all 256 indices in RTL")
    parser.add_argument("--package", type=Path, help="also replay the short tests on a V3 TT ZIP")
    parser.add_argument("--ihp-cells", type=Path, help="directory of IHP UDP and standard-cell models")
    parser.add_argument("--inspect", action="store_true", help="check the saved pin capture without Icarus")
    parser.add_argument("--export", type=Path, help="save matching RTL and gate traces to a new folder")
    args = parser.parse_args()
    if args.inspect:
        if args.sweep or args.package or args.ihp_cells or args.export:
            parser.error("--inspect reads the saved trace only")
        rows = expand(CAPTURE.read_text(encoding="ascii"))
        describe(rows)
        if waveform(rows) != CAPTURE.with_suffix(".svg").read_text(encoding="utf-8"):
            raise ValueError("saved waveform differs from capture")
        print(f"PASS checked saved chart against {len(rows)} samples (offline, no simulation)")
        return
    if bool(args.package) != bool(args.ihp_cells):
        parser.error("provide --package and --ihp-cells together")
    if args.export and (not args.package or args.export.exists()):
        parser.error("--export requires --package and a new directory")
    with TemporaryDirectory(prefix="ew-i2c-pair-") as folder:
        directory = Path(folder)
        rows = run(directory, args.sweep)
        if rows != expand(CAPTURE.read_text(encoding="ascii")):
            raise ValueError("RTL differs from the saved two-chip capture")
        if args.package:
            design = routed(directory, args.package, args.ihp_cells)
            gates = run(directory, netlist=design)
            if rows != gates:
                raise ValueError("routed pin replay differs from RTL")
            print(f"PASS two routed wrappers match {len(rows)} RTL samples")
            if args.export:
                args.export.mkdir()
                (args.export / "i2c-pair.csv").write_text(compress(gates), encoding="ascii", newline="\n")
                (args.export / "i2c-pair.svg").write_text(waveform(gates), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
