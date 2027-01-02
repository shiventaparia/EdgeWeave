"""Connect two EdgeWeave chips at their pins and replay one register read."""
import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from assemble import assemble
from bus_examples import i2c_write_read
from pair_trace import audit, audit_bounded, compress, expand, expand_bounded, waveform
from verify import ROOT, simulate

TARGET = ROOT / "examples/i2c_target.ew"
CAPTURE = ROOT / "results/i2c-pair.csv"
BOUNDED_CAPTURE = ROOT / "results/i2c-pair-bounded.csv"
NETLIST = "dc328225206d4f21aaaf80a36b3150df25e2619731a4e92a92dc4f1171dcb858"
CELLS = {
    "udp": "5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055",
    "stdcell": "485945f1b167daa68354548f46c95bdbff7d931516fc5b4edd47f2e2cd555735",
}


def ihp_models(models):
    """Load the pinned functional cell models for wrapper replay."""
    parts = [b"`define FUNCTIONAL\n`define SIM"]
    for kind, expected in CELLS.items():
        data = (models / f"sg13cmos5l_{kind}.v").read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"unexpected {kind} model")
        parts.append(data)
    return b"\n".join(parts)


def routed(directory, package, models):
    cells = ihp_models(models)
    with ZipFile(package) as z:
        netlist = z.read("tt_submission/tt_um_edgeweave.v")
    if hashlib.sha256(netlist).hexdigest() != NETLIST:
        raise ValueError("expected the verified V3 functional netlist")
    design = directory / "design.v"
    design.write_bytes(cells + b"\n" + netlist)
    return design


def bounded_source():
    """Make the host commit its reply before we ACK the read address."""
    source = TARGET.read_text(encoding="utf-8")
    # UO6 -> UIO4 carries RX_VALID. UO7 -> UIO5 carries TX_READY.
    # Check the initial levels too, so a stuck-low flag cannot imply success.
    edits = {
        "publish\n": "publish\nwait 4,1,16\n",
        "read_ack:\n": """read_ack:
# Hold only SCL. A WAIT timeout releases both pins without sending ACK.
drive 2,0
wait 4,0,256
jpin 5,1,reject
drive 3,0
delay 5
""",
    }
    for anchor, replacement in edits.items():
        if source.count(anchor) != 1:
            raise ValueError(f"expected one firmware anchor {anchor!r}")
        source = source.replace(anchor, replacement)
    return "wait 5,1,16\n" + source


def run(directory, sweep=False, netlist=None, *, bounded=False):
    target = assemble(bounded_source() if bounded else TARGET.read_text(encoding="utf-8"))
    programs = [target, assemble(i2c_write_read(0x52, 0x19)),
                assemble(i2c_write_read(0x53, 0x19)), assemble(i2c_write_read(0x52, 0xe7))]
    if sweep:
        programs.extend(assemble(i2c_write_read(0x52, i)) for i in range(256))
    words = [w for program in programs for w in (len(program), *program)]
    (directory / "pair.hex").write_text("".join(f"{w:06x}\n" for w in words), encoding="ascii")
    print(f"Target {len(target)} words, controller {len(programs[1])} words", flush=True)
    simulate(directory, "tb_i2c_pair", f"-DWORDS={len(words)}",
             f"-DSWEEP={256 if sweep else 0}", f"-DBOUNDED={int(bounded)}", netlist=netlist)
    rows = (directory / "pins.txt").read_text(encoding="ascii").splitlines()
    if bounded:
        describe_bounded(rows)
    else:
        describe(rows)
    return rows


def describe(rows):
    start, stop = audit(rows)
    print("PASS START A4 ACK 19 ACK RESTART A5 ACK 4C NACK STOP")
    print(f"Target alone held SCL low for {stop-start} clocks "
          f"({(stop-start)/12:.2f} us), samples [{start}, {stop})")


def describe_bounded(rows):
    widths = audit_bounded(rows)
    print(f"PASS {len(widths)} bounded transactions, {len(rows)} samples")
    print("Target-only SCL stretch in controller clocks:", *widths)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sweep", action="store_true", help="also test all 256 indices in RTL")
    parser.add_argument("--package", type=Path, help="also replay the short tests on a V3 TT ZIP")
    parser.add_argument("--ihp-cells", type=Path, help="directory of IHP UDP and standard-cell models")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inspect", action="store_true", help="check the saved pin capture without Icarus")
    mode.add_argument("--inspect-bounded", type=Path, nargs="?", const=BOUNDED_CAPTURE,
                      metavar="CSV", help="audit the saved bounded capture or a supplied CSV")
    mode.add_argument("--bounded", action="store_true", help="test the target with a reply deadline")
    mode.add_argument("--emit-bounded", action="store_true", help="print the optional target assembly")
    parser.add_argument("--export", type=Path, help="save the bounded CSV or original gate replay in a new folder")
    args = parser.parse_args()
    if args.inspect or args.inspect_bounded or args.emit_bounded:
        if args.sweep or args.package or args.ihp_cells or args.export:
            parser.error("inspection and assembly output do not run simulations")
        if args.emit_bounded:
            print(bounded_source(), end="")
            return
        if args.inspect_bounded:
            describe_bounded(expand_bounded(args.inspect_bounded.read_text(encoding="ascii")))
            return
        rows = expand(CAPTURE.read_text(encoding="ascii"))
        describe(rows)
        if waveform(rows) != CAPTURE.with_suffix(".svg").read_text(encoding="utf-8"):
            raise ValueError("saved waveform differs from capture")
        print(f"PASS checked saved chart against {len(rows)} samples (offline, no simulation)")
        return
    if bool(args.package) != bool(args.ihp_cells):
        parser.error("provide --package and --ihp-cells together")
    if args.export and (args.export.exists() or not (args.package or args.bounded)):
        parser.error("--export requires a new directory and either --bounded or --package")
    with TemporaryDirectory(prefix="ew-i2c-pair-") as folder:
        directory = Path(folder)
        rows = run(directory, args.sweep, bounded=args.bounded)
        if not args.bounded and rows != expand(CAPTURE.read_text(encoding="ascii")):
            raise ValueError("RTL differs from the saved two-chip capture")
        if args.package:
            design = routed(directory, args.package, args.ihp_cells)
            gates = run(directory, netlist=design, bounded=args.bounded)
            if rows != gates:
                raise ValueError("routed pin replay differs from RTL")
            print(f"PASS two routed wrappers match {len(rows)} RTL samples")
        if args.export:
            args.export.mkdir()
            filename = BOUNDED_CAPTURE.name if args.bounded else CAPTURE.name
            (args.export / filename).write_text(compress(rows), encoding="ascii", newline="\n")
            if not args.bounded:
                (args.export / "i2c-pair.svg").write_text(waveform(rows), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
