# EdgeWeave IHP program store

[Run 49399787010](https://github.com/shiventaparia/EdgeWeave/actions/runs/49399787010) stopped at detailed routing. Metal3 demand was 326,007 against 261,030 available resources after routing adjustments. Global routing reported 89,322 units of overflow across layers. OpenROAD could not connect the guides for _08465_ and _13837_. There were 6,311 flip-flops, 6,183 mux2 cells and 6,294 inserted hold buffers. These aggregate counts identify pressure on routing resources. They do not identify the logical origin of each failing net.

The IHP build retains the 256 x 24-bit store. On the last nibble of APPEND, the engine captures the row and data. An IHP lgcp clock gate opens one row of 24 dlhq latches on the next high phase. The staged data stays stable until another complete APPEND. Even at one accepted request per cycle, COMMIT and RUN must precede the first fetch. Reset invalidates the image, so a pending physical write cannot make a stale image runnable. The FPGA uses the original synchronous array. No pin, host command, cycle count or example changes.

The workflow uses the prepared core with EDGEWEAVE_IHP defined, targets 42% placement density and requires global routing without overflow. CLOCK_PERIOD is 83.33 ns for the declared 12 MHz operating point. The previous template used a 20 ns constraint. Compare slack only at the reported clock period.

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
| 256 gates and 6,144 latches | 12,504 | 266,722 |

This is a local 47.1% reduction in summed cell area. It excludes physical buffers, power distribution and wiring. The 8x4 tile allocation is unchanged. Only the official workflow reports physical routing, setup and hold, precheck and post-layout gate test results.
