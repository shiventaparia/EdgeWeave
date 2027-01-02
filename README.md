# EdgeWeave V3

**Eight programmable bidirectional pins, one instruction stream.** Load new firmware over a 4-bit host handshake to switch between UART, SPI, I²C, PS/2, 1-Wire, and WS2812B — or run two copies of the chip back-to-back as an I²C controller and live register target.

[Competition write-up](COMPETITION.md) · [ISA & pinout](RTL_CHECKPOINT.md) · [Streaming](STREAMING.md) · [Verification](VERIFICATION_PLAN.md) · [V3 ASIC record](experiments/v3_tx/asic.md) · [V2 archive](https://github.com/shiventaparia/EdgeWeave/tree/archive/v2)

**IHP SG13CMOS5L · 8 × 4 tiles · 12 MHz · 256 × 24-bit latch store** · [Verified V3 build (`38fbc68`)](https://github.com/shiventaparia/EdgeWeave/actions/runs/52956755184) · [Input hashes](asic/v3-inputs.sha256)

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

V3 adds a 2-bit `tx_tail` frame guard over V2: when `HALT` beats a command-`6` TX header, payload nibbles are discarded instead of executed as commands (**0/256** accidental restarts vs **56/256** on V2; **22,498** matching active cycles). See [experiments/v3_tx/](experiments/v3_tx/README.md).

## Protocols demonstrated

| Firmware | Words | Summary |
| --- | ---: | --- |
| [I²C register targets](I2C_PAIR.md) | 100 / 107 | Two routed V3 copies talk I²C with live host replies (`B5`, `4C`). Optional 107-word target bounds stretching to 256 clocks (69,203 routed samples). |
| [Streaming SPI](examples/spi_stream16.ew) | 66 | Two 16-byte full-duplex mode-0 frames from one load, with 300-clock host stall. |
| [SPI peripheral (fixed / live)](examples/spi_target_live.ew) | 61 / 18 | Fixed `D0 → 60` emulator ([PERIPHERALS.md](PERIPHERALS.md)), plus live host-supplied reply ([spi_target_live.py](spi_target_live.py): 1.2 MHz pre-queued, 461.5 kHz continuous live, 500 kHz paused). |
| [SPI controller](bus_examples.py) / [sensor ID](peripherals.py) | 55 / 103 | Modes 0–3 (256 replies each) and 16-clock BME280 ID read. |
| [WS2812B pixel](PERIPHERALS.md) | 101 | 24 GRB bits at 800 kbit/s with both 300 µs reset intervals. |
| [UART + SPI concurrent](PARALLEL.md) | 222 | Single stream merges UART TX and mode-0 SPI (256 replies, 32 prefix faults). |
| [I²C register read](examples/i2c_reg_read.ew) | 202 | Repeated START, stretching, NACKs, stuck-clock timeouts; matches 242-word reference for 22,218 cycles and catches 1-clock shift at cycle 3,719 ([offline viewer](https://github.com/shiventaparia/EdgeWeave/raw/refs/heads/main/results/i2c-trace.html)). |
| [UART TX / RX](examples/uart_rx.ew) · [PS/2 RX](examples/ps2_rx.ew) | 23 / 12 · 27 | 256 payloads, framing/parity/stuck-clock faults, reload without reset. |
| [1-Wire controller](ONEWIRE.md) | 81 | Open-drain reset, presence, `CC BE` write, 256 reply bytes and recovery. |

## Two copies of V3 talking I²C

One copy runs the 202-word controller; the other runs a live register target (drifting clocks, zero shared internal signals). At sample 3,726 the controller releases SCL while the target stretches it 146 clocks (12.17 µs at 12 MHz) waiting for its host reply (`4C`). The [bounded 107-word variant](I2C_PAIR.md#declining-a-read-when-the-host-is-late) waits before acknowledging the read. If its host goes silent, the target releases both lines for a NACK and the controller sends STOP.

![Timing diagram of two simulated EdgeWeave chips showing the target holding SCL low for 12.17 microseconds](results/i2c-pair.svg)

## Reproduce the demos

Requires Python 3.10+ and Icarus Verilog (`iverilog`, `vvp`) on `PATH` (use `python3` on Linux/macOS or `py -3` on Windows).

```sh
python i2c_pair.py --inspect           # Offline audit (no simulator needed)
python i2c_pair.py --inspect-bounded   # Offline audit of all 15 bounded transactions
python tt_replay.py --inject-fault     # 16-byte SPI demo, lost ACK, recovery and fault detection
python verify.py                       # Unit tests + RTL regression + timing mutation
python diff_test.py --seed 1 --seeds 5 --trials 25 --inject-fault
python spi_target_live.py              # External SCK rate sweep for live SPI target
python i2c_pair.py --sweep             # 256-index two-chip I²C sweep
python i2c_pair.py --bounded --sweep   # 256-index bounded target sweep
```

The [Tiny Tapeout board demo](examples/tt_demo_spi16.py) sends two 16-byte SPI frames from one load. [Replay the host](STREAMING.md#replay-the-tiny-tapeout-host) to see a lost acknowledgment, reset and successful third frame. Both [CPython](stream_host.py) and [MicroPython](tt_host.py) helpers avoid sending STOP when a transfer is unconfirmed.

Model/RTL/doc clarifications are tracked in [docs/isa_diff.md](docs/isa_diff.md). Full replay commands live in [REPLAY.md](REPLAY.md), [STREAMING.md](STREAMING.md), and [fpga/LAB.md](fpga/LAB.md).

## Verification summary & limits

| Layer | Verified V3 result |
| --- | --- |
| Automated CI ([ci.yml](.github/workflows/ci.yml)) | Unit tests, RTL suite, differential ISA fuzzing, live SPI sweep, both 256-index I²C sweeps, template parity, FPGA elaboration, and Yosys induction + negative control. |
| Physical layout ([run `52956755184`](https://github.com/shiventaparia/EdgeWeave/actions/runs/52956755184)) | 8 × 4 CMOS5L, 10/10 prechecks, 0 route/Magic/KLayout DRC, 0 antenna, 0 LVS, 0 slew/cap/fanout violations across 3 corners, 11,900 checked placement sites. |
| Extracted timing (83.33 ns, nominal RC) | Worst setup **0.000 ns** (latch borrowing; no positive setup headroom), worst hold **+0.031021 ns** (down from +0.136125 ns on V2). |
| Routed gate replay ([run `52974914160`](https://github.com/shiventaparia/EdgeWeave/actions/runs/52974914160)) | Streaming SPI, readback, peripherals, 1-Wire, UART/SPI and 22,218 I²C cycles. |
| Separate replays of the archived functional netlist | [Two-chip I²C](I2C_PAIR.md) matched 5,114 and 69,203 samples. [Python SPI host](STREAMING.md#replay-the-tiny-tapeout-host) matched 36,964 cycles, including ACK loss and recovery. |

**Limits:** All results are from simulation, formal proofs, and layout tools. **No physical FPGA, sensor or silicon measurements are available.** Zero-delay gate simulation uses no SDF; STA uses nominal interconnect only. Firmware is volatile across reset/power loss, open-drain lanes need external pull-ups, and there is no nested hardware loop stack.

## Project layout & license

Tiny Tapeout files sit at the root (`info.yaml`, `src/`, `test/`, `docs/info.md`). Edit `rtl/` first and sync against the pinned template (`3b87b05`) with `python asic/sync.py ../ew-template`. See [BUILD_HISTORY.md](BUILD_HISTORY.md) and [docs/v3_roadmap.md](docs/v3_roadmap.md). AI assistance disclosure is in [COMPETITION.md](COMPETITION.md#tools-and-ai-disclosure). Licensed under [Apache-2.0](LICENSE).
