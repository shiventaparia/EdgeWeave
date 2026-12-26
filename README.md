# EdgeWeave

**Streaming v2 experiment** · [16-byte SPI test, host API and January 4 cutoff](STREAMING.md).
Run `python stream.py` to check two different payloads with one firmware load.
The new RTL requires a new layout. **Build 15 remains the fallback.**

One eight-pin engine changes protocols by loading firmware. The same Build 15
layout can play either side of an SPI sensor ID exchange.

```text
 Host ── nibble + request ──► loader ──► 256 × 24 program memory
   ▲                                           │
   │                                    sequencer + timer
   │                                      │           ▲
   └── ack, status, last 8 bits ◄── sampler│           │
                                      ▲   ▼           │
                                    8 lanes with synchronized inputs
```

| Firmware | Words | Evidence from RTL simulation |
| --- | ---: | --- |
| [UART TX](examples/uart_a6.ew) / [RX](examples/uart_rx.ew) | 23 / 12 | TX `A6` decoded at bit centers. RX checked all 256 bytes at three bit periods, plus a false start and a bad stop. |
| [SPI controller](bus_examples.py) | 55 | Modes 0–3. In each mode the controller sends `D6` and accepts all 256 return bytes at 12 clocks per half-period. |
| [I²C register read](examples/i2c_reg_read.ew) | 202 | Register `19` at address `52` (hex), repeated START, replies `B3` and `4C`, target NACKs, stretching and stuck SCL. |
| [PS/2 receive](examples/ps2_rx.ew) | 27 | All 256 payloads on a device-supplied clock. Rejects all 11 single-bit flips in one test frame and times out on incomplete frames. |
| [1-Wire master](examples/onewire_read.ew) | 81 | Reloaded on the same wrapper after UART TX. Reset, presence, command writes and first scratchpad-byte reads across all 256 reply values. |

| [SPI peripheral](PERIPHERALS.md) | 61 | D0 → 60, three clock rates, incorrect command and timeout |
| [WS2812B pixel](PERIPHERALS.md) | 101 | 24 pulse widths and two 300 µs resets |
| [BME280 controller](PERIPHERALS.md) | 103 | Mode 0 ID read, simulated sensor |
| [UART + SPI](PARALLEL.md) | 222 | Simultaneous transmission and exchange |

## The right byte hid a timing bug

Both I²C programs report success and return 0x4C. One releases SCL a tick
late. Comparing the pins finds the first difference at cycle **3,719**.

```sh
python verify.py --demo --report edgeweave-trace.html
python peripherals.py
python verify.py --parallel
```

Use Python 3.10+ and Icarus Verilog. [Replay guide](REPLAY.md) ·
[FPGA sensor and LED lab](PERIPHERALS.md) · [Instruction set](RTL_CHECKPOINT.md)
· [Competition write-up](COMPETITION.md) · [Build history](BUILD_HISTORY.md)

## Submission and limits

[Build 15](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782)
used [79fbef5](https://github.com/shiventaparia/EdgeWeave/commit/79fbef546788a34598612b1a79b68fc13a7677db).
Keep that exact artifact for submission. The 8×4 layout met 12 MHz with zero
worst setup slack. The [Build 15 pin tests](results/build15.txt) used its functional
gate model. There are no physical board measurements for these demos.
On Build 15, firmware fixes transmitted data at load time. Only the last eight samples
survive and runs have a 100 ms watchdog and one loop counter.

[info.yaml](info.yaml), src/, test/ and docs/ are checked in. Run
`python asic/sync.py ../ttihp-verilog-template` against template commit
`3b87b05b738e62103995470f655c4d218d6407fb`. Edit rtl/ first and use
`--write` to regenerate. The project workflow checks for drift.

## License and AI use

The RTL, software, tests and documentation are licensed under [Apache-2.0](LICENSE). AI assistance was used to develop and revise the RTL, firmware, assembler, testbenches, verification experiments and documentation. The measurements above come from simulations, software checks and physical design reports.
