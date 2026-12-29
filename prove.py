"""Prove control and pad invariants with Yosys SAT. No FPGA or PDK needed."""
import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent

PROPERTIES = """
  reg started = 0;
  always @(posedge clk) begin
    started <= 1;
    if (!started) assume(!rst_n);
    if (started) begin
      // The fixed nine-bit PC represents the address following word 255.
      assert(ADDR_BITS == 8);
      assert(length <= (1 << ADDR_BITS));
      assert(pc <= (1 << ADDR_BITS));
      assert(!busy || read_part == 3);
      assert(!busy || streaming || (!tx_valid && bits_left == 0));
      // HALT can leave a partial shift. BEGIN clears streaming but can
      // retain TX validity. Only reset or a new start guarantees fresh state.
      assert(parser != LOAD_TX || (busy && streaming && !tx_valid && parts<=1));
      assert(!rx_valid || streaming);
      assert(parser != LOAD_WORD || (loading && length < 256 && parts <= 5));
      assert(parser != LOAD_OD || parts <= 1);
      assert(!committed || (!loading && length != 0));
      assert(!busy || (committed && (parser == IDLE || parser == LOAD_TX) && status == 0));
      assert(busy || (pad_oe == 0 && pad_out == 0));
      assert((pad_oe & pad_out & od) == 0);
      assert(budget <= WATCHDOG);
      if (!$past(rst_n)) begin
        assert(!busy && !committed && !loading && length == 0);
        assert(!h_ack && status == 0 && od == 0);
        assert(!tx_valid && bits_left == 0 && !streaming && read_part == 0);
      end else begin
        assert(h_ack == $past(req_s));
        if ($past(busy)) begin
          assert(od == $past(od) && length == $past(length));
          if ($past(tx_valid)) assert(tx_byte == $past(tx_byte));
          if (!$past(streaming && !stop_now && budget != 0 && delay_left == 0 &&
                     pc < length && op[23:20] == 9 && shifting && !(od[op[19:17]] && tx_bit))) begin
            assert(tx_shift == $past(tx_shift) && bits_left == $past(bits_left));
            if ($past(tx_valid)) assert(tx_valid);
          end else if ($past(bits_left) == 0) begin
            assert(!tx_valid && bits_left == 7);
            assert(tx_shift == {$past(tx_byte[6:0]), 1'b0});
          end else begin
            assert(bits_left == $past(bits_left) - 1);
            assert(tx_shift == {$past(tx_shift[6:0]), 1'b0});
          end
          if ($past(!stop_now && budget != 0 && delay_left == 0 && pc < length &&
                    streaming && op[23:20] == 11 && od[op[19:17]]))
            assert(!busy && status == 3 && pad_oe == 0);
          if ($past(stop_now)) assert(!busy && status == 7);
          else if ($past(budget) == 0) assert(!busy && status == 4);
          else if (busy && $past(streaming && pop)) assert(budget==WATCHDOG);
          else if (busy) assert(budget == $past(budget) - 1);
          if ($past(rx_valid && !pop)) begin
            assert(rx_valid && rx_byte==$past(rx_byte));
          end
        end else if (busy) begin
          assert($past(committed && request && parser == IDLE && (h_data == 3 || h_data == 9)));
          assert(budget == WATCHDOG && pc == 0 && history == 0 && !rx_valid && !tx_valid);
          assert(bits_left == 0 && read_part == 3);
        end else if (!$past(committed) && committed) begin
          // COMMIT enables readback. Execution disables it until another commit.
          assert(read_part == 0 && pc == 0);
        end else if (committed && $past(read_part) != 3) begin
          assert(read_part <= 2);
        end else if (committed && $past(read_part) == 3) begin
          assert(read_part == 3);
        end
      end
    end
  end
"""


def replace_once(source, key, replacement):
    if source.count(key) != 1:
        raise ValueError(f"RTL changed, review proof instrumentation for {key!r}")
    return source.replace(key, replacement)


def instrument(source):
    # Every fetch can return a fresh arbitrary word, even at the same PC.
    # This includes all possible contents of the real instruction store.
    source = replace_once(source, "wire [23:0] op = mem[pc[ADDR_BITS-1:0]];",
                          "(* anyseq *) wire [23:0] op;")
    return replace_once(source, "endmodule", PROPERTIES + "\nendmodule")


def run(source, mutation=False):
    with TemporaryDirectory(prefix="edgeweave-proof-") as tmp:
        Path(tmp, "proof.v").write_text(source)
        yosys=os.environ.get("YOSYS","yosys")
        help_text=subprocess.check_output([yosys,"-Q","-T","-p","help chformal"],text=True)
        lower="async2sync; chformal -lower; " if "-lower" in help_text else ""
        script = ("read_verilog -formal proof.v; prep -top edgeweave; "
                  + lower + "opt_clean -purge; sat -set-assumes -prove-asserts "
                  + ("-seq 65 -falsify" if mutation else
                     "-tempinduct -seq 2 -maxsteps 10 -verify"))
        result = subprocess.run([yosys, "-p", script], cwd=tmp,
                                capture_output=True, text=True, timeout=120)
        marker = "model found: FAIL!" if mutation else "Induction step proven: SUCCESS!"
        if result.returncode or marker not in result.stdout:
            raise RuntimeError(result.stdout[-1500:] + result.stderr[-1200:])
        print("PASS", marker, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mutation", action="store_true", help="also break the open-drain guard")
    args = parser.parse_args()
    rtl = instrument((ROOT / "rtl/edgeweave.v").read_text())
    run(rtl)
    if args.mutation:
        print("Negative control: require a counterexample with the open-drain guard removed")
        run(replace_once(rtl, "if (|(drive_oe & drive_data & od))", "if (1'b0)"), True)
