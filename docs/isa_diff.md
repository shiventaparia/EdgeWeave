# ISA Reference Model, Differential Testing & Doc Disagreements

`isa_model.py` provides a cycle-accurate reference model of EdgeWeave V3 (`ADDR_BITS == 8`), separate from the early tuple-based sketch in `model.py`. `diff_test.py` and `sim/tb_diff.v` drive seeded random programs, pin inputs, and host handshakes (including late command-`6` frames, watchdog expiry/refresh, resets, and out-of-range branches) and compare `h_ack`, `busy`, `status[3:0]`, `pad_out[7:0]`, `pad_oe[7:0]`, and `samples[9:0]` on every rising clock edge.

## Reproduce

```sh
python3 -B diff_test.py --seed 1 --seeds 5 --trials 25 --inject-fault
```

Local WSL run (Icarus Verilog 11.0, `WATCHDOG=48`):
- Seeds `1..5`: **78,047 cycles** matched `rtl/edgeweave.v` identically.
- Opcodes `0x0`–`0xF` all executed and counted; statuses `0`–`8` all covered and counted.
- Negative controls caught both injected faults: `drop_od_guard` (seed 1, cycle 6517) and `drop_tx_guard` (seed 1, cycle 610).

## Model / RTL / Documentation Disagreements and Clarifications

Every item below came from auditing `RTL_CHECKPOINT.md`, `STREAMING.md`, `docs/info.md`, and `experiments/v3_tx/README.md` against `rtl/edgeweave.v` (frozen; no RTL edits made).

| # | Topic | What the docs say | What `rtl/edgeweave.v` actually does | Severity |
| ---: | --- | --- | --- | --- |
| 1 | Unused opcode bits | "Unused bits are emitted as zero." | Silently ignored on `halt` (`[19:1]`), `drive`/`delay` (`[19:16]`), `sample`/`shiftout`/`toggle` (`[16:0]`), `count`/`loop`/`jmp` (`[19:8]`), `jpin` (`[15:9]`), `jsample` (`[19:17],[15:9]`), `publish` (`[19:0]`). | Low (doc clarification) |
| 2 | Watchdog cycle count | "1,200,000-cycle budget" | `budget` loads `WATCHDOG`, executes `WATCHDOG` busy cycles (`W..1`), and halts with status `4` on cycle `WATCHDOG + 1` when `budget == 0`. | Low (off-by-one clarification) |
| 3 | `BEGIN` (`0`) vs TX/read state | `od` persists across loads; `STREAMING.md` notes TX state can survive `BEGIN`. | `BEGIN` clears `rx_valid`, `streaming`, `length`, `committed`, `status`, sets `loading=1`; leaves `tx_valid`, `bits_left`, `tx_shift`, `rx_byte`, `read_part`, `pc`, `od` until `COMMIT`/`RUN`/`STREAM`. | Low (safe via `RUN`/`STREAM`/`COMMIT`) |
| 4 | `LOAD_OD` (`4`) after `COMMIT` | [Loader](../RTL_CHECKPOINT.md#loading-and-reading) now invalidates the old image with `BEGIN` before changing `od`. | Accepted in **any** idle state without invalidating `committed` or clearing sticky status. | Medium (roadmap item — see `docs/roadmap_checks.md`) |
| 5 | Invalid commands while `busy` | Idle errors report status `6`. | While `busy`, commands other than `5`, `6`, and valid `7` (in `STREAM`) are ACKed and silently ignored with `status == 0`. | Low (design trade-off; no sticky host-error bit) |
| 6 | `POP` (`7`) at watchdog expiry | `STOP` has priority over watchdog and execution. | `pop` clears `rx_valid` even on the cycle `budget == 0` halts the engine. `POP` and `STOP` require distinct command nibbles and cannot coincide. | Low (edge case to document) |
| 7 | `STOP` (`5`) while already idle | Listed as "Abort and release pins." | Also sets `status <= 7` when already idle (`!busy`), outside `LOAD_TX` / `tx_tail`. | Low (doc clarification) |
| 8 | `count 0` before `loop` | "If count exceeds one, decrement and branch... Otherwise clear and advance." | Matches docs: both `count 0` and `count 1` execute the loop body once (not zero times). | Low (surprising if skimmed) |
| 9 | Command `6` wording | `RTL_CHECKPOINT.md`: "Once the decoder sees command 6, it reserves two transfers." | Only arms `tx_tail <= 2` when `parser == IDLE` (`6` inside `LOAD_WORD`/`LOAD_OD`/`LOAD_TX` is treated as data). Clarified in `experiments/v3_tx/README.md`. | Low (doc wording) |
| 10 | `SHIFTOUT` vs `TOGGLE` on open-drain pins | Both documented accurately. | Asymmetric policy: `SHIFTOUT` halts (status `3`) only when `od[pin] && tx_bit == 1`; `TOGGLE` halts on any masked pin unconditionally. | Info (intentional asymmetry) |
| 11 | `TOGGLE` initial polarity | "Enable and invert push-pull pin." | Inverts `pad_out[pin]` (not `pad_in[pin]`). After `RUN`/`STREAM` zeroes `pad_out`, the first `TOGGLE` on an unused pin drives `1`. | Low (doc clarification) |
| 12 | `READBACK` (`8`) and `history` | `history` holds samples and readback bytes. | `cmd 8` overwrites `history` (safe because readback happens before `RUN`/`STREAM`). | Info |
