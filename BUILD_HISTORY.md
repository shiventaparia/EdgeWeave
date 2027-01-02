# EdgeWeave ASIC build history

[Live workflow](https://github.com/shiventaparia/EdgeWeave/actions/workflows/edgeweave-ihp.yml) | [Implementation](asic/STORE.md) | [Verification](VERIFICATION_PLAN.md) | [FPGA lab](fpga/LAB.md)

## V3 TX frame guard and promotion

The [original V3 run at `5fcecad`](https://github.com/shiventaparia/EdgeWeave/actions/runs/52683086280) discovered placement sites from the repaired design. The [main build at `38fbc68`](https://github.com/shiventaparia/EdgeWeave/actions/runs/52956755184) verified all 11,900 sites (11,332 memory sites, 384 reset ties and 184 control sites). All seven main jobs and ten prechecks passed. The [separate pin replay](https://github.com/shiventaparia/EdgeWeave/actions/runs/52974914160) exercised the same routed functional netlist. The GDS timestamps differ between builds. The geometry and routed logic match.

V3 reserves both payload nibbles of a rejected TX byte. In the [late-TX comparison](experiments/v3_tx/), 56 of 256 payloads restarted V2 and none restarted V3. All 22,498 normal-traffic cycles matched. The [extracted timing](experiments/v3_tx/asic.md#extracted-timing-at-12-mhz) at 83.33 ns with nominal interconnect shows **0.000000 ns setup slack** with latch borrowing across all three corners. Fast-corner hold slack fell from [+0.136125 ns in V2](results/v2.md) to **+0.031021 ns in V3**. The recovery fix costs hold margin at the same 12 MHz rating.

The [100-word and 107-word I²C targets](I2C_PAIR.md) came after layout. Their functional gate simulations used no SDF delay annotation. No physical board or silicon measurements are available.

The following SHA-256 values come from the [V3 verification record](experiments/v3_tx/asic.md).

### Promoted main build at `38fbc68`

```text
212179d72e7b27d76ff2ae1731fda8f3e66c8a98eb65ee3444a9e2e210e2152b  tt_submission.zip
96367d779e8d9fb6b31204c054c5aa60c584074ae572501ff0d4c0bedde0aa3e  tt_um_edgeweave.gds
dc328225206d4f21aaaf80a36b3150df25e2619731a4e92a92dc4f1171dcb858  tt_um_edgeweave.v
1ae884ca2c3b56a9fe8a7836ac7f980ce507875fab89176a5e9e146214e89d1e  GDS_logs.zip
12aa1a458164b1aca9458dd28ca8ae9a1a92862425263c22735b603fe8051257  precheck_reports.zip
```

### Original V3 build at `5fcecad`

```text
6b11d91a11afe1d712231ce2b4c63bcdafe57cfca092f63da31333b5da3eded9  tt_submission.zip
300764489f249bd2882ba9b33c530ec397fdce6c2899b7b5b72472a9bc9c241d  tt_um_edgeweave.gds
dc328225206d4f21aaaf80a36b3150df25e2619731a4e92a92dc4f1171dcb858  tt_um_edgeweave.v
f8d65cd2c34feafead2e014d8ba037471f4a05ad7ccf475791f5cdb1ea630989  src/edgeweave.v
255e7478145022bd6f506336a17cfdd727fad4109399418fed177df64d819c5b  src/config.json
bf1ab594a14644b7ad140a7778a55a4f2bc8ee98761c2336648cbca299895e65  GDS_logs.zip
0f56868add9c8ae5a92fba1e895541d0c5aff0ac4bd39e1b4cbec50f920f856e  precheck_reports.zip
```

## V2 streaming layout and promotion

[Revision 74e3994](https://github.com/shiventaparia/EdgeWeave/commit/74e3994850b8b008b770756400a4c40c74bfdbef) passed all seven jobs in [run 52092627488](https://github.com/shiventaparia/EdgeWeave/actions/runs/52092627488). The earlier electrical report exposed a ninth load on `_4119_` after diode insertion. Placing its eight logic sinks close to the buffer removed the fanout violation. The stricter audit then caught a Metal2 antenna violation. Offsetting the bank 14 lane 2 input mux by 8 µm cleared it. The 11,893 V2 locations and the limit of eight loads stayed fixed after verification.

The following SHA-256 digests belong to `74e3994`. See the [verification record](results/v2.md) for job links and functional coverage.

```text
b080d21742f197182a7d2a7aa739046cc5d436a26d70a2e26c29ba92f25cf944  tt_submission.zip
73e4eddc397df2ea729178f7358d548f7ce20fbfce29b6262589c795369fd27d  tt_um_edgeweave.gds
5ea1adcc4dd7f72fab5592a25481e50d63849e49a89ab8261596348374afea98  tt_um_edgeweave.v
```

Promotion to `main` at [8f0b526](https://github.com/shiventaparia/EdgeWeave/commit/8f0b526d3e10ebb0173282ff9f44cf885e4086a0) used LibreLane 3.1.0. Both [the layout and checks](https://github.com/shiventaparia/EdgeWeave/actions/runs/52125143560) and [the independent pin replay](https://github.com/shiventaparia/EdgeWeave/actions/runs/52145968640) passed. The routed Verilog digest matched V2. The GDS and ZIP digests changed. These are simulation and physical-design results. No hardware measurements were taken.

[Build #15 results](#shorter-control-paths-in-build-15) · [Baseline build #10](#build-ten-results) · [Earlier attempts](#previous-builds-and-why-they-stopped)

## Store distribution experiment

[Candidate 22d9cb9](https://github.com/shiventaparia/EdgeWeave/actions/runs/49786502168) is isolated from build ten. It retains the 256 × 24-bit image, 12 MHz target, loader sequencing, pins, 8×4 template and FPGA implementation. The [earlier repair-only comparison](https://github.com/shiventaparia/EdgeWeave/blob/cbfbac2c865e9a475b31388dd40a13806022294f/asic/ELECTRICAL.md) left 384 overloaded staging outputs and introduced an antenna violation. That layout was rejected.

Each staging register now drives its feedback selector and two local eight-latch branches. Each column has separate write-data drivers. The low address bits reach groups of six selectors through column, bank and slice drivers. The active bank's write enable also splits into six-lane groups. The old payload repair exclusion was removed. The configured maximum fanout is eight, matching the library.

* [SAT comparison](https://github.com/shiventaparia/EdgeWeave/actions/runs/49777956260) compared the generated store against build ten for arbitrary current state and inputs. It checked 6,144 latch data inputs, 384 staging inputs, 256 gate enables and 384 bank read outputs under ideal cell functions. This proof does not model propagation delay or latch transparency.
* [Mapping diagnostic](https://github.com/shiventaparia/EdgeWeave/actions/runs/49777715912) passed the full IHP regression and prepared wrapper test. The 45-minute diagnostic timed out after saving step 35 (CTS) and before saving post-CTS repair. Artifact 16993751180 contains intermediate DEFs only.
* [Step 35 inspection](https://github.com/shiventaparia/EdgeWeave/actions/runs/49786031465/job/153381209436) used the last saved CTS graph as a substitute for the missing post-repair snapshot. All 10,864 requested cells were present. All 384 staging outputs drove three loads, 768 branches drove eight each, 640 address and 64 enable drivers drove six each, and 208 address and 96 data drivers drove four each. These counts exclude later diode insertion.
* The new reset tie sequence starts at 190. All 384 pairings were checked. The grid search selected 104 controls, reducing estimated peak crossings from 640 to 628 on the same graph. The final candidate seeds 11,352 distinct sites. Neither this estimate nor the pre-route fanout counts establish electrical closure.

### Why 22d9cb9 was rejected

[Layout and regression](https://github.com/shiventaparia/EdgeWeave/actions/runs/49786502168) passed. The official reset/reload simulation failed at 9,450 ns on an unknown output enable. The independent pin comparison timed out. Do not use artifact 17025781843 for hardware. [Precheck](https://github.com/shiventaparia/EdgeWeave/actions/runs/49786502168/job/153643249047) passed all ten cases. Router DRC, Magic DRC and LVS counted zero errors. OpenROAD found two Metal3 antenna violations on incoming bits 8 and 21.

The original audit stopped when it encountered top-level port names. [Reanalysis of GDS_logs 17024906815](https://github.com/shiventaparia/EdgeWeave/actions/runs/49853296828/job/153618239282) maps those ports to DEF PIN entries. All three corners had zero TNS and zero worst setup slack at 83.33 ns. There is no positive setup margin.

| Corner | Hold WS (ns) | Fanout nets | Capacitance nets | Slew pins / nets |
| --- | ---: | ---: | ---: | ---: |
| Fast | +0.1214 | 31 | 18 | 0 / 0 |
| Typical | +0.3151 | 31 | 18 | 5 / 1 |
| Slow | +0.6646 | 31 | 18 | 33 / 10 |

The first instruction 0x100101 reached memory intact. [The selector trace](https://github.com/shiventaparia/EdgeWeave/actions/runs/49853047425) showed PC bits 0 and 8 remained unknown during reset. In a temporary simulation copy only, qualifying the nine PC register inputs with synchronous reset restored the drive and all 22,218 I²C cycles. This experiment did not change the archived design or reverse the official failure.

### Explicit fetch reset and regional distribution

[The updated SAT proof](https://github.com/shiventaparia/EdgeWeave/actions/runs/49853963585) checked both the store and every next PC bit against the original controller. The candidate uses a reset mux before each PC register and divides the long data and address nets into regional paths. [The mapping diagnostic](https://github.com/shiventaparia/EdgeWeave/actions/runs/49854240396) checks the prepared controller and CTS netlist before another layout.

[The saved CTS inspection](https://github.com/shiventaparia/EdgeWeave/actions/runs/49863012044/job/153652607470) confirmed 22,218 matching I²C cycles for the mapped design, all staging fanouts at three, and 768 branches at eight. The 384 tie names start at suffix 204. The 82 additional control seeds reduce estimated peak crossings from 688 to 662. [Official run 13](https://github.com/shiventaparia/EdgeWeave/actions/runs/49863334045) uses 11,414 placements at commit bad68409eecebbecbf57694d3be2f0c62fd01f81.

### Why #13 timed out

[The terminal log](https://github.com/shiventaparia/EdgeWeave/actions/runs/49886101945/job/154018202735) shows zero global overflow, zero final detailed-routing violations and GDS stream-out in Magic and KLayout. OpenROAD's last antenna check reported zero nets and pins. The official action timed out 894 seconds into design-rule checks at 23:32 UTC on December 16. No submission package, complete extracted reports, DRC result or LVS result survived. The precheck and gate jobs were skipped. The RTL and proof regression passed. A stream-out message alone cannot verify a GDS file.

| [Measured step](https://github.com/shiventaparia/EdgeWeave/actions/runs/49967823340/job/154018512891) | #12 seconds | #13 seconds |
| --- | ---: | ---: |
| Post-CTS timing optimization | 14,016 | 17,620 |
| Detailed routing | 1,054 | 884 |
| Post-route STA | 223 | 344 |
| Design-rule checks | 3,160 | 894 before timeout |

The [optimizer log](https://github.com/shiventaparia/EdgeWeave/actions/runs/49967906579/job/154018793585) shows no setup violations before hold repair. [The archived comparison](https://github.com/shiventaparia/EdgeWeave/actions/runs/49968041651/job/154019264136) found 535 hold endpoints and 608 hold buffers inserted in #13. Build #12 used 574 delay cells for hold repair. In #12, every one of the 384 staging feedback paths acquired a single `sg13cmos5l_dlygate4sd3_1` on the A0 input of the load selector. None was added to the 384 A1 inputs or 6,144 latch D inputs.

### Moving repeated feedback repair before CTS

[The next mapping experiment](https://github.com/shiventaparia/EdgeWeave/actions/runs/49968284816) explicitly places one such non-inverting delay cell on each feedback path. It retains the regional distribution and synchronous PC reset of #13. The bank depth, latency, physical interface and 12 MHz target are unchanged. The flow still runs setup and hold repair, including the 0.1 ns post-CTS hold optimization margin. The [SAT test](https://github.com/shiventaparia/EdgeWeave/actions/runs/49968298133) models the cell's Boolean function. The extracted check must establish the physical effect.

### Build #14 results

[Run 49970583246](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970583246) used `da983d6ef812c3cb1f196b34897a0643e1373815`. The [CTS audit](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970442251/job/154027103055) verified 384 feedback delays at the selector inputs. Its placement replay matched all 89 control locations using Python 3.11.18, after a different runner default changed two choices. The starting map had 11,805 unique sites. The [diagnostic journal](https://github.com/shiventaparia/EdgeWeave/actions/runs/49982714624/job/154067378007) measured about 690 seconds in post-CTS optimization. The optimizer reported 151 initial hold endpoints and inserted 220 hold buffers in addition to the explicit cells. Build #13 had 535 endpoints and added 608 buffers. The hold margin remained 0.1 ns.

* The [layout job](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970583246/job/154027576072) completed. [GDS_logs 17081919749](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970583246/artifacts/17081919749) showed zero router DRC errors, Magic DRC errors, LVS errors, critical disconnected pins and antenna violations. Diagnostic snapshot 17082948006 is separate from the official package.
* [Regression](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970583246/job/154027576542) passed, including equivalence. [Official gate simulation](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970583246/job/154066808558) passed 1/1. [The routed comparison](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970583246/job/154066808515) passed 512 sequential fetches, overflow rejection, a jump to slot 255, reset, reload, 22,218 I²C cycles and the simulated 0111 → 1011 → 0111 sequence. Both gate jobs consumed [tt_submission 17083615755](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970583246/artifacts/17083615755).
* [Tiny Tapeout precheck](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970583246/job/154066808585) passed all 10 cases on package 17083615755. [XML verification](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970583246/job/154091000675) found zero failures, errors or skipped cases and zero items in all three KLayout DRC reports from artifact 17086357239.

| Extracted corner | Setup WS (ns) | Hold WS (ns) | Fanout nets | Capacitance nets | Slew pins / nets |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fast | 0 | +0.1280 | 11 | 2 | 0 / 0 |
| Typical | 0 | +0.3374 | 11 | 2 | 0 / 0 |
| Slow | 0 | +0.6892 | 11 | 2 | 30 / 12 |

[The extracted audit](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970583246/job/154066808490) used an 83.33 ns clock and 0.25 ns uncertainty. Setup and hold TNS were zero. Setup has no demonstrated positive margin. Electrical closure remains open on 24 distinct nets across corners. Worst reported fanout is 18 against 8 on `_2212_`, including ten diode loads. Worst capacitance is 0.312053 pF against 0.300000 pF on `_2182_`. Worst slew is 3.537742 ns against 2.507400 ns on `_0551_`.

| File | SHA-256 |
| --- | --- |
| Original package ZIP | `58b6cd307e111f17331675d9ba91e0bfd41a7ee43809634945fa7f0d92778599` |
| GDS | `cfd7757def6a36a02b8e22a1f3b758728a1eaa7eefae15a9ff930cda1c49b290` |
| Gate netlist | `96faf9f46753ee31389410b4a45147c9570f425ed79c22c5324dd8162c2108c0` |

### Shorter control paths in build #15

[The build #14 span audit](https://github.com/shiventaparia/EdgeWeave/actions/runs/49982983251/job/154068258164) found that 725 of 14,403 screened signal nets reached farther than 300 µm. This included all 24 electrically violating nets. The estimate uses Manhattan distance from driver to farthest functional load at cell origins, excluding diodes and clocks. It is a placement proxy. Eight long word-enable paths crossed 988–1,149 µm.

[Run 49983244782](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782) at `79fbef546788a34598612b1a79b68fc13a7677db` changes only the post-global-route design repair wire-length parameter from 0 to 300 µm. The clock, timing margins, electrical limits, placement and source RTL match #14. The purpose is to break long routes with repeaters, while checking the effects on area, antenna count, timing and behavior.

#### Measured results

[Build #15 GDS](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154069134703) completed on the 8×4 IHP template. Final detailed routing and Magic reported zero DRC errors. LVS matched. Antenna violations, violating pins and critical disconnections were all zero. The [diagnostic journal](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/artifacts/17090268740) is separate from the [layout package](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/artifacts/17090921847).

| Extracted corner | Setup WS (ns) | Hold WS (ns) | Excess fanout | Excess capacitance | Excess slew |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fast, 1.32 V, −40 °C | 0.0000 | +0.0636 | 0 | 0 | 0 |
| Typical, 1.20 V, 25 °C | 0.0000 | +0.2260 | 0 | 0 | 0 |
| Slow, 1.08 V, 125 °C | 0.0000 | +0.5115 | 0 | 0 | 0 |

The [extracted reports](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154122780533) use the nominal RC corner, a period of 83.33 ns, uncertainty of 0.25 ns and fanout limit of eight. Setup and hold total negative slack were zero in every corner. The worst setup paths borrow time from latches and report exactly zero slack. There is no demonstrated positive setup margin. The smallest hold margin is about 64 ps.

| Metric | [#14](https://github.com/shiventaparia/EdgeWeave/actions/runs/50000345700/job/154124831799) | [#15](https://github.com/shiventaparia/EdgeWeave/actions/runs/50000345700/job/154124831482) |
| --- | ---: | ---: |
| Distinct nets exceeding electrical limits | 24 | 0 |
| Standard-cell area (µm²) | 423,626 | 433,807 |
| Routed wire length (µm) | 1,220,955 | 1,223,653 |
| Antenna diodes | 54 | 18 |
| Minimum hold slack (ns) | +0.1280 | +0.0636 |

OpenROAD warned that a short length threshold could increase wire delay. It inserted 1,454 buffers on 793 nets. The same placement screen now finds 107 nets beyond 300 µm. The length parameter applies during repair, before final routing. Compared with [the original #10 results](#extracted-timing-and-electrical-checks), slow-corner fanout, capacitance and slew violations fell from 447, 92 and 1,289 respectively to zero. The smaller hold margin and higher cell area relative to #14 are the tradeoffs.

* [Regression and proof](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154069134307) passed the 20 software tests, IHP and reference comparisons, protocol suite and store SAT comparison against #10.
* [Official gate simulation](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154122780477) passed reset and reload, 1/1, using package 17090921847.
* [Routed pins](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154122780528) verified the same package's commit and run ID. The netlist passed 512 fetches covering all 256 addresses twice, overflow, a jump to slot 255, reset and reload. It matched all 22,218 I²C cycles and the UART, timeout and SPI board simulation, including fault injection and recovery. The one-cycle I²C mutation was detected at cycle 3,719. These are functional simulations without extracted delays.
* [Tiny Tapeout precheck](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154122780487) passed on package 17090921847. [Independent XML inspection](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154143818956) found 10/10 cases passed, none skipped. The pin-label, zero-area and SG13CMOS5L [KLayout reports](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/artifacts/17093273460) contained zero items each.
* [Archive verification](https://github.com/shiventaparia/EdgeWeave/actions/runs/50000763702/job/154126222961) matched both source and run in the ZIP and verified the hashes below. The only change in the three resolved constraint files was a timestamp comment. The [report checker](VERIFICATION_PLAN.md#recheck-the-routed-archives) rejected the #14 electrical violations and accepted #15.

| File | SHA-256 |
| --- | --- |
| [Original package ZIP](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/artifacts/17090921847) | `aefe2e1a4af14c250981503d38e378a7105119c1e20923296ca121867527eefe` |
| GDS | `83a0132fad202db3020e6f1b8fbfc7f5e1af61c2caaa067475c2406b1f546327` |
| Routed netlist | `1abd33783a193b759b895684529f6368c5910fb83bd1214094112aa42b3c89cf` |
| Nominal SPEF | `82be33282600d4a768b988132af52bbc5c4e20e132d2bd8bbbf08ac9f1dbe2bb` |
| [GDS logs ZIP](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/artifacts/17090607735) | `c62c4290b33dc6998a782fd86684cf74c373052edd1e50dd623cc2a09b630cf1` |

The name `tt_submission` is assigned by the workflow. There has been no competition submission. The [build #10 source](https://github.com/shiventaparia/EdgeWeave/tree/65bade4c2d44f172ef5e872c829d83af14af1af5) remains available for comparison. The FPGA deliverables are unchanged.

## Build ten results

[Run 49723182697](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697) built [65bade4](https://github.com/shiventaparia/EdgeWeave/commit/65bade4). The interface remains eight pins and a 256 x 24-bit program store. The ASIC uses 16 banks in an 8x4 Tiny Tapeout footprint at 12 MHz. The FPGA uses the original synchronous array.

Build ten places 877 control cells and buffers near their connected logic, bringing the total to 10,349 starting points. The RTL, clock target, routing reserves, register grid and reset ties are unchanged from build nine. The [bounded placement comparison](#9-what-still-crossed-the-array) explains how these locations were chosen.

| Required result | Build #10 evidence |
| --- | --- |
| [Prepared wrapper comparison](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697/job/153171386656) | Passed before layout |
| [GDS and physical checks](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697/job/153171386656) | Passed. Zero routing and Magic DRC errors, zero LVS mismatches and zero antenna violations. |
| [Extracted timing](#extracted-timing-and-electrical-checks) | Setup and hold met in all three corners. Electrical violations remain. |
| [Tiny Tapeout precheck](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697/job/153213739120) | Passed [10/10 cases](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697/artifacts/16972759172), none skipped. |
| [Official gate-level smoke test](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697/job/153213739122) | Passed reset and reload, 1/1 tests. |
| [Routed pin comparison](https://github.com/shiventaparia/EdgeWeave/actions/runs/49744642755/job/153241218543) | Passed 22,218 I2C cycles and the simulated UART, timeout, SPI and fault recovery scenarios. |

Global routing finished with zero overflow. Detailed routing reported 721, 60, 41 and then zero violations. Final routed wire length was 1,573,607 micrometres. The only disconnected port was the unused input `ui_in[7]`. There were no critical disconnections. The [precheck report audit](https://github.com/shiventaparia/EdgeWeave/actions/runs/49744776299/job/153241646998) found zero items in the KLayout SG13CMOS5L DRC, zero-area and pin-label reports.

### Extracted timing and electrical checks

[Report audit](https://github.com/shiventaparia/EdgeWeave/actions/runs/49739992138/job/153226119062) from [GDS logs](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697/artifacts/16970745549). Step 55 read the nominal SPEF from step 54 for each process corner. Each resolved SDC used an 83.3300 ns clock period and 0.2500 ns clock uncertainty. Setup and hold each had zero violating endpoints and zero total negative slack.

| Process, voltage, temperature | Worst setup (ns) | Worst hold (ns) | Fanout violations | Capacitance violations | Slew violations |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fast, 1.32 V, -40 C | 0.0000 | +0.1247 | 447 | 95 | 0 |
| Typical, 1.20 V, 25 C | 0.0000 | +0.3310 | 447 | 93 | 41 |
| Slow, 1.08 V, 125 C | 0.0000 | +0.6886 | 447 | 92 | 1,289 |

The setup report shows time borrowing at latch inputs. Zero slack meets the target with no reported setup margin. The design has **open electrical issues**. For example, 384 staging register outputs exceed fanout limits in each corner. The slow corner's worst reported transition at a write selector input was 4.038 ns against a 2.507 ns limit. These findings require review before claiming electrical signoff. The counts overlap between corners.

### Artifact identity

The [layout package](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697/artifacts/16969119685) records source `65bade4c2d44f172ef5e872c829d83af14af1af5` in `commit_id.json`. The official [gate test results](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697/artifacts/16970287070) used this package. Both the [independent pin comparison](https://github.com/shiventaparia/EdgeWeave/actions/runs/49740837347/job/153228869034) and the [automatic post-precheck run](https://github.com/shiventaparia/EdgeWeave/actions/runs/49744642755/job/153241218543) verified the run ID, source SHA and routed netlist hash. Both ran functional models without delay annotation. The artifact name is `tt_submission`. No competition entry was submitted.

| File | SHA-256 |
| --- | --- |
| tt_um_edgeweave.gds | `9de4396adc4932eddd1069369fc66573914d91b63de39f40ad0f1396aab970cc` |
| tt_um_edgeweave.v | `b5eebb51cf4dbb6475208210ed4ab13a3008f7d32566946a2d74385090a143ec` |

## Previous builds and why they stopped

| Build and revision | Last stage | Metal3 demand / resources | Total overflow | Outcome |
| --- | --- | ---: | ---: | --- |
| [Synchronous store](https://github.com/shiventaparia/EdgeWeave/actions/runs/49399787010) `75a7e47` | Detailed routing | 326,007 / 261,030 | 89,322 | Disconnected guides |
| [Shared staging](https://github.com/shiventaparia/EdgeWeave/actions/runs/49480876299) `5f4fcbf` | Post-clock-tree repair | n/a | n/a | Six-hour timeout |
| [Zero setup repair margin](https://github.com/shiventaparia/EdgeWeave/actions/runs/49547709917) `636c417` | Global routing | 287,897 / 261,030 | 103,145 | Congestion |
| [Banked writes](https://github.com/shiventaparia/EdgeWeave/actions/runs/49581113800) `fae9cd5` | Global routing | 417,155 / 350,303 | 138,984 | Congestion |
| [Placed read trees](https://github.com/shiventaparia/EdgeWeave/actions/runs/49592967672) `29379e5` | Global routing | 240,280 / 350,303 | 1,577 | Local Metal3 congestion |
| [Placed write selectors](https://github.com/shiventaparia/EdgeWeave/actions/runs/49607708701) `78ec877` | Global routing | 264,140 / 373,865 | 6,609 | Congestion increased |
| [Preserved bank signals](https://github.com/shiventaparia/EdgeWeave/actions/runs/49613906670) `23819e0` | Detailed routing | 186,344 / 373,865 | 0 | 345-minute action timeout |
| [Extra routing reserves](https://github.com/shiventaparia/EdgeWeave/actions/runs/49688506782) `7fa3139` | Global routing | 181,666 / 261,030 | 4,531 | GRT-0116 |
| [Local reset ties](https://github.com/shiventaparia/EdgeWeave/actions/runs/49706462849) `7049403` | Global routing | 157,573 / 261,030 | 598 | GRT-0116 |

Overflow counts excess demand on individual routing edges across layers. A layer can have spare capacity overall and still be full in a particular corridor. The first build allowed global overflow, so reaching detailed routing did not mean its global routing passed. None of these nine runs produced final signoff timing, a precheck pass or a gate-level result.

### 1. Why change the store?

OpenROAD reported `DRT-0218` for `_08465_` and `_13837_`. The original mapping included 6,311 flip-flops, 6,183 two-input selectors and 6,294 added hold buffers. Metal3 usage reached 124.89%. These counts show pressure on routing resources but cannot identify the exact RTL behind the two nets. Replacing the array with 256 gated rows of 24 latches reduced initial utilization from 56.164% to 27.513%. The target changed from the template's 20 ns to the advertised 83.33 ns.

### 2. Why did a smaller store time out?

[Timeout diagnostics](https://github.com/shiventaparia/EdgeWeave/actions/runs/49547464332) placed the last work in timing repair after clock tree synthesis. The 6,144 latch inputs had zero setup slack and the resizer sought another 0.05 ns. This was a likely runtime bottleneck. Removing the extra setup margin let the following run reach global routing. Positive hold margins and final timing checks stayed enabled.

### 3. Why split the write bus?

[Step 39](https://github.com/shiventaparia/EdgeWeave/actions/runs/49580306263) reported `GRT-0116`. Metal3 accounted for 92,364 of 103,145 overflow units. Splitting the write payload into 16 banks reduced each staged bit's latch fanout from 256 to 16. The next experiment also changed layer reserves and restricted extra clock spacing to root nets.

### 4. Why specify placement?

[Banking increased overflow](https://github.com/shiventaparia/EdgeWeave/actions/runs/49591490975). [Post-clock-tree measurements](https://github.com/shiventaparia/EdgeWeave/actions/runs/49591880631) showed that a typical word still spanned 1,147 micrometres across a 1,724 micrometre die. Explicit four-input selectors and 8,704 starting locations grouped the read trees with the latches.

### 5. Why work on the feedback paths next?

[Placement diagnostics](https://github.com/shiventaparia/EdgeWeave/actions/runs/49594611713/job/152765386089) measured a median word span of 368 micrometres. The latch data input nets still had about 425 mm of combined horizontal bounding-box span, compared with 3.6 mm for latch output nets. These are estimates from cell origins. The feedback path is one contributor worth testing. The logs do not attribute all remaining overflow to it.

### 6. Why preserve the payload nets?

The 384 write selectors moved beside the registers and the Metal3 reserve fell from 10% to 2%. [Global routing](https://github.com/shiventaparia/EdgeWeave/actions/runs/49608443840/job/152788232037) still failed at step 39 with `GRT-0116`. Overflow increased to 6,609 units, with 9 on Metal2, 6,585 on Metal3 and 15 on Metal4. Horizontal latch input span increased from 424,696 to 556,255 micrometres. The combined changes cannot establish the contribution of either one alone.

[Comparing DEF snapshots](https://github.com/shiventaparia/EdgeWeave/actions/runs/49613574628) showed 384 direct register outputs with 16 latch sinks each at step 28. At step 32, design repair split them across 1,151 nets feeding latch inputs. The same distribution persisted through manual placement at step 33 and post-clock-tree repair at step 37. Repair took place using the earlier cell positions.

### 7. Why reserve more routing tracks?

Protecting the 384 bank signals during repair brought global overflow down to zero. The [completed log](https://github.com/shiventaparia/EdgeWeave/actions/runs/49688233353/job/153054981155) shows the global router used 44.54% of Metal2, 49.84% of Metal3 and 7.10% of Metal4. Those averages hide local conflicts. Detailed routing began with 19,122 violations. The count fell to 1,172 and rose again. Iteration 43 ended with 1,551 remaining.

| Layer | Shorts | Metal spacing |
| --- | ---: | ---: |
| Metal2 | 602 | 205 |
| Metal3 | 249 | 43 |
| Metal4 | 403 | 49 |
| Total | 1,254 | 297 |

The [official job](https://github.com/shiventaparia/EdgeWeave/actions/runs/49613906670/job/152790421873) timed out during iteration 44. Its live log had stopped updating during clock tree synthesis, so only the completed log showed the final stage. The timeout left no GDS artifact or extracted setup and hold results. GitHub skipped precheck and the gate-level smoke test. The routed comparison had no netlist to test. These counts describe an unfinished route.

### 8. Why move the reset ties?

Build eight increased Metal2 and Metal3 reserves to 40% and 30%. [Step 39](https://github.com/shiventaparia/EdgeWeave/actions/runs/49688233353/job/153114579897) stopped with GRT-0116. Metal2, Metal3 and Metal4 had 10, 4,512 and 9 overflow units respectively. Build seven reached detailed routing with zero global overflow. Build eight never reached that stage, so these results cannot show whether the extra reserves would have reduced detailed shorts.

[Post-clock-tree measurements](https://github.com/shiventaparia/EdgeWeave/actions/runs/49706076420/job/153114933710) showed that all 384 bank data nets stayed intact. Their combined horizontal span was only 1,249 micrometres. The same registers' reset inputs had a combined horizontal span of 184,302 micrometres. Of the 384 reset connections, 214 spanned over 400 micrometres each. These are bounding-box estimates from cell origins. They identify long connections without attributing specific violations to them.

The [placement audit](https://github.com/shiventaparia/EdgeWeave/actions/runs/49706268072/job/153115569526) matched all 384 register-to-tie pairs and verified each generated name before manual placement. The name suffixes depend on the pinned synthesis and repair steps. Repeat the audit after changing the netlist or tools.

### 9. What still crossed the array?

[Build nine](https://github.com/shiventaparia/EdgeWeave/actions/runs/49706268072/job/153169683980) stopped at step 39 with GRT-0116. All 598 overflow units were on Metal3. The tie audit matched all 384 register connections. The number of nets crossing the busiest sampled vertical line dropped from 1,272 to 1,103. The bank read outputs alone still covered 171,229 micrometres of combined horizontal span. The two first-level selector inputs added 287,375 micrometres.

| Global route | Metal3 demand / resources | Total overflow | Global wire length |
| --- | ---: | ---: | ---: |
| 7 | 186,344 / 373,865 | 0 | n/a |
| 8 | 181,666 / 261,030 | 4,531 | 3,211,387 um |
| 9 | 157,573 / 261,030 | 598 | 2,579,983 um |

Only build seven reached detailed routing among these three. It left 1,551 violations at the last reported iteration. Its larger Metal3 capacity makes direct comparisons of overflow alone misleading.

The [placement experiment](https://github.com/shiventaparia/EdgeWeave/actions/runs/49722979519/job/153170716990) used the archived post-clock-tree netlist from build nine. It tried six passes of moving combinational cells to unseeded grid locations near their neighbours. The objective weights horizontal span at 1 and vertical span at 0.7. The table measures cell-origin bounding boxes and peak crossings at 17 vertical cuts spaced 100 micrometres apart.

| Candidate | Cells moved | Horizontal span (um) | Vertical span (um) | Peak crossings |
| --- | ---: | ---: | ---: | ---: |
| Archived positions | 0 | 1,090,220 | 702,589 | 1,103 |
| Immediate neighbours | 796 | 867,615 | 516,594 | 831 |
| Include another logic level | 937 | 847,344 | 496,927 | 796 |
| Limit occupied slots to 8 of 20 per block | 877 | 859,352 | 503,954 | 827 |

Build ten uses the last candidate to leave more space for legalization. Using earlier coordinates where available on the same graph also reduced the estimated peak from 1,143 to 873. This calculation omits physical pin shapes, obstacles, legalization and rerouting. Actual routing and signoff are still required.

### Intermediate timing

| Revision | Intermediate setup slack (ns) | Intermediate hold slack (ns) |
| --- | ---: | ---: |
| `636c417` | 0 | +0.283445 |
| `fae9cd5` | 0 | +0.283325 |
| `29379e5` | 0 | +0.289703 |
| `78ec877` | 0 | +0.286430 |
| `7fa3139` | 0 | +0.282844 |
| `7049403` | 0 | +0.280537 |

These are intermediate static timing reports before global routing. For each new run, record the commit, last completed step, overflow by layer, final extracted setup and hold if available, and separate precheck and gate-level outcomes. Archived logs may expire.
