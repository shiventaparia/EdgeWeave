# Optional VIO and ILA debug design

For the standalone demonstration use [the PYNQ-Z2 lab guide](LAB.md). The [ASIC layout experiments](../BUILD_HISTORY.md) use a different program store. This page covers the debug wrapper.

For the tested standalone build and button sequence, start with [LAB.md](LAB.md). The instructions below concern a separate unbuilt debug design.

Requires a PYNQ-Z2, its power connection and USB-JTAG, plus Vivado with the Zynq-7000 parts and hardware drivers. No Linux image, microSD, external probes, sensors or PMOD wiring. Only the reference clock pin is constrained. Confirm board availability, board identity and Vivado version before using. This tests internal nodes, not pad timing or electrical behavior.

1. From this package root, run `vivado -mode batch -source fpga/build.tcl`. Inspect the actual timing report and all implementation errors before proceeding. This prototype uses the 125 MHz reference directly; negative timing slack is a failure. If timing fails, record the result and change the wrapper clock through a supported clocking IP before repeating, then recalculate programs and capture depth.
2. Open hardware manager, select the actual target, set .bit and .ltx, and program once. Save the SHA-256 of that .bit and the timing report. A digest identifies the file but does not prove which bitstream ran; retain the hardware log and do not reprogram between traces.
3. In VIO, set probe_out0 to zero (request low, reset asserted), then set 0x20 to release reset. After each new nibble, write the nibble in bits 3:0 while holding bits 4 and 5 unchanged, then toggle request bit 4 as a separate write. Keep data stable until VIO probe_in0 bit 5 matches the new request. Bit 4 of probe_in0 is busy; bits 3:0 are status. Bound each wait and reset on any unacknowledged transfer. Fixture input is bits 13:6 of probe_out0 and may stay zero for these two examples.
4. Assemble `python3 assemble.py fpga/pulse_lane1.ew > pulse.hex`, then `python3 fpga/host_nibbles.py pulse.hex`. Send its first line, arm the ILA for busy rising (probe0 bit 4), and only then send hex nibble 3. CSV A should show lane 1 driven high for 800 clock periods and subsequently released on halt. Record output value (probe1) and output-enable (probe2) separately.
5. Without reprogramming, repeat with `fpga/uart_a6_125m.ew`. CSV B should show lane 0 driving idle high then one 8N1 frame decoding to A6 at bit midpoints, 1085 clocks per bit. Use ILA depth 16384 and trigger position no later than 1024; do not undersample. Status should reach 1 and OE should return to zero. Clock frequency is nominal until measured.
6. Deliver both CSVs with probe names, bitstream hash, timing report, tool version, and your exact contribution. Use `Get-FileHash -Algorithm SHA256 path-to-bitstream` on Windows. Do not call this FPGA proof until it actually runs; electrical validation would need a separate constrained PMOD/pad measurement.

Sources: [AMD PYNQ-Z2 resources](https://www.amd.com/en/corporate/university-program/aup-boards/pynq-z2.html), [AMD board XDC example](https://github.com/Xilinx/xup_fpga_vivado_flow/blob/main/source/pynq-z2/lab5/uart_led_pins_pynq.xdc), [Vivado VIO](https://docs.amd.com/r/2022.1-English/ug912-vivado-properties/HW_VIO). Build Tcl is a first-pass draft because no Vivado installation was available here.

## Reproduce the preliminary simulation
From the package root, on a Unix-like shell with Icarus Verilog:
```sh
python3 assemble.py fpga/pulse_lane1.ew > /tmp/edge-pulse.hex
python3 assemble.py fpga/uart_a6_125m.ew > /tmp/edge-uart.hex
iverilog -g2012 -Wall -s tb_wrapper -o /tmp/edge-wrapper.vvp rtl/*.v fpga/pynq_demo.v fpga/tb_wrapper.v
vvp /tmp/edge-wrapper.vvp
```
Icarus 11.0 passed 800-clock pulse, sampled UART A6 at 1085 clocks/bit, and safe halted OE in the same wrapper instance. The VIO and ILA are stubbed in simulation; neither vendor IP nor Vivado/place-and-route was tested. Use the actual FPGA build and traces for real evidence.
