# EdgeWeave checkpoint 05 | December 13, 2026

> Historical reference. For the current public 8x4 build at 12 MHz, see the [build history](../../BUILD_HISTORY.md) and [IHP store](../../asic/STORE.md). Earlier timing targets, runner plans and outstanding tasks describe that checkpoint.

> Historical results for [`8cbfd78`](https://github.com/shiventaparia/EdgeWeave/tree/8cbfd78b4940c83d7d6e4bd6a55b71e523010548). The [current regression](../../VERIFICATION_PLAN.md) adds UART RX, all four SPI modes, PS/2 RX and a smaller I²C program.

## Verified
- A single generic 256-word × 24-bit RTL image runs the UART TX and SPI examples and a 242-word I²C example. The latter writes register index 0x19 at 7-bit address 0x52 (address byte A4), issues a repeated START and read address A5, receives B3 or 4C from the testbench, then generates a final master NACK and STOP.
- Independent pin-level monitor checks serialized bytes, START and repeated START, ACK slots, read data, final master NACK, STOP, and that the controller never drives an open-drain pin high. Every target NACK stage and both initial-bus and mid-read stuck SCL are tested; a finite stretch is injected during the read phase. A timeout releases controller pins but cannot guarantee a bus STOP while the target holds SCL low.
- No UART/SPI/I²C-specific RTL added. New generic branches select a live synchronized pin or the saved SAMPLE bit; 8-bit targets reach word 255. HALT distinguishes normal completion from a software error; I²C uses it after STOP to report a target NACK. Loader overflow, fall-through at full depth and an invalid branch fail safely in simulation.
- Regression: 17 Python tests, 22 self-checking RTL cases and a separate stubbed FPGA-wrapper regression. The original logs are local to the archived package.
- Local Yosys 0.23 plus Berkeley ABC CMOS5L typical 1.20 V / 25 °C mapping: 24,965 cells, 503,396.6238 µm² summed standard-cell area (0.503 mm²), 0 structural check problems. Checkpoint 04 (64 words) was 6,903 cells and 0.139 mm², so the mostly flip-flop/mux increase is ~3.6×. This is not an 8×4 fit result: placement, routing, timing, pin/clock/power overhead and precheck are separate. Exact Liberty digest is in [ASIC_AND_BUSES.md](ASIC_AND_BUSES.md).

## Reproduce
```sh
sh sim/run.sh
LIBERTY=/absolute/path/to/sg13cmos5l_stdcell_typ_1p20V_25C.lib sh asic/synth_map.sh
```
The Python model is not cycle-accurate RTL. The I²C example is a single-controller fixed-address/index, single-byte read, not a general multi-byte, multi-controller or electrical-compliance claim. No UART receiver or other SPI modes are claimed.

## Next proof
- Run the official 8×4 Tiny Tapeout layout, precheck and gate-level checks on the same revision. Begin privately; do not publish, upload or pay without approval. If area or clock is marginal, improve program density (for example, generic call/return or a programmable data-shift loop) or evaluate an approved SRAM implementation; compare measured results at the same clock, not just program length.
- Freeze the engine and retain bitstream/ISA hashes before writing a fourth program. The existing independent 1-Wire scoreboard is not an RTL or hardware result.
- No Vivado implementation, actual board run, official precheck, gate-level signoff or silicon evidence. AI assisted source, tests, and docs; separately record Shiven’s verified contributions and measurements.

## Local physical-flow attempts
The pinned support tool generated a merged 8×4 config (1724.16 × 710.64 µm outline, Metal4 cap, 20 ns target). The exact LibreLane 3.1.0rc1 Linux AppImage failed to resolve its /nix/store entrypoint here. The Python native path started with the official merged config, then timed out fetching its pinned PDK e73adb4045731ddec21634146d536380057f6a26; it did not reach placement. The standard, manual, no-Pages private Actions route is prepared in [PRIVATE_FLOW.md](PRIVATE_FLOW.md) and needs approval for uploading. No account quota has been verified and no workflow has been launched.
