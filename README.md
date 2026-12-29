# EdgeWeave V2

**One program controls eight bidirectional pins, one clock at a time.** Load new firmware to talk to an SPI sensor, then reload the same chip to play the sensor. V2 can also exchange two different 16-byte frames without reloading the program.

[Competition write-up](COMPETITION.md) · [Instruction set and pinout](RTL_CHECKPOINT.md) · [Verification evidence](results/v2.md) · [Tiny Tapeout workflow](https://github.com/shiventaparia/EdgeWeave/actions/workflows/edgeweave-ihp.yml?query=branch%3Amain)

**IHP 130 nm CMOS5L · 8 × 4 tiles · 12 MHz · 256 × 24-bit program store**

[Seven checks passed on promoted V2](https://github.com/shiventaparia/EdgeWeave/actions/runs/52125143560), including the routed netlist and all ten Tiny Tapeout prechecks. Results are from simulation and layout tools. No physical board or silicon measurements are claimed.

```mermaid
flowchart LR
    H["Host · 4-bit handshake"] -->|load| M["256 × 24 latch store"]
    M -->|readback| H
    M --> C["Sequencer · wait, loop, branch"]
    H --> T["TX byte + shifter"]
    T --> D["Drive value + enable masks"]
    C --> D
    D --> P["8 bidirectional pins"]
    P --> S["Two-stage synchronizers"]
    S --> C
    S --> R["Sample history + RX byte"]
    R -->|read and pop| H
    C -->|status and flags| H
```

## What fits in one image?

| Firmware | Words | Test and observation |
| --- | ---: | --- |
| [Streaming SPI](examples/spi_stream16.ew) | 66 | Two 16-byte full-duplex frames from one load. The host deliberately delays reading a byte for 300 clocks. |
| [SPI peripheral](PERIPHERALS.md) | 61 | Emulates a BME280 ID register. Accepts `D0` and replies `60` at three external clock rates. Rejects a wrong command and times out on a stopped clock. |
| [SPI controller](bus_examples.py) / [sensor ID](peripherals.py) | 55 / 103 | Modes 0–3 with all 256 reply bytes per mode. A separate mode 0 program reads the simulated sensor. |
| [WS2812B pixel](PERIPHERALS.md) | 101 | Sends 24 GRB bits at 800 kbit/s. Checks each pulse width and both 300 µs reset intervals. |
| [UART and SPI together](PARALLEL.md) | 222 | A single output instruction changes UART data and drops SCK at tick 416. Tests 256 replies and 32 prefix faults. |
| [I²C register read](examples/i2c_reg_read.ew) | 202 | Repeated START, clock stretching, three NACK positions and two stuck-clock cases. |
| [UART TX](examples/uart_a6.ew) / [RX](examples/uart_rx.ew) | 23 / 12 | Decodes `A6` at bit centers. Receives all 256 bytes at three bit periods and detects framing faults. |
| [PS/2 receiver](examples/ps2_rx.ew) | 27 | Tracks parity in the instruction address. Tests 256 payloads and all 11 single-bit flips of one frame. |
| [1-Wire controller](ONEWIRE.md) | 81 | Reuses the UART pin in open-drain mode. Tests presence, command writes, 256 reply values and recovery. |

The table combines RTL and routed tests. [See which programs ran on the routed netlist](results/v2.md#what-ran-where).

## The right byte hid a timing bug

Two I²C reads both return `0x4C` and finish on the same cycle. One releases SCL a clock late. A byte decoder misses it. Comparing the pins and output enables finds the first difference at cycle **3,719**.

```text
SCL original  00000111111
SCL shifted   00000011111
                   ^
```

The fault is deliberate. The two correct implementations, a 242-word reference and a 202-word loop, agree for **22,218 cycles** across seven scenarios. [Download the offline trace viewer](https://github.com/shiventaparia/EdgeWeave/raw/refs/heads/main/results/i2c-trace.html) and open the HTML locally, or [recreate it](REPLAY.md).

## Try V2

Run from the repository root with Python 3.10+ and Icarus Verilog (`iverilog` and `vvp`). The Python demo scripts use the standard library. The examples use `python`. Substitute `python3` on Linux or macOS, or `py -3` on Windows if that selects Python 3.10 or newer. Keep both simulator commands on PATH in the same environment. For IHP cell models use the pinned Icarus 13 build.

```sh
python stream.py
python peripherals.py
python verify.py --demo --report edgeweave-trace.html
python verify.py --parallel --all-replies
```

The first command checks all 768 program bytes, then compares every transmitted bit and received byte for two SPI frames. The second runs the peripheral, pixel and sensor demos. The third builds the timing viewer. The fourth tests two buses sharing one instruction stream.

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

| Check | Verified V2 result |
| --- | --- |
| Extracted timing at 83.33 ns | Worst setup **0.000 ns** with latch borrowing, worst hold **+0.136 ns**. No positive setup margin demonstrated. |
| Electrical limits | Zero slew, capacitance or fanout violations in fast, typical and slow corners |
| Physical layout | Zero routing errors, antenna violations, critical disconnections, Magic DRC errors or LVS mismatches |
| Tiny Tapeout | 10/10 prechecks, three empty KLayout DRC reports, gate-level reset and reload passed |
| Functional routed simulation | SPI streaming, readback, sensor and pixel demos, address coverage and cycle-by-cycle I²C comparison passed without delay annotation |

[Source and artifact hashes](results/v2.md) · [Test methodology](VERIFICATION_PLAN.md) · [Formal checks](STREAMING.md#formal-checks) · [Build history](BUILD_HISTORY.md)

## Build and inspect

The [Tiny Tapeout project](info.yaml) is at the repository root with [synthesis sources](src/), [cocotb smoke test](test/), and [datasheet](docs/info.md). [rtl/](rtl/) contains the editable behavioral and conditional IHP source. The generated `src/` selects the IHP implementation for Tiny Tapeout synthesis. Its approximately 1.02 MB `config.json` includes all 11,893 named placements. Keep both trees synchronized and avoid hand-editing generated files. The [workflow](.github/workflows/edgeweave-ihp.yml) checks the generated files against the pinned IHP template before building the layout.

```sh
git clone https://github.com/TinyTapeout/ttihp-verilog-template ../ew-template
git -C ../ew-template checkout 3b87b05b738e62103995470f655c4d218d6407fb
python asic/sync.py ../ew-template
```

Edit the datasheet directly. Use `--write` to regenerate the other eight template files after changes. Run `python verify.py` for the broader RTL regression and `python prove.py --mutation` with Yosys for control proofs and a negative control.

[Fast checks](.github/workflows/ci.yml) run unit tests, template parity, FPGA elaboration, RTL simulation and formal proofs with a negative control on pushes and pull requests. The [physical workflow](.github/workflows/edgeweave-ihp.yml) runs on hardware and layout inputs pushed to `main` or by manual dispatch. A passing software check provides no new layout evidence.

[Replay instructions](REPLAY.md) · [V3 proposals and hardware evidence plan](docs/v3_roadmap.md)

## License and tools

[Apache-2.0](LICENSE). AI assistance was used for RTL, the assembler, firmware, testbenches, verification scripts, physical-design diagnostics and documentation. The [Jane Street competition write-up](COMPETITION.md) explains the design choices, failures and limits of the evidence.
