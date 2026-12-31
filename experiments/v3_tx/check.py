"""Check the production V3 core against the frozen V2 reference and exercise TX recovery."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import prove
import stream
import verify


def checked(path, expected):
    text = path.read_text(encoding="utf-8")
    if hashlib.sha256(text.encode()).hexdigest() != expected:
        raise ValueError(f"{path.name} does not match the pinned verification input")
    return text


def formal(core):
    source = prove.replace_once(prove.instrument(core), "endmodule",
                                (HERE / "properties.vh").read_text() + "\nendmodule")
    prove.run(source)
    print("Negative control: bypass TX discard and require a counterexample", flush=True)
    prove.run(prove.replace_once(source, "host_strobe && !discard_tx", "host_strobe"), True)


def simulate(tmp, bench, source, *flags):
    rtl = tmp / "dut.v"
    rtl.write_text(source)
    iv = [os.environ.get("IVERILOG", "iverilog")]
    vv = [os.environ.get("VVP", "vvp")]
    if base := os.environ.get("IVL_BASE"):
        iv.extend(["-B", base])
        vv.extend(["-M", base])
    subprocess.run([*iv, "-g2012", *flags, "-s", bench, "-o", "tx.vvp",
                    HERE / (bench + ".v"), rtl], cwd=tmp, check=True)
    subprocess.run([*vv, "tx.vvp"], cwd=tmp, check=True, timeout=480)


def compare(tmp, tops):
    # First force the race. Then compare only traffic with unchanged semantics.
    simulate(tmp, "tb_late", tops)
    both = tmp / "compare.v"
    both.write_text(tops + "\n" + (HERE / "compare.v").read_text())
    stream.replay(tmp, netlist=both)


def rtl_pair(legacy, core, wrapper):
    ref = prove.replace_once(legacy, "module edgeweave #", "module edgeweave_v2 #")
    ref_top = prove.replace_once(wrapper, "edgeweave core(", "edgeweave_v2 core(")
    return "\n".join([
        ref, prove.replace_once(ref_top, "module tt_um_edgeweave ", "module v2 "),
        core, prove.replace_once(wrapper, "module tt_um_edgeweave ", "module v3 ")])


def routed_pair(packages):
    # The top name is shared. Verify each functional netlist before renaming.
    parts = []
    for path, name, digest in zip(packages, ("v2", "v3"), (
            "5ea1adcc4dd7f72fab5592a25481e50d63849e49a89ab8261596348374afea98",
            "dc328225206d4f21aaaf80a36b3150df25e2619731a4e92a92dc4f1171dcb858")):
        with ZipFile(path) as z:
            data = z.read("tt_submission/tt_um_edgeweave.v")
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"unexpected {name} routed input from {path}")
        parts.append(prove.replace_once(data.decode(), "module tt_um_edgeweave ", f"module {name} "))
    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--emit", type=Path, help="write the V3 core to a new file only")
    mode.add_argument("--formal", action="store_true", help="run Yosys induction and mutation")
    mode.add_argument("--ihp-cells", type=Path, help="also test the IHP store with the specified models")
    parser.add_argument("--directed", action="store_true", help="stop after TX and V2 comparison tests")
    parser.add_argument("--routed-pair", nargs=2, type=Path, metavar=("V2_ZIP", "V3_ZIP"),
                        help="also compare the two signed-off functional netlists with --ihp-cells")
    args = parser.parse_args()
    if args.directed and (args.emit or args.formal):
        parser.error("--directed is a simulation option")
    if args.routed_pair and not args.ihp_cells:
        parser.error("--routed-pair requires --ihp-cells")
    legacy = checked(HERE / "fixtures/v2_reference.v", "eceb30864796247fc43c2b64710760f0bc7f0dc10f73f8a6cd770197cfd12c29")
    wrapper = checked(verify.WRAPPER, "120ca8f582ba6aebf8eb67edcb4a795d4c72fe4d627382b86be84cba53d3fe51")
    core = checked(verify.CORE, "6953766e1b1a8bbbdcda6167a3ac0b7dc036e122ccdd7f7b7da12276e7749cc9")
    if args.emit:
        with args.emit.open("x", encoding="ascii", newline="\n") as output:
            output.write(core)
        return
    if args.formal:
        formal(core)
        return

    with TemporaryDirectory(prefix="edgeweave-tx-") as directory:
        tmp = Path(directory)
        simulate(tmp, "tb_tx", legacy, "-DWITNESS_V2")
        simulate(tmp, "tb_tx", core)
        compare(tmp, rtl_pair(legacy, core, wrapper))
        if args.ihp_cells:
            print("Running TX cases with IHP storage", flush=True)
            models = [(args.ihp_cells / f"sg13cmos5l_{k}.v").read_text(encoding="utf-8")
                      for k in ("udp", "stdcell")]
            cells = "\n".join(["`define FUNCTIONAL", "`define SIM", *models, ""])
            simulate(tmp, "tb_tx", cells + "`define EDGEWEAVE_IHP\n" + core)
            if args.routed_pair:
                print("Running paired routed netlists", flush=True)
                compare(tmp, cells + routed_pair(args.routed_pair))
        if args.directed:
            return

    verify.main()


if __name__ == "__main__":
    main()
