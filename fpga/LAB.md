# EdgeWeave on a PYNQ-Z2

Use **edgeweave.bit** from the lab kit or from `build_pynq_verified/`. This is a standalone programmable-logic test. Bring a USB data cable, a PYNQ-Z2 and a laptop with Vivado Hardware Manager and cable drivers. No SD card, Pmod, oscilloscope, network or debug probes are required. Leave the headers disconnected.

## Record a single uninterrupted take

1. With power off, use the board's JTAG boot setting and appropriate power selection. Connect USB-JTAG, power up and open Hardware Manager. Use Open Target > Auto Connect. Confirm the target board and xc7z020 device, then Program Device with edgeweave.bit. Leave the probes file empty. Record the hardware log, board model and file SHA-256. Do not program flash.
2. Release both buttons. Look at the **four single LEDs**, in order **LD3 LD2 LD1 LD0**. Expect **0111**. LD0 confirms UART `A6`. LD1 confirms the expected WAIT timeout. LD2 confirms SPI `D6` loopback, 42-byte command-`8` readback, and `STREAM` (`9`) full-duplex `0xA5` loopback (including `5` treated as data inside `LOAD_TX`, `RX_VALID` surviving `HALT`, and `POP`). LD3 indicates failure.
3. Hold BTN0 down, press and release BTN1 while still holding BTN0, then let go of BTN0. Expect **1011**. The internal return wire was forced low for this run. The SPI output byte still had to pass the transmit check before readback. The failed result stays visible.
4. With BTN0 up, press and release BTN1. Expect **0111** again. Keep the board and Hardware Manager visible throughout. Each press of BTN1 resets the fixture and the core. Within each run all four images load without another reset or FPGA reconfiguration.

If the LEDs stay off, check power, DONE, JTAG detection, button release and the bitstream hash. If LD3 is on unexpectedly, record the full pattern before a retry. LD0 off means UART or initial loading failed. `1001` localizes failure to the timeout stage. `1011` localizes failure to the SPI `D6`, readback, or streaming stage. A single LED pattern cannot diagnose every fault.

**Day 1** Capture the three patterns, a photo of the board and the programming log. Record any failure exactly. **Day 2** Repeat from cold power with the same file and have the teammate reproduce the sequence. Keep a record of actual observations separate from predictions.

## What the lights mean

At nominal 12 MHz, a ROM host sends each nibble through the Tiny Tapeout request/ack interface. It loads the UART `A6` example, a 32-observation WAIT for a permanently low input to go high, the SPI `D6` example, and a 14-word streaming SPI loopback image (`STREAM_LOOPBACK` in `fpga/rom.py`). An independent checker tests UART output and enable on every one of 1,144 driven clocks, the timeout status and duration, eight SPI rising edges with the expected MOSI byte, both nibbles of the returned sample, all 42 readback bytes via command `8`, `STREAM` (`9`) with TX byte `0xA5`, `RX_VALID` surviving `HALT`, `POP` (`7`), and release at termination. The complete run has a 32,768-cycle limit. The return path stays inside the FPGA. This experiment cannot establish external electrical timing or silicon operation.

## Reproduce from repository root

Use Vivado 2022.2 with Zynq-7000 support and Python 3.10+. Archive any existing build_pynq_verified directory before starting. From a Vivado command shell run

~~~text
mkdir build_pynq_verified
python -B -m fpga.rom build_pynq_verified/commands.mem
vivado -mode batch -source fpga/selftest.tcl -log build_pynq_verified/run.log -nojournal
~~~

Stop on any error. Inspect timing.rpt, route.rpt, utilization.rpt and drc.rpt. On Windows run Get-FileHash build_pynq_verified/edgeweave.bit. Generated file timestamps can change the digest. To exercise the board model before touching hardware, run these commands in build_pynq_verified from a Vivado Windows command prompt.

~~~bat
xvlog ../rtl/edgeweave.v ../rtl/tt_um_edgeweave.v ../fpga/selftest.v ../fpga/board.v ../fpga/tb_board.v "%XILINX_VIVADO%/data/verilog/src/glbl.v"
xelab -L unisims_ver tb_board glbl -s lab_sim
xsim lab_sim -runall
~~~

The earlier 3-stage implementation routed 779/779 nets, used 568 slice LUTs, 250 registers and one RAMB18 (+70.513 ns setup, +0.093 ns hold). Re-measure utilization and timing after rebuilding the 4-stage self-test (`fpga/selftest.tcl`) — hardware execution on PYNQ-Z2 is **not yet measured**. Vivado issues DRC warning `ZPS7-1` because this standalone programmable-logic design uses the board oscillator and JTAG without configuring the PS7 block.

[AMD PYNQ-Z2 pin reference](https://github.com/Xilinx/xup_fpga_vivado_flow/blob/main/source/pynq-z2/lab5/uart_led_pins_pynq.xdc)
