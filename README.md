# EdgeWeave V3

**Eight programmable pins, one instruction stream.** Give two copies of EdgeWeave different programs and they can talk to each other. One reads an I²C register. The other asks its host what to say. Firmware decides how long to wait and whether to decline a read if the host goes silent.

[Competition write-up](COMPETITION.md) · [Instruction set and pinout](RTL_CHECKPOINT.md) · [Assembler](assemble.py) · [Examples](examples/) · [Verification record](experiments/v3_tx/asic.md) · [V2 archive](https://github.com/shiventaparia/EdgeWeave/tree/archive/v2)

**IHP SG13CMOS5L · 8 × 4 tiles · 12 MHz · 256 × 24-bit program store**

[Verified V3 build on main at 38fbc68](https://github.com/shiventaparia/EdgeWeave/actions/runs/52956755184) · [Tiny Tapeout package](https://github.com/shiventaparia/EdgeWeave/actions/runs/52956755184/artifacts/18330837022) · [Reproduce the TX comparison](experiments/v3_tx/). The root RTL and Tiny Tapeout project build V3 directly. [Five input hashes](asic/v3-inputs.sha256) tie the synthesis files, configuration and datasheet to that run.

## Watch two copies negotiate one byte

The same two programs return `B5` and then `4C` for register `19` without reloading. At sample 3,726 of the second read, the controller releases SCL. The 100-word target keeps it low until sample 3,872. The [captured signals](results/i2c-pair.csv) show which chip is pulling the wire low.

![Timing diagram of two simulated EdgeWeave chips showing the target holding SCL low for 12.17 microseconds](results/i2c-pair.svg)

**Try it with Python 3.10+** using `python i2c_pair.py --inspect` from the repository root. This checks the saved capture and regenerates the chart in memory. With Icarus Verilog installed, `python i2c_pair.py` simulates both chips.

### What if the host never replies?

The controller can time out while the target still holds SCL low. Seven extra instructions let the target decline the read **before acknowledging the read address**. Both options use the same routed V3 design and a private lane 2 → 3 jumper for open-drain data.

| Target firmware | Host sequence after reading the index | If the reply never arrives |
| --- | --- | --- |
| [Original · 100 words](examples/i2c_target.ew) | POP the index, then send TX | After the read ACK, the target can hold SCL until a host STOP or watchdog expiry. |
| [Bounded · 107 words](I2C_PAIR.md#declining-a-read-when-the-host-is-late) | Queue the full TX byte, then POP to commit. Connect RX valid to lane 4 and TX ready to lane 5. | After 256 target clocks the target releases the lines. The controller sees a NACK and issues a bus STOP. |

Run `python i2c_pair.py --inspect-bounded` to audit the [saved bounded capture](results/i2c-pair-bounded.csv) offline, or `python i2c_pair.py --bounded` to simulate the recovery test. It covers a silent host, incomplete TX frames, a missing or premature POP, and replies on the last accepted clock and one clock later. **All seven cases recovered on the first retry without reset or reload.** [Wiring, timing and routed replay](I2C_PAIR.md#check-the-deadline).

## Architecture

```mermaid
flowchart LR
    H["Host · 4-bit handshake"] -->|load| M["256 × 24 latch store"]
    M -->|readback| H
    M --> C["Sequencer · wait, loop, branch"]
    H --> F["TX frame guard"]
    F --> T["TX byte + shifter"]
    T --> D["Drive value + enable masks"]
    C --> D
    D --> P["8 bidirectional pins"]
    P --> S["Two-stage synchronizers"]
    S --> C
    S --> R["Sample history + RX byte"]
    R -->|read and pop| H
    C -->|status and flags| H
```

## Why V3

A host sees TX ready, sends command `6` and starts sending a byte. If HALT wins the race, V2 can interpret the next nibble as a new instruction for the host interface. A high nibble of `9` can start the program again. V3 reserves both payload transfers, even if TX is rejected or interrupted. It acknowledges and discards the rest of the frame without changing the program or consuming pending RX data.

| Same stimulus on both versions | [V2](results/v2.md) | [V3](experiments/v3_tx/asic.md) |
| --- | ---: | ---: |
| Payload values that restarted the program when HALT arrived one tick before TX acknowledgment | 56 of 256 | **0 of 256** |
| Normal SPI readback and transfer test | 22,498 cycles | All 24 output and enable bits matched every cycle |
| Worst extracted hold slack at nominal interconnect | +0.136125 ns | +0.031021 ns |
| Worst extracted setup slack with latch borrowing | 0.000 ns | 0.000 ns |

The [race test](experiments/v3_tx/tb_late.v) resets and reloads the same short image for each byte. Both RTL and the two functional routed netlists gave these counts. This is one deliberately chosen timing boundary, not an estimate of failure frequency. V3 improves recovery and retains the same buffering and clock rate. It has less hold margin.

**Host change.** Send two data nibbles after `6`, including after rejection. Even STOP is data inside that frame. If the transfer count is uncertain, reset with request low and reload. [Host contract and Python adapter](STREAMING.md#host-interface).

## What fits in one image?

| Firmware | Words | Test and observation |
| --- | ---: | --- |
| [I²C register targets](I2C_PAIR.md) | 100 / 107 | Both serve a live host byte. The optional image bounds clock stretching while waiting for the reply. Each passed all 256 register indices in RTL. |
| [Streaming SPI](examples/spi_stream16.ew) | 66 | Two 16-byte full-duplex frames from one load. The host deliberately delays reading a byte for 300 clocks. |
| [SPI peripheral](PERIPHERALS.md) | 61 | Emulates a BME280 ID register. Accepts `D0` and replies `60` at three external clock rates. Rejects a wrong command and times out on a stopped clock. |
| [SPI controller](bus_examples.py) / [sensor ID](peripherals.py) | 55 / 103 | Modes 0–3 with all 256 reply bytes per mode. A separate mode 0 program reads the simulated sensor. |
| [WS2812B pixel](PERIPHERALS.md) | 101 | Sends 24 GRB bits at 800 kbit/s. Checks each pulse width and both 300 µs reset intervals. |
| [UART and SPI together](PARALLEL.md) | 222 | A single output instruction changes UART data and drops SCK at tick 416. Tests 256 replies and 32 prefix faults. |
| [I²C register read](examples/i2c_reg_read.ew) | 202 | Repeated START, clock stretching, three NACK positions and two stuck-clock cases. |
| [UART TX](examples/uart_a6.ew) / [RX](examples/uart_rx.ew) | 23 / 12 | Decodes `A6` at bit centers. Receives all 256 bytes at three bit periods and detects framing faults. |
| [PS/2 receiver](examples/ps2_rx.ew) | 27 | Tracks parity in the instruction address. Tests 256 payloads and all 11 single-bit flips of one frame. |
| [1-Wire controller](ONEWIRE.md) | 81 | Reuses the UART pin in open-drain mode. Tests presence, command writes, 256 reply values and recovery. |

The table combines RTL and routed tests. See the [original routed checks](experiments/v3_tx/asic.md#physical-and-functional-evidence) and the [post-layout I²C replay](I2C_PAIR.md#reproduce-the-simulation).

## The right byte hid a timing bug

Two I²C reads both return `0x4C` and finish on the same cycle. One releases SCL a clock late. A byte decoder misses it. Comparing the pins and output enables finds the first difference at cycle **3,719**.

```text
SCL original  00000111111
SCL shifted   00000011111
                   ^
```

The fault is deliberate. The two correct implementations, a 242-word reference and a 202-word loop, agree for **22,218 cycles** across seven scenarios. [Download the offline trace viewer](https://github.com/shiventaparia/EdgeWeave/raw/refs/heads/main/results/i2c-trace.html) and open the HTML locally, or [recreate it](REPLAY.md).

## Try V3

Run from the repository root with Python 3.10+ and Icarus Verilog (`iverilog` and `vvp`). The Python demo scripts use the standard library. The examples use `python`. Substitute `python3` on Linux or macOS, or `py -3` on Windows if that selects Python 3.10 or newer. Keep both simulator commands on PATH in the same environment. For IHP cell models use the pinned Icarus 13 build.

```sh
python i2c_pair.py --sweep
python i2c_pair.py --bounded --sweep
python i2c_pair.py --emit-bounded > bounded.ew
python experiments/v3_tx/check.py --directed
python stream.py
python peripherals.py
python verify.py --demo --report edgeweave-trace.html
python verify.py --parallel --all-replies
```

The I²C sweeps vary the host delay from 0 to 159 controller clocks. The third command writes the optional assembly to `bounded.ew`. The TX comparison reproduces the V2 restart and checks recovery on V3. `stream.py` checks all 768 program bytes and every bit of two SPI frames. `peripherals.py` exercises the peripheral, pixel and sensor demos. The final two commands build the timing viewer and test two buses sharing one instruction stream.

### Send different data without changing firmware

```sh
python assemble.py examples/spi_stream16.ew --host 0
```

This prints the host nibbles through COMMIT. [The host adapter example](STREAMING.md#host-interface) verifies the image byte by byte with command `8`, then starts each frame with STREAM (`9`). The host watches TX ready and RX valid, supplies the next byte and drains each reply, including the final byte after HALT.

For other lengths, generate a matching image with `python stream.py --emit N` (1–255 bytes). Call `load_verified(io, words, od=0)`, then `exchange(io, payload, timeout=1.0)`. The original `exchange16` checks for exactly 16 bytes. Supply `sleep=time.sleep, poll_interval=0.001` to pace idle polls on slower adapters. [Read the handshake and recovery rules](STREAMING.md#host-interface) before connecting hardware.

* `shiftout` takes bits from TX, MSB first. `toggle` generates clock edges. `publish` hands eight samples to RX. Each direction has one buffered byte in addition to the working registers.
* The mode 0 example clocks at **500 kHz within a byte**. SCK can stay low between bytes while the host catches up. The target must tolerate pauses under chip select.
* A consumed RX byte refreshes the streaming watchdog. Without service the engine releases its pins after 100 ms. Legacy RUN keeps its fixed budget. There is one loop counter.
* Firmware is volatile. Open-drain buses need external pull-ups. [Lab notes](PERIPHERALS.md) cover signal levels, the sensor fixture and the dedicated-bus restriction for the SPI peripheral.

## Verification at 12 MHz

### Firmware and logic

| Check | Result |
| --- | --- |
| [Automated checks](https://github.com/shiventaparia/EdgeWeave/actions/workflows/ci.yml) | 68 Python tests, RTL regression, both 256-index sweeps, template parity, FPGA elaboration and control proofs with a negative control passed. |
| [Original target replay](I2C_PAIR.md#reproduce-the-simulation) | Two copies of the functional netlist matched all **5,114** RTL samples of the delayed read. |
| [Bounded target replay](I2C_PAIR.md#check-the-deadline) | **69,203** matching samples across the delayed read, seven deadline and fault cases and seven retries. Changing the wait by one clock in either direction failed the duration check. |

Each paired replay compares the bus levels, both chips' drive enables and the target mailbox flags. The full register sweeps ran in RTL. The shorter replays used the verified netlist without delay annotation.

### Physical design

The [seven-job Tiny Tapeout run](https://github.com/shiventaparia/EdgeWeave/actions/runs/52956755184) built commit `38fbc68`. Both I²C targets were added afterward as firmware. The RTL, layout inputs and timing constraints are unchanged.

| Check | Verified V3 result |
| --- | --- |
| Extracted timing at 83.33 ns | Worst setup **0.000 ns** with latch borrowing, worst hold **+0.031021 ns**. No positive setup margin demonstrated. |
| Electrical limits | Zero slew, capacitance or fanout violations in fast, typical and slow corners |
| Physical layout | Zero routing errors, antenna violations, critical disconnections, Magic DRC errors or LVS mismatches |
| Tiny Tapeout | 10/10 prechecks, three empty KLayout DRC reports, gate-level reset and reload passed |

The [separate pin replay](https://github.com/shiventaparia/EdgeWeave/actions/runs/52974914160) also passed SPI streaming, readback, peripheral, sensor, pixel, 1-Wire, concurrent UART/SPI and 22,218 cycles of I²C comparison.

[Source and artifact hashes](experiments/v3_tx/asic.md#verified-main-build) · [Test methodology](VERIFICATION_PLAN.md) · [Formal checks](STREAMING.md#formal-checks) · [Build history](BUILD_HISTORY.md)

## Build and inspect

The [Tiny Tapeout project](info.yaml) is at the repository root with [synthesis sources](src/), [cocotb smoke test](test/), and [datasheet](docs/info.md). [rtl/](rtl/) contains the editable behavioral and conditional IHP source. The generated `src/` selects the IHP implementation for Tiny Tapeout synthesis. Its `config.json` pins all 11,900 placement sites, including 384 reset ties and 184 control cells. Keep both trees synchronized and avoid hand-editing generated files. The [workflow](.github/workflows/edgeweave-ihp.yml) checks the generated files against the pinned IHP template before building the layout.

```sh
git clone https://github.com/TinyTapeout/ttihp-verilog-template ../ew-template
git -C ../ew-template checkout 3b87b05b738e62103995470f655c4d218d6407fb
python asic/sync.py ../ew-template
```

Edit the datasheet directly. Use `--write` to regenerate the other eight template files after changes. Run `python verify.py` for the broader RTL regression and `python prove.py --mutation` with Yosys for control proofs and a negative control.

[Fast checks](.github/workflows/ci.yml) run unit tests, template parity, FPGA elaboration, RTL simulation and formal proofs with a negative control on pushes and pull requests. The [physical workflow](.github/workflows/edgeweave-ihp.yml) runs for matching changes on `main` or by manual dispatch on `main`. A passing software check provides no new layout evidence.

[Replay instructions](REPLAY.md) · [Follow-up experiments](docs/v3_roadmap.md)

## Submission scope

The [Jane Street competition](https://blog.janestreet.com/protocol-emulator-asic-competition/) entry includes the [architecture and ISA](RTL_CHECKPOINT.md), [host tools](stream_host.py), [firmware](examples/), [verification plan](VERIFICATION_PLAN.md) and [gate and layout evidence](experiments/v3_tx/asic.md). Reset or deselection requires a reload. Open-drain buses need external pull-ups. Results come from simulation, proofs and layout tools. No board or silicon measurement is claimed.

## License and tools

[Apache-2.0](LICENSE). AI assistance was used for RTL, the assembler, firmware, testbenches, verification scripts, physical-design diagnostics and documentation. The [Jane Street competition write-up](COMPETITION.md) explains the design choices, failures and limits of the evidence.
