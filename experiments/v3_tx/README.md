# EdgeWeave V3 TX recovery and compatibility

**[IHP layout and signoff results](asic.md)** · All eight physical workflow jobs passed at `5fcecad`. The default implementation is [the V3 core](../../rtl/edgeweave.v). The [V2 archive](https://github.com/shiventaparia/EdgeWeave/tree/archive/v2) preserves the old design.

A late TX byte can restart V2. Start a committed `DELAY 2, HALT` image in stream mode and immediately send `6 9 5`. The engine halts one cycle before it acknowledges `6`. V2 reports status 6, then interprets the high nibble `9` as a fresh STREAM command. The low nibble `5` can stop that run. Payload `0` can instead invalidate the image.

V3 reserves the next two host transfers whenever the command parser sees `6`. A two-bit count survives engine termination. The transport acknowledges discarded transfers with the usual latency. They cannot reach the command decoder, POP, STOP or the IHP program store. The wrapper, instruction set and normal byte order stay the same.

## Host contract

| Condition at the header or during the byte | Effect |
| --- | --- |
| Streaming with TX ready | Take high then low nibble. Data `6` does not start a nested frame. |
| Idle at the header | Keep V2's status 6. Discard both payload nibbles. |
| Busy without TX space or in a non-streaming run | Ignore the byte. The engine keeps executing. TX ready stays low until the discarded byte ends, even if space opens earlier. |
| HALT, watchdog or another engine fault during TX | Preserve the terminal status and release the pads. Discard any outstanding payload. If the last transfer and termination coincide, the internal TX latch can still fill. A new run clears it. |
| Host pauses or loses its position | Silence never ends the frame. Finish the known remaining transfers or reset the interface and reload the image. |

**Compatibility boundary.** A host that used an invalid standalone `6` must change. A following STOP also counts as data until the frame ends. The watchdog can stop the engine but cannot determine which host nibble comes next. After any ambiguous partial TX, including a transport exception in [stream_host.py](../../stream_host.py), assert reset across a rising clock edge with request low before reloading. Do not retry from an unknown boundary.

## Run from the repository root

Use Python 3.10+, Icarus and Yosys. The [CI setup](../../.github/actions/setup-ihp-sim/action.yml) pins the two CMOS5L model files for the optional tests.

```sh
python3 -B verify.py
python3 -B prove.py --mutation
python3 -B experiments/v3_tx/check.py --directed
python3 -B experiments/v3_tx/check.py
python3 -B experiments/v3_tx/check.py --formal
python3 -B experiments/v3_tx/check.py --directed --ihp-cells "$MODEL_DIR"
```

Omit `--directed` with `--ihp-cells` for the longer store, protocol and reload suite. The [TX workflow](../../.github/workflows/v3-tx.yml) runs directed cell checks and the guard proof for matching pull requests and pushes to `main`. The [fast checks](../../.github/workflows/ci.yml) run the complete RTL regression separately.

[check.py](check.py) verifies the production core, wrapper and [frozen V2 test input](fixtures/v2_reference.v) by SHA-256. All normal entry points use the V3 core directly. The archived V2 module is only compiled by the comparison tests.

### Repeat the comparison on the two routed chips

Download the [V2 package](https://github.com/shiventaparia/EdgeWeave/actions/runs/52125143560/artifacts/17988018260) and [V3 package](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/artifacts/18218221209) into separate folders. Use the pinned IHP models above. The bench checks each routed Verilog digest and connects the ports by name because the order differs from RTL.

```sh
python3 -B experiments/v3_tx/check.py --directed --ihp-cells "$MODEL_DIR" --routed-pair v2/tt_submission.zip v3/tt_submission.zip
```

For [each possible byte](tb_late.v), the engine halts one clock before acknowledging the TX command. Count a restart once if busy goes high after either payload transfer. The RTL and functional gate runs each produced 56 restarts on V2, zero on V3, and 256 successful explicit restarts on V3. The equal-traffic replay separately matched all 22,498 cycles. The test does not model extracted propagation delays.

## Verification evidence

- [tb_tx.v](tb_tx.v) reproduced the V2 restart, then checked the fix with behavioral and IHP latch storage. All 256 rejected bytes passed. HALT and watchdog each passed 11 alignments around the header, high and low acknowledgments. Cases also cover mailbox refill, preserved RX, payload STOP, partial-frame reset and long host silence.
- [compare.v](compare.v) compared all 24 output and enable bits on every active clock of the existing [stream test](../../sim/tb_stream.v). All 22,498 samples matched, including 256-word readback, two full-duplex 16-byte SPI frames, stalls, drain, STOP and an open-drain fault. This comparison covers those transactions only.
- Both the reference and candidate passed the 50 Python tests and the RTL regression under Icarus 13. The I²C timing mutation was detected at cycle 3,719. A generic Yosys-synthesized candidate passed store, streaming SPI and self-test replay and matched all 22,218 V2 I²C cycles.
- Yosys 0.23 proved the existing controller invariants plus [TX assertions](properties.vh) by temporal induction. The proof assumes initial reset and arbitrary instruction fetches at the default depth. It checks frame count, ready, handshake, valid byte assembly and idle state preservation. Removing the discard condition yielded a counterexample. The proof excludes physical memory timing and metastability.

### Isolated PYNQ-Z2 comparison

Two fresh Vivado 2022.2 runs used the same `b34da9e` fixture, `xc7z020clg400-1`, `board.xdc`, command ROM and [self-test flow](../../fpga/selftest.tcl). The MMCM derives 12 MHz from the 125 MHz reference. These are results for the complete board fixture.

| Routed metric | V2 reference | V3 experiment |
| --- | ---: | ---: |
| Setup slack | +71.415 ns | +70.073 ns |
| Hold slack | +0.060 ns | +0.106 ns |
| Slice LUTs / registers / RAMB18 | 664 / 281 / 1 | 671 / 283 / 1 |
| Routed nets / routable nets | 900 / 900 | 893 / 893 |
| Routing errors / unconstrained internal endpoints | 0 / 0 | 0 / 0 |

Both runs generated local bitstreams. Each had one DRC warning, `ZPS7-1`, because the standalone board fixture omits the processor block. The two asynchronous buttons and four LEDs have timing exceptions. XSim produced `0111 → 1011 → 0111` on both designs. Board startup, external I/O timing and hardware behavior remain unmeasured.

To reproduce from a clone containing `b34da9e` with Vivado on PATH, export only the fixture and choose one core per directory.

```sh
set -eu
for rev in v2 v3; do
  d=$(mktemp -d)
  git archive b34da9e fpga examples assemble.py rtl/tt_um_edgeweave.v | tar -x -C "$d"
  if [ "$rev" = v2 ]; then
    git archive b34da9e rtl/edgeweave.v | tar -x -C "$d"
  else
    python3 -B experiments/v3_tx/check.py --emit "$d/rtl/edgeweave.v"
  fi
  echo "$rev reports in $d/build_pynq_verified"
  (cd "$d" && mkdir build_pynq_verified &&
    python3 -B -m fpga.rom build_pynq_verified/commands.mem &&
    vivado -mode batch -source fpga/selftest.tcl -log build_pynq_verified/run.log -nojournal)
done
```

Generated V3 core SHA-256 (LF) is `6953766e1b1a8bbbdcda6167a3ac0b7dc036e122ccdd7f7b7da12276e7749cc9`. The original [V2 submission evidence](../../results/v2.md) applies only to V2. For the ASIC version, use the [V3 artifact and matching source](asic.md). Physical board and silicon measurements remain pending.
