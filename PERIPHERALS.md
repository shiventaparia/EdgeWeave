# SPI ID and pixel lab

Run `python peripherals.py` from the repository root with Python 3.10+
and Icarus. See the [V3 routed results](experiments/v3_tx/asic.md). For the historical [Build 15 replay](results/build15.txt) use Icarus 13
and `--netlist /path/to/functional.v` with the functional IHP cell models
and the routed wrapper concatenated as in the layout workflow. Timing
checks are disabled in those models. The [physical report](BUILD_HISTORY.md)
is the separate 12 MHz check. It has zero worst setup slack.

| Program | Host command to emit assembly | At 12 MHz |
|---|---|---|
| Peripheral | `python peripherals.py --emit target` | Mode 0. Tested at 12, 15 and 18 clocks per half-cycle |
| Pixel | `python peripherals.py --emit pixel --grb 0x108004` | 800 kbit/s, MSB first, green/red/blue |
| Controller | `python peripherals.py --emit sensor` | Mode 0, 500 kHz, 16 clocks under one select |

Save the output as a text file and use `python assemble.py file.ew --host 0`.
Issue RUN after the load. The two SPI programs use lanes 0 MOSI, 1 MISO,
2 SCK and 3 active-low select. Wire like names together and share ground.
Arm the peripheral first with select high and clock low, then start the
controller within 200 µs. The peripheral checks D0 and drives 60 on the
second byte. It models only the chip ID register. Keep select asserted for
the full frame. It polls select at the boundaries and cannot instantly
release MISO on early deselect. Use a dedicated bus. An incorrect command
gives status 8 and a stalled clock gives 2. The bench checks three ticks
of setup and stable data throughout the high phase for each reply bit.

The pixel uses lane 0, with 4/11 clocks high/low for zero and 10/5 for one.
The two 3,600-clock low intervals last 300 µs each. Use a pull-down for
idle after halt and a level shifter appropriate to the LED supply.
Check pulse windows against the exact LED revision before connecting.
The test checks all 24 bit cells and both resets.

## Physical test still required

Use a PYNQ-Z2, a 3.3 V-compatible four-wire SPI BME280 breakout and a logic
analyser. Check the [board constraints](https://github.com/WoodsTechnicalSolutions/pynq-z2/blob/main/pynq_z2.xdc)
and [sensor data sheet](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf).
With power off, connect common ground, compatible sensor power, JA1/Y18
to SDI, JA2/Y19 to SDO, JA3/Y16 to SCK and JA4/Y17 to CSB. Verify the
breakout's SPI configuration and CS pull-up. Avoid conflicting PYNQ overlays.

1. Run `python sensor_rom.py` and `vivado -mode batch -source fpga/sensor.tcl`.
   Inspect timing, unconstrained paths, routing and DRC in `build_pynq_sensor`.
   Internal slack alone does not verify external pad delays.
2. Load the bitstream through Vivado Hardware Manager. BTN1 resets the loader.
   LED0 indicates reset released, LED1 busy, LED2 ID matched and LED3 failure.
   The loader repeats every roughly 100 ms after a 10 ms startup delay.
3. Capture all four signals at ≥20 MS/s, trigger on falling CSB. Expect
   D0 00 on MOSI, 60 in the second MISO byte, 16 rising edges, 1 µs high
   and low. Save raw traces, decoded CSV, board and sensor revisions,
   instrument settings, timing report and bitstream SHA-256. Repeat with
   a different ID to show rejection. No board measurements are claimed.

The [loader simulation](results/loader.txt) uses a model that replies
60 then 58. To repeat with the FPGA toolchain independent of Vivado, run
`python sensor_rom.py`, then
`iverilog -g2012 -s tb_sensor -o build_pynq_sensor/test rtl/*.v fpga/sensor.v sim/tb_sensor.v`
and `(cd build_pynq_sensor && vvp test)`.
