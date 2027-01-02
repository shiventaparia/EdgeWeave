# EdgeWeave | When the right byte arrives on the wrong clock

[Jane Street Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/) · [V3 verification](experiments/v3_tx/asic.md) · [Reproduce](REPLAY.md)

Two I²C programs read the same register, return `0x4C`, and finish on the same cycle. One releases SCL one clock late. A byte decoder misses it; comparing pins and output enables catches it at cycle **3,719**.

EdgeWeave executes a 256 × 24-bit instruction stream at 12 MHz over eight bidirectional pins. Because firmware decides every drive, release, wait, and sample edge, timing itself is observable behavior.

## Two EdgeWeave chips talking I²C

After layout, we wired two copies of the same routed V3 wrapper together on drifting clocks (`83.334 ns` vs `83.500 ns`, zero shared internal state). One runs the 202-word controller; the other runs a 100-word [live register target](examples/i2c_target.ew) that publishes the requested index to its host and returns `B5`, then `4C`, without reloading.

![Controller releases SCL before the target, stretching the low phase by 146 clocks](results/i2c-pair.svg)

Pulling SCL low and stalling `shiftout` turns an empty mailbox into clock stretching (146 clocks / 12.17 µs). Because `shiftout` drives push-pull levels, a private lane 2 → 3 jumper converts each bit into an open-drain pull-down or release. **Limit:** if the target host disappears after POP, the controller times out while the target keeps holding SCL until explicit STOP or watchdog expiry.

