# EdgeWeave

**[Build #15 passed all seven jobs](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782)** · [Layout package](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/artifacts/17090921847) · [Timing, electrical checks and hashes](BUILD_HISTORY.md#shorter-control-paths-in-build-15) · [Recheck the results](VERIFICATION_PLAN.md#recheck-the-routed-archives)

The experimental 8×4 IHP layout at [79fbef5](https://github.com/shiventaparia/EdgeWeave/commit/79fbef546788a34598612b1a79b68fc13a7677db) meets the 12 MHz timing target with zero reported electrical violations. The default branch still carries build #10.

[![Default branch IHP layout and checks](https://github.com/shiventaparia/EdgeWeave/actions/workflows/edgeweave-ihp.yml/badge.svg?branch=main)](https://github.com/shiventaparia/EdgeWeave/actions/workflows/edgeweave-ihp.yml) | [Stable build #10](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697) | [Previous builds and failure analysis](BUILD_HISTORY.md)

EdgeWeave is a programmable pin engine for the [Jane Street Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/). A host loads 24-bit instructions into a 256-word store. The same eight pins can transmit a UART frame, follow a keyboard clock or wait for an I²C target to release a line.

**Can a timing bug hide behind the right byte?** In the I²C demo, the correct program and a deliberately faulty copy both read `0x4C` and report success. The faulty copy releases the clock a cycle late. A trace comparison catches the difference.

## PYNQ-Z2 lab

[Run the standalone board test](fpga/LAB.md) to see UART, a deliberate timeout and SPI in one FPGA configuration. Hold BTN0 through a BTN1 reset to inject a return-path fault.

## Replay the timing experiment

Run from the repository root with Python 3.10+ and Icarus Verilog (`iverilog` and `vvp` on PATH). The Python tools use only the standard library. Use `python3` if that is your interpreter name.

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

## What runs on the engine

| Firmware | Words | Evidence from RTL simulation |
| --- | ---: | --- |
| [UART TX](examples/uart_a6.ew) / [RX](examples/uart_rx.ew) | 23 / 12 | TX `A6` decoded at bit centers. RX checked all 256 bytes at three bit periods, plus a false start and a bad stop. |
| [SPI controller](bus_examples.py) | 55 | Modes 0–3. In each mode the controller sends `D6` and accepts all 256 return bytes at 12 clocks per half-period. |
| [I²C register read](examples/i2c_reg_read.ew) | 202 | Register `19` at address `52` (hex), repeated START, replies `B3` and `4C`, target NACKs, stretching and stuck SCL. |
| [PS/2 receive](examples/ps2_rx.ew) | 27 | All 256 payloads on a device-supplied clock. Rejects all 11 single-bit flips in one test frame and times out on incomplete frames. |

[One simulation](sim/tb_reload.v) runs UART TX, UART RX and PS/2 RX consecutively on one instance without a reset. PS/2 needs odd parity. The program uses the instruction address as one bit of state, so it can check parity while keeping all eight payload bits. The [original core](https://github.com/shiventaparia/EdgeWeave/tree/8cbfd78b4940c83d7d6e4bd6a55b71e523010548) used a synchronous program array. The FPGA retains that implementation. The ASIC has a separate gated-latch store with the same host protocol.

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

The first command runs 20 Python tests. The second includes them and runs the RTL suites. The optional sweep also assembles all 32,768 I²C address/index encodings, which occupy 186–208 words. The runner creates all simulator inputs in a temporary directory and prints the RTL hashes.

### Can arbitrary firmware leave a pin driven?

Run **python prove.py --mutation** with Yosys (tested with 0.23). [The proof](prove.py) uses temporal induction after a synchronous reset. Each instruction fetch is a fresh arbitrary 24-bit word, even if the program jumps back to the same address. The host request, nibble and pad inputs can change each cycle. No well-behaved firmware assumption is needed.

* An idle engine has zero output enables. No enabled open-drain lane drives a high value.
* Only a committed image can start. The loader cannot append past the 256-word limit. The open-drain mask and length remain stable during execution.
* Each continuing busy cycle consumes one unit of budget. A zero budget terminates the run on the next edge, with reset and STOP taking priority. A new RUN can start again.

The optional negative control removes the open-drain guard in a temporary copy. Success requires a counterexample within 65 steps. The solver prints FAIL for that intentionally unsafe design. The abstraction covers digital control safety. It cannot establish RAM contents, protocol timing, metastability behavior or physical electrical limits.

### Check a synthesized wrapper

With Yosys on PATH, run in a fresh working tree from the repository root.

~~~sh
mkdir build_pynq_check
yosys -p "read_verilog rtl/edgeweave.v rtl/tt_um_edgeweave.v; synth -top tt_um_edgeweave; check -assert; write_verilog -noattr build_pynq_check/netlist.v"
python verify.py --netlist build_pynq_check/netlist.v --demo
~~~

This compares the generic synthesized wrapper and RTL through their pins for 22,218 I2C cycles, then runs the three board scenarios against the same netlist. It checks functional behavior before technology mapping. The official IHP flow separately requires the physical netlist and foundry cell models.

## Physical implementation

### Build #15 on this branch

| Check | Result |
| --- | --- |
| [Layout](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154069134703) | Routing and Magic DRC clean, LVS matched, zero antenna violations |
| [Post-route reports](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154122780533) | Setup and hold met at all three corners. Zero fanout, capacitance or slew violations |
| [Tiny Tapeout precheck](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154143818956) | 10/10 passed, zero items across three KLayout reports |
| [Official gate simulation](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154122780477) | Reset and reload passed |
| [Routed pins](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154122780528) | All 256 addresses tested twice, overflow and jump to 255 checked, 22,218 matching I²C cycles, fault injection and recovery passed in simulation |

A dedicated PC reset fixed the unknown address seen in #12. Placing the recurring feedback delays before clock tree synthesis reduced the hold repair time that caused #13 to time out. [Build #14](BUILD_HISTORY.md#build-14-results) passed the official checks but still had 24 nets beyond electrical limits. In #15 we [split long wires with buffers](asic/STORE.md#wiring-in-build-15). Worst hold slack fell from +0.1280 to +0.0636 ns. Worst setup slack remains exactly 0 ns with latch time borrowing, so there is no reported positive setup margin. [The archive comparison](https://github.com/shiventaparia/EdgeWeave/actions/runs/50000763702/job/154126222961) confirmed the same timing constraints for both layouts.

### Build #10 on the default branch

[ASIC store and routing checks](asic/STORE.md) describes the 8x4 IHP build, cell-model regression and the distinction between local area estimates and routed results.

**ASIC** &mdash; [Build ten](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697) produced an 8x4 IHP layout at [65bade4](https://github.com/shiventaparia/EdgeWeave/commit/65bade4). Routing and Magic DRC reported zero errors. LVS matched and the official gate-level reset and reload test passed. The [layout package](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697/artifacts/16969119685) includes GDS, the routed netlist and nominal SPEF.

**Timing** &mdash; At 83.33 ns (12 MHz), extracted worst setup slack was 0.0000 ns and worst hold slack was +0.1247 ns. All three corners met setup and hold. **Build #10 has electrical issues** with fanout, capacitance and transition time. [Corner results, limitations and file hashes](BUILD_HISTORY.md#extracted-timing-and-electrical-checks)

**Post-layout testing** &mdash; [Tiny Tapeout precheck](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697/job/153213739120) passed all ten cases, including KLayout DRC. The [routed netlist](https://github.com/shiventaparia/EdgeWeave/actions/runs/49744642755/job/153241218543) matched all 22,218 I2C cycles and passed the simulated UART, timeout, SPI and fault recovery cases. [How to read the results](VERIFICATION_PLAN.md#post-layout-tests)

### FPGA

The [standalone PYNQ-Z2 build](fpga/LAB.md) passed Vivado routing, timing and board-model simulation. The separate [debug wrapper](fpga/README.md) uses stubbed debug IP in simulation. Physical board measurements remain outstanding.

## Previous builds and why they failed

The original array reached detailed routing with disconnected guides. A smaller latch array timed out during timing repair. Once timing repair finished, splitting the write path across 16 banks increased routing overflow from 103,145 to 138,984 units. Grouping the read trees with the memory rows reduced that to **1,577**. The remaining congestion was entirely on Metal3. Moving the write selectors and lowering the Metal3 reserve raised overflow to 6,609. The archived layout shows that the repair step split the 384 bank signals across 1,151 nets before the cells moved. Preserving those signals brought global overflow to **zero**. [Build seven](https://github.com/shiventaparia/EdgeWeave/actions/runs/49613906670) then timed out during detailed routing with 1,551 violations at the last completed iteration. [Build eight](https://github.com/shiventaparia/EdgeWeave/actions/runs/49688506782) reserved additional routing tracks but stopped earlier with 4,531 units of global overflow. [Build nine](https://github.com/shiventaparia/EdgeWeave/actions/runs/49706462849) moved the register reset ties and reduced overflow to 598, all on Metal3.

[Compare all nine attempts, the router reports and the changes each one motivated](BUILD_HISTORY.md#previous-builds-and-why-they-stopped).

## License and AI use

The RTL, software, tests and documentation are licensed under [Apache-2.0](LICENSE). AI assistance was used to develop and revise the RTL, firmware, assembler, testbenches, verification experiments and documentation. The measurements above come from simulations, software checks and physical design reports.
