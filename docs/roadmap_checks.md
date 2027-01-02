# Roadmap Risk Checks and SDF Feasibility Report (Frozen V3)

This report covers three report-only checks from [docs/v3_roadmap.md](v3_roadmap.md) against the frozen V3 RTL (`rtl/edgeweave.v`) and build run [`52956755184`](https://github.com/shiventaparia/EdgeWeave/actions/runs/52956755184) (`38fbc68`). **No RTL, `src/`, layout, or datasheet file was modified.**

Summary:

| Item | Real risk? | Severity | Tested here |
| --- | --- | --- | --- |
| `LOAD_OD` (`cmd 4`) changeable after `COMMIT` | **Yes** | Medium–high (bus contention / contract violation) | `test_roadmap_risks.py` + `tb_roadmap_risks.v` on `rtl/edgeweave.v` |
| `pending` / `row` unreset in IHP latch store | **Low functionally; yes for reset hygiene / X-prop** | Low | `test_roadmap_risks.py` + `tb_roadmap_risks.v` + `tb_pending_row.v` |
| SDF gate-level simulation with existing artifacts | **Partially feasible in tooling; not executed; not signoff-grade** | High (0.000 ns setup headroom, ~31 ps fast hold) | `sg13cmos5l_stdcell.v` inspection, run `52956755184` `electrical` log, Icarus 11 + Vivado `xvlog`/`xelab` checks |

---

## 1. `LOAD_OD` (`cmd 4`) Changeable After `COMMIT`

**Verdict: Real risk.** Recommended for a V4 RTL fix (not implemented here because V3 is frozen).

### Code location (`rtl/edgeweave.v`)

- Line 252: `4: begin parser<=LOAD_OD; parts<=0; end` accepts `cmd 4` whenever `!busy` and `parser == IDLE`, regardless of `loading` or `committed`.
- Lines 236–239: completing `LOAD_OD` updates `od <= {shift[3:0], h_data};` without clearing `committed`.
- Line 242: `BEGIN` (`cmd 0`) clears `committed <= 0`, whereas `LOAD_OD` (`cmd 4`) does not.
- Lines 246–251: `COMMIT` (`cmd 2`) does not snapshot `od`, and `RUN`/`STREAM` (`cmd 3`/`9`) run with whatever live value `od` currently holds.
- Mitigation boundary: line 225 gates `LOAD_OD` behind `else if (!busy)`, so a host **cannot** mutate `od` mid-run; the risk exists between `COMMIT` and `RUN`/`STREAM`, or between consecutive runs of the same committed image.

### Evidence executed

1. **ISA model unit tests** (`python3 -B -m unittest test_roadmap_risks`, 3/3 OK in `0.001s`):
   - `test_load_od_after_commit_breaks_push_pull_image`: committed `[0x100101, 0x000000]` with `od=0x00` -> ran with status `1` (`ST_HALT_OK`); sent `cmd 4 0 1` while idle (`committed` stayed `1`, `od=0x01`) -> reran same image and halted with status `3` (`ST_OD_HIGH`).
   - `test_load_od_after_commit_removes_open_drain_protection`: committed same image with `od=0x01` -> halted with status `3`; sent `cmd 4 0 0` while idle (`committed` stayed `1`, `od=0x00`) -> reran same image, drove `pad_oe[0]=1` and `pad_out[0]=1` actively high, halted with status `1`.
2. **Direct RTL simulation** (Icarus Verilog 11.0 against `rtl/edgeweave.v`, scratch `tb_roadmap_risks.v`):
   ```text
   CONFIRMED RTL case 1: od=0x00->0x01 after COMMIT changed status 1 -> 3 (committed=1)
   CONFIRMED RTL case 2: od=0x01->0x00 after COMMIT drove pad_oe[0]=1, pad_out[0]=1, status=1
   ```

### Why it matters & suggested V4 fix

On a shared open-drain bus (I²C, 1-Wire) with external pull-ups or another driver, an accidental or out-of-order `cmd 4` after `COMMIT` silently disables the open-drain guard on an already-verified image and permits active-high bus contention. Conversely, setting an OD bit breaks a previously passing push-pull image with status `3`.

For V4, either reject `cmd 4` when `!loading` (setting status `6`, `ST_BAD_HOST`) or clear `committed <= 0` when `LOAD_OD` completes.

---

## 2. `pending` and `row` Not Explicitly Reset in the IHP Latch Store

**Verdict: Not an execution-safety bug under synchronous reset across at least one rising clock edge; low-severity real risk for write-suppression expectations, X-propagation, and lint/formal cleanliness.**

### Code location (`rtl/edgeweave.v`, `EDGEWEAVE_IHP` branch)

- Lines 58–59: `reg pending;` and `reg [ADDR_BITS-1:0] row;` have no `if (!rst_n)` reset clause.
- Line 64: `wire append = rst_n && request && !busy && parser == LOAD_WORD && parts == 5;`
- Lines 65–70: `always @(posedge clk) begin pending <= append; if (append) row <= length[ADDR_BITS-1:0]; end`
- Lines 147–154: `sg13cmos5l_lgcp_1` gates `clk` with `pending && row == w[ADDR_BITS-1:0]` to drive `write_phase` into 24 `sg13cmos5l_dlhq_1` latches per row.

From the pinned `sg13cmos5l_stdcell.v` (`IHP-Open-PDK e73adb4045731ddec21634146d536380057f6a26`):
- `sg13cmos5l_lgcp_1` uses an active-low transparent latch (`not(int_fwire_clk, delayed_CLK)` -> `ihp_latch`) followed by `and(raw_GCLK, delayed_CLK, int_fwire_int_GATE)`.
- Therefore, if `pending == 1` just before `rst_n` falls, `GATE` is already latched high while `clk == 0` and `GCLK` still pulses high during the first reset cycle (`k+1`) while `rst_n == 0`.

### Evidence executed

1. **Behavioral RTL 1-cycle reset** (`tb_roadmap_risks.v` Case 3, Icarus Verilog 11.0 on `rtl/edgeweave.v`):
   ```text
   CONFIRMED RTL case 3: mem[0]=10ffaa persisted across 1-cycle reset, but committed=0 length=0
   ```
   A subsequent `RUN` (`cmd 3`) without reloading returned status `6` (`ST_BAD_HOST`). (`test_roadmap_risks.test_reset_clears_committed_and_length_immediately` confirms the same on `isa_model.py`.)
2. **Isolated `EDGEWEAVE_IHP` `pending`/`row`/`lgcp_1`/`dlhq_1` behavioral test** (`tb_pending_row.v`, Icarus Verilog 11.0, modeling the exact `sg13cmos5l_lgcp_1` / `sg13cmos5l_dlhq_1` truth tables):
   ```text
   INIT t=10000: pending=x row=xx mem0=xxxxxx
   AFTER_RST1 t=47000: pending=0 row=xx mem0=xxxxxx
   BEFORE_K1_HIGH t=127000: rst_n=0 pending=1 row=00 wp0=0 mem0=xxxxxx
   AT_K1_HIGH t=215000: rst_n=0 pending=0 row=00 wp0=1 mem0=10ffaa
   AFTER_K1_LOW t=257000: rst_n=0 pending=0 row=00 wp0=0 mem0=10ffaa
   AFTER_REL t=299000: rst_n=1 pending=0 row=00 wp0=0 mem0=10ffaa
   CONFIRMED: stale write to mem[row] completed during the first reset cycle (rst_n=0), pending cleared to 0, row retained 0x00
   ```
3. **Existing store regression:** `sim/tb_store.v` already asserts `rst_n=0` for 3 cycles while an `APPEND` write is pending and verifies `cmd 3` returns status `6`.

### Risk analysis & suggested V4 fix

- **Why execution remains safe:** Even when the in-flight `APPEND` finishes writing `mem[row]` during cycle `k+1`, `pending` clears to `0` on that rising edge (since `rst_n == 0` forces `append = 0`, and in Verilog `0 && X === 0`). Simultaneously `length`, `loading`, and `committed` reset to `0`, and `COMMIT` rejects `length == 0`. No stale row can be fetched or read back until the host reloads via `BEGIN` + `APPEND` + `COMMIT`.
- **Residual real risks (low):**
  - If a bench test expects `rst_n=0` to inhibit latch writes on the very cycle `rst_n` drops, that in-flight write still lands in `mem[row]`.
  - Before the first clocked reset edge after power-up, `pending` and `row` are `X` in simulation (unknown in silicon). Clocking before `rst_n` is held low can glitch `write_phase` into an arbitrary row (noisy in X-prop / gate-level checks, harmless once reset completes and the image is reloaded).
  - Lint/formal checkers flag `pending` and `row` as unreset sequential state.
- **Note for V4:** Adding `if (!rst_n) begin pending <= 0; row <= 0; end` cleanly eliminates the unreset state. Gating `lgcp_1.GATE` with `rst_n` would also suppress the cycle-`k+1` write, but adds logic to all 256 clock gates where fast-corner hold slack is already `+0.031 ns` and would require full re-layout and STA signoff.

---

## 3. SDF Gate-Level Simulation Feasibility (Run `52956755184`)

**Verdict: Not yet executed; likely runnable in Vivado `xsim` (not Icarus 11/13 timing checks) once the artifacts are downloaded locally, but current nominal-RC artifacts cannot establish positive setup margin or min/max interconnect signoff.**

### Artifacts and inspection limits

Run [`52956755184`](https://github.com/shiventaparia/EdgeWeave/actions/runs/52956755184) (`38fbc68`, completed `2026-12-31`, all artifacts `expired: false` as of `2027-01-02`) lists:

| Artifact | Size (bytes) | Inspected directly in this session? |
| --- | ---: | --- |
| `precheck_reports` | 7,052 | No |
| `gatelevel_test_results` | 697,237 | No |
| `tt_submission` | 8,311,577 | **No** — download stalled at `2.93 MB` (~33 KB/s) |
| `layout-diagnostics` | 92,264 | No |
| `gds_render` | 12,698,695 | No |
| `GDS_logs` | 187,882,546 | **No** — not downloaded due to bandwidth |

Because `GDS_logs.zip` and `tt_submission.zip` were not extracted locally, **exact `.sdf` filenames inside run `52956755184`'s `GDS_logs.zip` are unverified (`not directly inspected`)**. Per LibreLane's `OpenROAD.STAPostPNR` step, post-route STA normally emits `.sdf` alongside `checks.rpt` and `resolved.sdc` under `runs/wokwi/*-openroad-stapostpnr/<corner>/`; [experiments/v3_tx/asic.md](../experiments/v3_tx/asic.md) also documents nominal SPEF files inside `GDS_logs.zip`.

### Verified directly from run `52956755184` `electrical` job log (`163993375606`)

- `PNR_SDC_FILE None`, `SIGNOFF_SDC_FILE None`.
- Active constraints in all three corners: `create_clock -name clk -period 83.3300 [get_ports {clk}]`, `set_clock_uncertainty 0.2500 clk`, `set_max_fanout 8.0000 [current_design]`.
- Extracted corners are **nominal interconnect only** (no `min_*` or `max_*` RC extraction corners):

| Corner | Setup WS (ns) | Hold WS (ns) | Setup / Hold TNS | Fanout / Cap / Slew violations |
| --- | ---: | ---: | ---: | ---: |
| `nom_fast_1p32V_m40C` | `0.000000` | `+0.031021` | `0 / 0` | `0 / 0 / 0` |
| `nom_typ_1p20V_25C` | `0.000000` | `+0.181619` | `0 / 0` | `0 / 0 / 0` |
| `nom_slow_1p08V_125C` | `0.000000` | `+0.447345` | `0 / 0` | `0 / 0 / 0` |

### Verified PDK timing model & local simulator checks

Downloaded and SHA-256-verified the pinned `IHP-Open-PDK e73adb4045731ddec21634146d536380057f6a26` Verilog models listed in `.github/actions/setup-ihp-sim/action.yml`:
- `sg13cmos5l_stdcell.v` (`103,859 B`, SHA-256 `485945f1...`) contains **84 `specify` blocks**, **55 `$setuphold` checks**, **39 `$width` checks**, **14 `$recrem` checks**, and `delayed_*` nets on sequential cells (`sg13cmos5l_lgcp_1`, `sg13cmos5l_dlhq_1`, `sg13cmos5l_dfrbpq_1`), with zero `FUNCTIONAL`/`SIM` guards (`USE_POWER_PINS` appears 338 times).
- **Icarus Verilog 11.0 (local WSL):** emits `warning: timing checks are not supported and delayed signal "delayed_..." will not be driven.` — **cannot enforce `$setuphold` timing checks or delayed-net annotation** for SDF signoff. (CI uses Icarus 13.0 for zero-delay functional netlist replays; dynamic `$setuphold`/`delayed_*` timing-check signoff is similarly limited there.)
- **Vivado 2022.2 `xsim` (local Windows):** `xvlog.bat` analyzed `sg13cmos5l_udp.v` + `sg13cmos5l_stdcell.v` cleanly (`0` errors, `0` warnings). `xelab.bat` provides `--sdfmin`, `--sdftyp`, `--sdfmax`, `--sdfroot`, `--sdfnoerror`, and `--transform_timing_checkers`. Actual SDF-annotated simulation of `tt_um_edgeweave.v` is **not yet executed**.

### What `0.000 ns` setup and `+0.031 ns` hold mean

- **Zero reported setup margin (`0.0000 ns`):** The latch-based store relies on time borrowing. Zero setup slack does not demonstrate positive margin against RCX corner variation, IR drop, on-chip variation, or clock jitter above `0.25 ns`.
- **Tight fast-corner hold (`+0.031021 ns`):** Only ~31 ps of hold margin under nominal interconnect; min-RC extraction or cross-corner skew could flip hold negative.
- **Limits of SDF simulation even once run:** Nominal-RC SDF simulation only tests the simulated vectors under nominal interconnect parasitics. It does not replace min/max RCX extraction, `PNR_SDC_FILE`/`SIGNOFF_SDC_FILE` constraints, positive setup margin, or silicon measurement. In addition, the asynchronous 2-FF synchronizer inputs (`req_m` and `in_m`) will trigger intentional `$setuphold` notifier X-injection unless exempted or run with timing checks masked on those two flops.
