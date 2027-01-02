# Optional VIO and ILA debug wrapper

For the standalone self-test, see [LAB.md](LAB.md). This page documents a separate, unbuilt Vivado VIO/ILA debug wrapper (`fpga/pynq_demo.v`). The ASIC layout experiments use a different latch-based program store; see [BUILD_HISTORY.md](../BUILD_HISTORY.md).

Requirements: PYNQ-Z2, USB-JTAG, and Vivado with Zynq-7000 support. No microSD card, external probes, sensors, or Pmod wiring are required. Only the reference clock pin is constrained, so this design checks internal signals rather than pad timing or electrical behavior.

1. From the repository root, run `vivado -mode batch -source fpga/build.tcl`. Inspect `timing.txt` and all implementation errors. `build.tcl` connects the 125 MHz board clock directly (unlike `selftest.tcl` and `sensor.tcl`, which use a 12 MHz MMCM); negative setup slack is a failure and requires switching to a supported clocking IP and recalculating programs and capture depth.
2. In Hardware Manager, program the target once with `.bit` and `edgeweave.ltx`. Save the bitstream SHA-256 (`Get-FileHash -Algorithm SHA256 path-to-bitstream` on Windows), timing report, and hardware log.
3. In VIO, set `probe_out0` to `0x00` (request low, reset asserted), then `0x20` to release reset. For each nibble, write bits `3:0` while holding bits `4` and `5` unchanged, then toggle request bit `4` as a separate write and hold until `probe_in0[5]` matches. `probe_in0[4]` is `busy`; `probe_in0[3:0]` is `status`. Fixture input is `probe_out0[13:6]` (may remain `0`).
4. Run `python3 assemble.py fpga/pulse_lane1.ew > pulse.hex` and `python3 fpga/host_nibbles.py pulse.hex`. Load the first line, arm the ILA on `busy` rising (`probe0[4]`), then send `3`. Expect lane 1 high for 800 clock periods, then released on halt. Record `probe1` (value) and `probe2` (output enable) separately.
5. Repeat without reprogramming using `fpga/uart_a6_125m.ew` (ILA depth 16,384, trigger ≤ 1,024). Expect an 8N1 frame decoding to `A6` at bit midpoints (1,085 clocks/bit), status `1`, and `oe == 0`.

Sources: [AMD PYNQ-Z2 resources](https://www.amd.com/en/corporate/university-program/aup-boards/pynq-z2.html), [AMD board XDC example](https://github.com/Xilinx/xup_fpga_vivado_flow/blob/main/source/pynq-z2/lab5/uart_led_pins_pynq.xdc), [Vivado VIO](https://docs.amd.com/r/2022.1-English/ug912-vivado-properties/HW_VIO). `fpga/build.tcl` has not been built in Vivado; hardware execution is **not yet measured**.

## Preliminary simulation

From the repository root with Icarus Verilog:

```sh
python3 assemble.py fpga/pulse_lane1.ew > /tmp/edge-pulse.hex
python3 assemble.py fpga/uart_a6_125m.ew > /tmp/edge-uart.hex
iverilog -g2012 -Wall -s tb_wrapper -o /tmp/edge-wrapper.vvp rtl/*.v fpga/pynq_demo.v fpga/tb_wrapper.v
vvp /tmp/edge-wrapper.vvp
```

The VIO and ILA modules are stubbed in simulation; vendor IP, Vivado place-and-route, and board traces are **not yet measured**.
