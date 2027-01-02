## Replay the timing experiment

Run from the repository root with Python 3.10+ and Icarus Verilog (`iverilog` and `vvp` on PATH). The Python tools use only the standard library. Use `python3` on systems where `python` selects a different version. On Windows use `py -3` or `python` with Icarus available in the same shell. When using WSL, run the Linux interpreter and simulator together.

```sh
python verify.py --demo --report edgeweave-trace.html
```

Open the generated HTML file offline. Jump between changed clock edges, or zoom out to the entire read. Choose a fresh output filename each run. Omit the report option for terminal output only.

The demo compares a 242-word reference with a 202-word loop on the Tiny Tapeout wrapper, then deliberately moves one clock from the high phase into the low phase in a temporary copy. On the unstretched read, the first mismatch appears at cycle **3,719** relative to RUN. Each digit represents a clock tick. The arrow marks the first difference.

```text
SCL original  00000111111
SCL shifted   00000011111
                   ^
```

The two correct images match on **22,218 cycles** across seven scenarios. The shorter program saves 40 words and 280 host handshakes per load. It has the same execution time on these traces. [Experiment design and limits](VERIFICATION_PLAN.md)

## Add another protocol without touching RTL

```sh
python verify.py --onewire
python verify.py --onewire --vcd onewire.vcd
```

The quick demo reloads the same pin from push-pull UART to single-wire open drain without resetting the chip. It checks six representative data values, three bus faults and recovery, plus two deliberate timing bugs. The full regression checks all 256 values. [Timing, limitations and waveform guide](ONEWIRE.md)

## Try a different transaction

```sh
python bus_examples.py spi 3 0xA6 > transfer.ew
python assemble.py transfer.ew
python bus_examples.py i2c 0x52 0x19 > read.ew
python assemble.py read.ew --host 0x03
```

Use UTF-8 redirection, available in Bash and PowerShell 7. The first assembly command emits hex words. The second emits host nibbles with lanes 0 and 1 marked open-drain. Send each nibble with a request/acknowledge handshake and check status before sending RUN (`3`). [ISA, pinout and loader](RTL_CHECKPOINT.md)

## Reproduce the checks

```sh
python -m unittest -v
python verify.py
python verify.py --sweep
```

The first command runs the Python unit suite. The second includes those tests and runs the RTL benches, including `tb_stream`, `tb_service`, `tb_peripherals` and the simulated FPGA sensor loader. The shell entry point `sh sim/run.sh` forwards the same options. The optional sweep also assembles all 32,768 I²C address/index encodings, which occupy 186–208 words. The runner creates all simulator inputs in a temporary directory and prints the RTL hashes.

### What fast CI checks

The [push and PR workflow](.github/workflows/ci.yml) runs the Python suite, compares the generated Tiny Tapeout overlay, elaborates the two FPGA hosts, executes the default simulations, [replays the Python host](STREAMING.md#replay-the-tiny-tapeout-host) on RTL and IHP latches, and checks control and memory proofs. The editable `rtl/` sources select behavioral memory by default. The generated `src/` selects the IHP store. The [V3 configuration](src/config.json) defines 11,900 placement sites. A fast run does not perform layout.

Use `python verify.py --ihp-cells DIR` with the pinned Icarus 13 and both `sg13cmos5l_udp.v` and `sg13cmos5l_stdcell.v` in DIR. The [simulator setup](.github/actions/setup-ihp-sim/action.yml) records the hashes. Icarus 11 can leave delayed IHP signals undriven. Both streaming and peripheral benches run against the functional cells. The shorter watchdog in `tb_service` overrides a bare-core parameter. A routed wrapper has a fixed budget, so service remains an RTL test.

For real adapters see [the host API](STREAMING.md#host-interface). Use `exchange` for firmware-matched lengths or `exchange16` for the original demo. Both can pause polling with `sleep=time.sleep` and `poll_interval`.

### Assembler diagnostics

`python assemble.py file.ew` keeps the encoded words on stdout. Warnings on stderr cover trailing labels, streaming-only instructions, loops without an earlier count and unreachable unlabeled code. Use `--strict` to reject warnings, including the STREAM reminder for valid streaming programs. Labels follow Python identifiers, including non-ASCII characters. The assembler uses Python base-zero integer syntax. For example `1_0`, `0b1010`, `0o12` and `0xA` all mean ten. Quoted labels and arbitrary expressions are unsupported.

### Can arbitrary firmware leave a pin driven?

Run **python prove.py --mutation** with Yosys (see the pinned version in the [formal action](.github/actions/prove/action.yml)). [The proof](prove.py) uses temporal induction after a synchronous reset. Each instruction fetch is a fresh arbitrary 24-bit word, even if the program jumps back to the same address. The host request, nibble and pad inputs can change each cycle. No well-behaved firmware assumption is needed.

* An idle engine has zero output enables. No enabled open-drain lane drives a high value.
* Only a committed image can start. The loader cannot append past the 256-word limit. The open-drain mask and length remain stable during execution.
* Each continuing busy cycle consumes one unit of budget unless a streaming host consumes a valid RX byte and refreshes it. A zero budget terminates the run on the next edge, with reset and STOP taking priority. A new RUN can start again.

The optional negative control removes the open-drain guard in a temporary copy. Success requires a counterexample within 65 steps. The solver prints FAIL for that intentionally unsafe design. The abstraction covers digital control safety. It cannot establish RAM contents, protocol timing, metastability behavior or physical electrical limits.

### Check a synthesized wrapper

With Yosys on PATH, run in a fresh working tree from the repository root.

~~~sh
mkdir build_pynq_check
yosys -p "read_verilog rtl/edgeweave.v rtl/tt_um_edgeweave.v; synth -top tt_um_edgeweave; check -assert; write_verilog -noattr build_pynq_check/netlist.v"
python verify.py --netlist build_pynq_check/netlist.v --demo
~~~

This compares the generic synthesized wrapper and RTL through their pins for 22,218 I2C cycles, then runs the three board scenarios against the same netlist. It checks functional behavior before technology mapping. The official IHP flow separately requires the physical netlist and foundry cell models.