A [107-word bounded variant](I2C_PAIR.md#declining-a-read-when-the-host-is-late) moves the wait **before** the read ACK and feeds mailbox flags back onto lanes 4–5 so the host must queue the full reply before POP (because `TX_READY` falls on the header alone). Our initial **224-clock** deadline rejected a valid late reply; tuning it to **256 target clocks** passed the last accepted clock, cleanly declined one clock later (NACK + STOP), and recovered on all seven fault/retry pairs (**69,203** routed samples; original demo: **5,114** samples). Both variants require extra jumper wires, a dedicated single-byte bus, and ordered host commands.

## Compact programs with identical pin timing

Replacing eight unrolled bit reads in `i2c_reg_read.ew` (242 words) with `COUNT` + `LOOP` (202 words) freed 40 words and saved 280 host handshakes. Because loop overhead consumes one clock per iteration, the low delay dropped from 64 to 63. Both programs agreed for **22,218 cycles** across normal reads, stretching, three NACK stages, and two stuck-clock timeouts. A deliberate 1-tick shift from high to low passed the byte decoder and tripped the pin comparator at cycle **3,719**:

```text
SCL original  00000111111
SCL shifted   00000011111
                   ^
```

## Protocols without changing silicon

| Protocol | Words | Key idea & verification |
| --- | ---: | --- |
| UART TX / RX | 23 / 12 | Mid-bit sampling; 256 bytes × 3 bit periods, bad stop & false start rejected |
| SPI controller | 55 | Modes 0–3, 256 replies each; 103-word BME280 ID reader |
| Streaming SPI | 66 | Byte-oriented `shiftout` / `publish` / `toggle`; two 16-byte frames, 300-clock stall |
| SPI peripheral (fixed / live) | 61 / 18 | Fixed `D0 → 60` emulator; live reply sweeps 1.2 MHz pre-queued, 461.5 kHz continuous live (fails at 500 kHz), 500 kHz paused |
| WS2812B pixel | 101 | 24 GRB bits at 800 kbit/s + two 300 µs resets |
| PS/2 RX | 27 | Instruction address encodes odd parity without consuming sample storage; 256 bytes + 11 single-bit flips |
| 1-Wire controller | 81 | Reloaded on same pin without reset; 256 replies + missing/stuck faults + 2 timing mutations caught |
| Concurrent UART + SPI | 222 | Single masked `drive` updates both buses at tick 416; 256 replies + 32 prefix faults |

PS/2 keeps odd parity in the instruction address so all 8 data bits remain in the single rolling sample byte. Odd parity still misses even numbers of flips. 1-Wire initially mistook its own reset pulse for presence before adding an 8-clock synchronizer settle delay; the testbench rejects both that bug and an early sample. Concurrent UART + SPI requires a cooperative peripheral and terminates both transfers on a prefix fault.

## Bugs caught and fixed

- **Late TX command injection (V2 → V3):** With `DELAY 2, HALT`, sending `6 9 5` one tick before acknowledgment restarted V2 on **56 of 256** payload bytes (32 on the first nibble, 24 on the second). V3's 2-bit `tx_tail` counter reserves both payload transfers across termination: **0 of 256** restarts, **22,498** matching active cycles. **Costs:** host must always finish both nibbles after any `6` (or reset/reload), and fast-corner hold slack dropped from **+136 ps** to **+31 ps**.
- **Lost acknowledgment during SPI.** The host used to send STOP even when it could not tell whether the chip had seen STREAM or POP. The adapter now holds the pins stable until reset. [Replay the failure and recovery](STREAMING.md#replay-the-tiny-tapeout-host) in 36,964 simulated clocks on RTL, IHP latches or the archived routed netlist. Corrupting just one expected ACK trips the checker at cycle 25.
- **Fetch-address X propagation (build #12):** First word stored cleanly, yet two PC bits stayed unknown and reset/reload failed at 9,450 ns. Dedicated muxes now force synchronous zero at all nine PC inputs.
- **Post-CTS hold blow-up (build #13):** Spent 17,620 s in post-CTS timing optimization and timed out during DRC. Explicitly instantiating the 384 recurring feedback delay cells cut optimization to ~690 s.
- **Overloaded long nets (build #14 → #15):** 24 nets exceeded electrical limits; a 300 µm post-GRT repair cap inserted 1,454 buffers (+2.40% cell area, hold dropped +0.1280 → +0.0636 ns) and drove violations to zero.
- **Diode-induced fanout 9 & Metal2 antenna (V2):** Grouping eight sinks around `_4119_` and offsetting bank 14 lane 2 mux by 8 µm closed electrical checks with fanout limit 8.
- **Watchdog & wrap safety:** Legacy RUN uses a 1,200,000-cycle budget (100 ms at 12 MHz); STREAM renews only on valid `POP`. Yosys temporal induction checks arbitrary fetched instructions; removing the open-drain guard produces a counterexample. A SAT miter checks store logic and PC next-state.

## Evidence & limits

[V3 main run `52956755184`](https://github.com/shiventaparia/EdgeWeave/actions/runs/52956755184) (`38fbc68`) passed all seven Tiny Tapeout jobs on 8 × 4 IHP SG13CMOS5L: 10/10 prechecks, 0 route/Magic/KLayout DRC, 0 antenna, 0 LVS, 0 fanout/cap/slew violations across fast/typ/slow corners, and 11,900 verified placement sites. Pin replay [`52974914160`](https://github.com/shiventaparia/EdgeWeave/actions/runs/52974914160) passed streaming, readback, peripherals, 1-Wire, concurrent UART/SPI, and 22,218 I²C cycles.

Extracted timing (83.33 ns, 0.25 ns uncertainty, nominal interconnect): worst setup **0.0000 ns** (latch borrowing; **no positive setup margin demonstrated**), worst hold **+0.031021 ns**. All routed simulations use **zero-delay functional models (no SDF)**. **No physical PYNQ-Z2, sensor or silicon measurements are available.** Firmware is volatile, open-drain buses need pull-ups, and one instruction stream shares its timing budget across all eight lanes.

## Tools and AI disclosure

AI assistance (including Codex and Antigravity) was used to develop and revise RTL, firmware, assembler, host adapters, testbenches, formal/differential checks, physical-design diagnostics, and documentation. All failures, negative controls, and evidence limits remain documented in [BUILD_HISTORY.md](BUILD_HISTORY.md), [VERIFICATION_PLAN.md](VERIFICATION_PLAN.md), and [docs/isa_diff.md](docs/isa_diff.md). Licensed under [Apache-2.0](LICENSE).
