# EdgeWeave IHP program store

## Wiring in build #15

The [#14 layout survey](https://github.com/shiventaparia/EdgeWeave/actions/runs/49982983251/job/154068258164) located all 24 electrical failures on nets reaching more than 300 µm from driver to functional load. That estimate used cell origins before accounting for wire detours. We set `GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH` to 300 µm and kept the feedback cells, placement seeds, logic and constraints from #14. This value controls repair after global routing. It does not guarantee every final segment is shorter than 300 µm.

[OpenROAD](https://github.com/shiventaparia/EdgeWeave/actions/runs/50000345700/job/154124831482) inserted 1,454 buffers on 793 nets. Buffers split the load of a long wire among several drivers. Total routed wire length actually rose by 0.22%. The standard-cell area rose by 2.40% and the worst hold slack decreased to +0.0636 ns. The extracted reports show zero excessive fanout, capacitance or slew across the three measured corners. Setup met the 83.33 ns period with zero reported slack. [See the measured tradeoffs and artifact hashes](../BUILD_HISTORY.md#shorter-control-paths-in-build-15).

## Feedback path in build #14

The timing optimizer added one `sg13cmos5l_dlygate4sd3_1` between each staging bit and its feedback selector in [build #12](https://github.com/shiventaparia/EdgeWeave/actions/runs/49968041651). [Build #14](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970583246) gives these 384 cells explicit names and initial locations. This change leaves the clocks, latch inputs and incoming write-data connections intact. The delay cell implements X = A. Its propagation delay matters for hold timing, and the final three-corner results are the relevant check.

The [CTS audit](https://github.com/shiventaparia/EdgeWeave/actions/runs/49970442251/job/154027103055) verifies every feedback cell type and A0 connection. Each staging register drives two data buffers and one feedback delay. The new initial map has 11,332 named sites, 384 register reset ties and 89 generated control positions. Use Python 3.11 for `asic/remap_store.py` to reproduce the recorded grid choices. In the initial replay using the runner default, two control coordinates differed. With the mapping job's Python 3.11.18, all 89 positions reproduced.

## Regional tree experiment

[Build #13](https://github.com/shiventaparia/EdgeWeave/actions/runs/49863334045) uses 16 banks with 16 words per bank, 24 bits per word and the same APPEND, COMMIT and RUN interface. The FPGA array is unchanged. On the ASIC each staging output drives its own feedback selector and two buffers. Each buffer drives eight latch D inputs. Address and incoming data bits first reach a central driver, split across the two halves of the array, then feed the columns. Local enables and read-select signals are distributed to groups of six lanes. These stages are combinational. There are no extra loader or fetch cycles.

The PC has nine bits so that incrementing 255 can reach 256 and cause a safe stop. A dedicated two-input mux presents zero to each D input during synchronous reset. [Replaying the archived designs](https://github.com/shiventaparia/EdgeWeave/actions/runs/49877593266) showed the same correct word at address zero in builds #10 and #12. At the first falling edge the PC was 000000000 in #10 and x0000000x in #12. The final gates before bits 0 and 8 were NAND2 in #10 and A21O and A22OI respectively in #12. The [reset experiment](https://github.com/shiventaparia/EdgeWeave/actions/runs/49853296828) qualified only the PC inputs in a diagnostic copy. The implementation uses the dedicated reset muxes in the source design.

[The mapping audit](https://github.com/shiventaparia/EdgeWeave/actions/runs/49863012044) measured three loads per staging bit before routing. Build #13 seeded 10,948 named cells, 384 reset ties and 82 additional controls. The final 11,414 locations are starting points. Actual load counts include the effects of routing and antenna repair. The configured fanout limit is eight. The payload exclusion has been removed, and post-global-route repair is enabled. See [build history](../BUILD_HISTORY.md#store-distribution-experiment) for results and limitations.

## Earlier layouts

[Run 49399787010](https://github.com/shiventaparia/EdgeWeave/actions/runs/49399787010) stopped at detailed routing. Metal3 demand was 326,007 against 261,030 available resources after routing adjustments. Global routing reported 89,322 units of overflow across layers. OpenROAD could not connect the guides for _08465_ and _13837_. There were 6,311 flip-flops, 6,183 mux2 cells and 6,294 inserted hold buffers. These aggregate counts identify pressure on routing resources. They do not identify the logical origin of each failing net.

The IHP build retains the 256 x 24-bit store. On the last nibble of APPEND, the engine captures the row and data. An IHP lgcp clock gate opens one row of 24 dlhq latches on the next high phase. The staged data stays stable until another complete APPEND. Even at one accepted request per cycle, COMMIT and RUN must precede the first fetch. Reset invalidates the image, so a pending physical write cannot make a stale image runnable. The FPGA uses the original synchronous array. No pin, host command, cycle count or example changes.

The workflow uses the prepared core with EDGEWEAVE_IHP defined, targets 42% placement density and requires global routing without overflow. CLOCK_PERIOD is 83.33 ns for the declared 12 MHz operating point. The previous template used a 20 ns constraint. Compare slack only at the reported clock period.

## Routing the banked store

[Run 49547709917](https://github.com/shiventaparia/EdgeWeave/actions/runs/49547709917) passed post-CTS repair and stopped at global routing with GRT-0116. [Archived metrics](https://github.com/shiventaparia/EdgeWeave/actions/runs/49580306263) show 92,364 of 103,145 overflow units on Metal3. The last intermediate STA reported 0 ns setup and +0.283445 ns hold worst slack. No final timing or layout resulted.

Each of 16 banks now stages its own 24-bit word. Each staged bit feeds 16 latches instead of 256. The input bus drives the bank registers, and only the addressed bank captures an APPEND. The write phase, capacity and external interface are unchanged. This spends 360 additional flip-flops to give placement more local connections.

The global router reserves 40% on Metal2, 30% on Metal3 and 20% on Metal4. [Build seven](../BUILD_HISTORY.md#7-why-reserve-more-routing-tracks) passed global routing but timed out resolving detailed shorts and spacing violations. The extra reserve on Metal2 and Metal3 tests whether less crowded routing guides help. Metal1 stays outside the signal routing range. Clock tree extra spacing is restricted to root nets. These are planning settings. The build still requires no global overflow and leaves detailed routing, foundry spacing rules, timing checks and precheck enabled.

## Placing the read trees with the storage

[Banking alone](https://github.com/shiventaparia/EdgeWeave/actions/runs/49581113800) increased Metal3 demand to 417,155 against 350,303 available. [Post-CTS placement](https://github.com/shiventaparia/EdgeWeave/actions/runs/49591880631) showed a median horizontal span of 1,147 micrometres per 24-bit word. The bits in one word shared a clock gate but extended across most of the die.

The IHP implementation now uses explicit four-input selectors. Within each bank, four groups of four words feed a final selector per bit. The bottom four PC bits select the word and the upper bits select the bank. The earlier [placement generator](placement.py) gave LibreLane 9,472 starting positions in a four-by-four grid. Each word starts with a 368 micrometre span between its outer latch origins. These are initial positions, not measurements after legalization or routing. The standard detailed placer, clock tree, global router and detailed router still run.

## Placing the write feedback

[Run 49592967672](https://github.com/shiventaparia/EdgeWeave/actions/runs/49592967672) used 8,704 seeds and a 10% Metal3 reserve. It left 1,577 units of horizontal overflow. [Run 49607708701](https://github.com/shiventaparia/EdgeWeave/actions/runs/49607708701) added a named two-input selector for each bank and lane. A low accept signal returns the saved bit to its own register. A high signal captures the incoming bit. Each selector starts one 3.78 micrometre row from its register. The placement generator assigns 384 write selectors and checks for unique starting points. Legalization may move cells.

The write-selector run increased overflow to 6,609. [Comparing input drivers](../BUILD_HISTORY.md#6-why-preserve-the-payload-nets) identified a split before manual placement. Build #10 set RSZ_DONT_TOUCH_RX to `^core[.]payload` to keep those 384 write signals intact. This limited resizing on those nets.

## Keeping reset ties with the registers

The IHP staging registers use an inactive, constant-high reset. OpenROAD creates one tie cell per reset input during repair. Manual placement then moves the registers. [Build eight measurements](../BUILD_HISTORY.md#8-why-move-the-reset-ties) showed that the tie cells could remain hundreds of micrometres away. Build nine added these 384 cells to the placement map, in the same column as each register. The placement generator checks unique locations. The names depend on repair order and must be checked against the DEF when synthesis changes.

## Control placement in build #10

[Build nine](../BUILD_HISTORY.md#9-what-still-crossed-the-array) reduced global overflow by 86.8% relative to build eight. It left 598 overflow units on the horizontal layer. The [placement input](https://github.com/shiventaparia/EdgeWeave/blob/65bade4c2d44f172ef5e872c829d83af14af1af5/asic/control_placement.csv) for build ten selects 209 synthesized gates and 668 buffers or wire repair cells by instance name. Columns index the 96 bit lanes across four banks. Rows index the 80 unseeded row positions across four bank groups. Each four-column by five-row block accepts at most eight new seeds.

The [diagnostic workflow](../.github/workflows/inspect-ihp.yml) can regenerate the placement while the GDS_logs artifact for run 49706462849 remains available. Select that run ID when dispatching the inspector. The final candidate's seed lines contain the instance, column and row. These names and locations depend on the pinned implementation. Recheck them against the pre-placement DEF when changing the netlist or tool versions. A valid coordinate list is only an input to the physical flow.

## Reproduce the functional comparison

Use Icarus 13 and the [IHP model directory](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog) containing sg13cmos5l_udp.v and sg13cmos5l_stdcell.v. From the repository root run

~~~sh
python verify.py --sweep
python verify.py --demo --ihp-cells /path/to/verilog
python prove.py --mutation
~~~

The store test compares external outputs every cycle, checks all 6,144 bits after three complete loads including complementary data, interrupts a pending write with reset and executes a full image. The remaining tests exercise the protocol programs and compare I2C traces. The induction proof abstracts the memory and covers control safety. The comparisons are simulation evidence, not an exhaustive memory proof.

## Area experiment

Local Yosys 0.23, flattened synthesis without ABC followed by dfflibmap and ABC with the same SG13CMOS5L typical Liberty file at 1.20 V and 25 C, gave the following pre-placement totals. Four scan flip-flop expressions were unsupported by this Yosys Liberty reader. Neither resulting design used those scan cells.

| Variant | Mapped cells | Summed cell area in square micrometres |
| --- | ---: | ---: |
| Synchronous array | 24,494 | 503,912 |
| Shared staging, 256 gates and 6,144 latches | 12,504 | 266,722 |
| 16 staging banks, inferred selectors | 13,498 | 291,595 |
| 16 banks with explicit read trees | 11,217 | 319,509 |
| Explicit read trees and write selectors | 10,962 | 319,568 |

The version with explicit write selectors uses 9.6% more mapped area than the inferred banked implementation and 36.6% less than the synchronous implementation. It excludes physical buffers, power distribution and wiring. The 8x4 tile allocation is unchanged. Only the official workflow reports physical routing, setup and hold, precheck and post-layout gate test results.
