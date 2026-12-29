"""Build the isolated TX experiment or run its regressions from a clean checkout."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import prove
import stream
import verify


def checked(path, expected):
    text = path.read_text(encoding="utf-8")
    if hashlib.sha256(text.encode()).hexdigest() != expected:
        raise ValueError(f"{path.name} differs from V2, review the experiment before rebasing")
    return text


def candidate(core):
    # Leave both V2 source trees and all hardening inputs untouched.
    core = prove.replace_once(core, """  wire request = req_s != h_ack;
  wire tx_ready = streaming && busy && !tx_valid && parser==IDLE;""",
                              (HERE / "guard.vh").read_text().rstrip())
    # ACK reflects the transport, even for a discarded payload nibble.
    return prove.replace_once(core, """      if (request) begin
        h_ack <= req_s;""", """      h_ack <= req_s;
      if (request) begin""")


def formal(core):
    source = prove.replace_once(prove.instrument(core), "endmodule",
                                (HERE / "properties.vh").read_text() + "\nendmodule")
    prove.run(source)
    print("Negative control: bypass TX discard and require a counterexample", flush=True)
    prove.run(prove.replace_once(source, "host_strobe && !discard_tx", "host_strobe"), True)


def directed(tmp, source, *flags):
    rtl = tmp / "dut.v"
    rtl.write_text(source)
    iv = [os.environ.get("IVERILOG", "iverilog")]
    vv = [os.environ.get("VVP", "vvp")]
    if base := os.environ.get("IVL_BASE"):
        iv.extend(["-B", base])
        vv.extend(["-M", base])
    subprocess.run([*iv, "-g2012", *flags, "-s", "tb_tx", "-o", "tx.vvp",
                    HERE / "tb_tx.v", rtl], cwd=tmp, check=True)
    subprocess.run([*vv, "tx.vvp"], cwd=tmp, check=True, timeout=120)


def compare(tmp, legacy, core, wrapper):
    # Run the unmodified pin driver against both complete Tiny Tapeout tops.
    ref = prove.replace_once(legacy, "module edgeweave #", "module edgeweave_v2 #")
    ref_top = prove.replace_once(wrapper, "edgeweave core(", "edgeweave_v2 core(")
    both = tmp / "compare.v"
    both.write_text("\n".join([
        ref, prove.replace_once(ref_top, "module tt_um_edgeweave ", "module v2 "),
        core, prove.replace_once(wrapper, "module tt_um_edgeweave ", "module v3 "),
        (HERE / "compare.v").read_text()]))
    stream.replay(tmp, netlist=both)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--emit", type=Path, help="write the V3 core to a new file only")
    mode.add_argument("--formal", action="store_true", help="run Yosys induction and mutation")
    mode.add_argument("--ihp-cells", type=Path, help="also test the IHP store with the specified models")
    parser.add_argument("--directed", action="store_true", help="stop after TX and V2 comparison tests")
    args = parser.parse_args()
    if args.directed and (args.emit or args.formal):
        parser.error("--directed is a simulation option")
    legacy = checked(verify.CORE, "eceb30864796247fc43c2b64710760f0bc7f0dc10f73f8a6cd770197cfd12c29")
    wrapper = checked(verify.WRAPPER, "120ca8f582ba6aebf8eb67edcb4a795d4c72fe4d627382b86be84cba53d3fe51")
    core = candidate(legacy)
    if args.emit:
        with args.emit.open("x", encoding="ascii", newline="\n") as output:
            output.write(core)
        return
    if args.formal:
        formal(core)
        return

    with TemporaryDirectory(prefix="edgeweave-tx-") as directory:
        tmp = Path(directory)
        directed(tmp, legacy, "-DWITNESS_V2")
        directed(tmp, core)
        compare(tmp, legacy, core, wrapper)
        if args.ihp_cells:
            print("Running TX cases with IHP storage", flush=True)
            models = [(args.ihp_cells / f"sg13cmos5l_{k}.v").read_text(encoding="utf-8")
                      for k in ("udp", "stdcell")]
            directed(tmp, "\n".join(["`define FUNCTIONAL", "`define SIM", *models,
                                     "`define EDGEWEAVE_IHP", core]))
        if args.directed:
            return

        # Reuse the actual CLI and its --ihp-cells mode. All imported replay
        # helpers use the same verify module and therefore the same candidate.
        verify.CORE = tmp / "edgeweave.v"
        verify.CORE.write_text(core)
        verify.main()


if __name__ == "__main__":
    main()
