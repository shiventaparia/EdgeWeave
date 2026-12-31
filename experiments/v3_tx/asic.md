# EdgeWeave V3 ASIC verification

All eight jobs in [run 52683086280](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280) passed on 30 December 2026 for [hardware revision 5fcecad](https://github.com/shiventaparia/EdgeWeave/tree/5fcecad2244524689ec99aaf344d978ee5378a8c). This is a separate Tiny Tapeout IHP SG13CMOS5L implementation of the [TX frame guard](README.md). No design was submitted for fabrication.

**[Download the V3 submission ZIP](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/artifacts/18218221209)** · [Layout image](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/artifacts/18217722570) · [Full logs](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/artifacts/18218480501) · [Precheck reports](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/artifacts/18220112294)

GitHub artifacts require sign-in and expire. Check `tt_submission/commit_id.json` against the full revision and run link above. V2 and V3 share the top name `tt_um_edgeweave`. Keep the two packages in separate directories. The root build now uses the V3 inputs from this package. [V2](../../results/v2.md) remains on [archive/v2](https://github.com/shiventaparia/EdgeWeave/tree/archive/v2).

## Extracted timing at 12 MHz

The [electrical audit](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/job/163082642848) checked the 83.33 ns clock, 0.25 ns clock uncertainty and fanout limit of eight. Each corner uses the extracted nominal interconnect. Slack values are in nanoseconds.

| Cell corner | Setup | Hold | Setup / hold TNS | Fanout / capacitance / slew violations |
| --- | ---: | ---: | ---: | ---: |
| Fast, 1.32 V, −40 °C | 0.000000 | +0.031021 | 0 / 0 | 0 / 0 / 0 |
| Typical, 1.20 V, 25 °C | 0.000000 | +0.181619 | 0 / 0 | 0 / 0 / 0 |
| Slow, 1.08 V, 125 °C | 0.000000 | +0.447345 | 0 / 0 | 0 / 0 / 0 |

The latch-based store uses time borrowing. Setup passes with **zero reported headroom**. Fast-corner hold margin is about 31 ps. Preserve the rated clock and recheck every physical change. These results cover the pinned shuttle flow. Separate min/max interconnect extraction, SDF simulation, bench tests and silicon measurements are outside this evidence.

## Physical and functional evidence

| Job | Result |
| --- | --- |
| [Placement](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/job/163041664161) | Rebuilt 11,900 unique sites from the V3 repaired graph. The 11,332 named memory sites, 384 connected reset ties and 184 control sites were checked again in the final run. |
| [Layout](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/job/163044559233) | 8 × 4 tiles. Zero route DRC, Magic DRC, antenna, critical disconnect and LVS errors. Netgen found a unique match. |
| [Electrical](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/job/163082642848) | All three extracted timing and electrical checks passed. |
| [Regression](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/job/163041663725) | RTL and IHP latch models, 22,498 V2/V3 compatibility cycles, 11 HALT and 11 watchdog alignments, controller induction, guard mutation and memory / program-counter proofs. |
| [Gate test](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/job/163082642878) | Reset while driving, rejected empty RUN and reloading the chip passed. |
| [Routed pins](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/job/163082642927) | All 256 rejected TX bytes, 11 HALT alignments, full mailbox, STOP, POP, reset, readback, two 16-byte SPI frames and 22,218 I²C trace cycles passed. Also exercised the SPI peripheral, pixel, simulated sensor, 1-Wire and simultaneous UART/SPI demos. |
| [Precheck](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/job/163082642938) | Official Tiny Tapeout precheck passed. |
| [Report audit](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/job/163099716739) | 10 cases passed with none skipped. Zero KLayout items in SG13CMOS5L, pin label and zero-area reports. |

## Reproduction and identity

The [original V3 workflow](https://github.com/shiventaparia/EdgeWeave/blob/5fcecad/.github/workflows/v3-ihp.yml) pinned LibreLane 3.1.0, the Tiny Tapeout action at `cb8b4224` and support tools at `a329b99e`. The PDK recorded in the submission is IHP-Open-PDK `e73adb4045731ddec21634146d536380057f6a26`. The [root workflow](../../.github/workflows/edgeweave-ihp.yml) now uses the same configuration directly. It checks the [input hashes](../../asic/v3-inputs.sha256) and independently regenerates placement from its own repaired graph.

1. The original workflow verifies the original template overlay before staging the V3 core in disposable checkouts. [stage.py at 5fcecad](https://github.com/shiventaparia/EdgeWeave/blob/5fcecad/experiments/v3_tx/stage.py) checks its source digest and adds the IHP storage define.
2. The first pass stops at `OpenROAD.RepairDesignPostGPL`. [The planner](../../asic/remap_store.py) traces the actual reset ties and feedback delays, chooses bounded control sites and groups long eight-load enable nets. The [discovery DEF](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280/artifacts/18212553372) belongs to this run.
3. The full run uses those seeds and checks their regeneration against its own repaired graph. The downstream jobs verify the final constraints, input files, run identity and functional netlist. To independently audit the downloaded archive from the repository root, run `python3 -B asic/check_routed.py /path/to/GDS_logs.zip`.

### SHA-256 receipts

```text
6b11d91a11afe1d712231ce2b4c63bcdafe57cfca092f63da31333b5da3eded9  tt_submission.zip
300764489f249bd2882ba9b33c530ec397fdce6c2899b7b5b72472a9bc9c241d  tt_um_edgeweave.gds
dc328225206d4f21aaaf80a36b3150df25e2619731a4e92a92dc4f1171dcb858  tt_um_edgeweave.v
f8d65cd2c34feafead2e014d8ba037471f4a05ad7ccf475791f5cdb1ea630989  src/edgeweave.v
255e7478145022bd6f506336a17cfdd727fad4109399418fed177df64d819c5b  src/config.json
bf1ab594a14644b7ad140a7778a55a4f2bc8ee98761c2336648cbca299895e65  GDS_logs.zip
0f56868add9c8ae5a92fba1e895541d0c5aff0ac4bd39e1b4cbec50f920f856e  precheck_reports.zip
```
