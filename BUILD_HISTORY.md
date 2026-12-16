# EdgeWeave ASIC build history

[Live workflow](https://github.com/shiventaparia/EdgeWeave/actions/workflows/edgeweave-ihp.yml) | [Implementation](asic/STORE.md) | [Verification](VERIFICATION_PLAN.md) | [FPGA lab](fpga/LAB.md)

## Current experiment

[Run 49706462849](https://github.com/shiventaparia/EdgeWeave/actions/runs/49706462849) tests [7049403](https://github.com/shiventaparia/EdgeWeave/commit/7049403). The interface remains eight pins and a 256 x 24-bit program store. The ASIC uses 16 banks in an 8x4 Tiny Tapeout footprint at 12 MHz. The FPGA uses the original synchronous array.

Build nine places 384 constant-high cells in the same columns as their staging registers. Each starting point is three rows (11.34 micrometres) from its register. The goal is to shorten reset connections that crossed the array after the registers moved. The total is now 9,472 starting locations. The RTL, clock, routing reserves and signoff checks match build eight. Legalization and routing determine the actual distances.

| Required result | Latest verified evidence |
| --- | --- |
| [Prepared wrapper comparison](https://github.com/shiventaparia/EdgeWeave/actions/runs/49706462849/job/153116192560) | Passed before layout |
| GDS and physical checks | Awaiting layout result |
| Final setup and hold | Awaiting extracted timing at 83.33 ns |
| Tiny Tapeout precheck | Depends on GDS |
| Official gate-level smoke test | Depends on GDS |
| [Routed pin comparison](VERIFICATION_PLAN.md#post-layout-tests) | Depends on successful completion of the official workflow |

A green inspection job means the diagnostic script ran. Only the layout workflow and its same-revision artifacts establish physical results.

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

Overflow counts excess demand on individual routing edges across layers. A layer can have spare capacity overall and still be full in a particular corridor. The first build allowed global overflow, so reaching detailed routing did not mean its global routing passed. None of these eight runs produced final signoff timing, a precheck pass or a gate-level result.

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

### Intermediate timing

| Revision | Intermediate setup slack (ns) | Intermediate hold slack (ns) |
| --- | ---: | ---: |
| `636c417` | 0 | +0.283445 |
| `fae9cd5` | 0 | +0.283325 |
| `29379e5` | 0 | +0.289703 |
| `78ec877` | 0 | +0.286430 |
| `7fa3139` | 0 | +0.282844 |

These are intermediate static timing reports before global routing. For each new run, record the commit, last completed step, overflow by layer, final extracted setup and hold if available, and separate precheck and gate-level outcomes. Archived logs may expire.
