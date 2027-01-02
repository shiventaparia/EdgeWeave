# EdgeWeave on a PYNQ-Z2

Use **`edgeweave.bit`** from `build_pynq_verified/` to run a standalone programmable-logic self-test. Requirements: PYNQ-Z2, USB data cable, and Vivado Hardware Manager with cable drivers. No SD card, Pmod, oscilloscope, network, or debug probes are needed. Leave headers disconnected.

## Hardware procedure

1. With power off, select JTAG boot mode and USB power. Connect USB-JTAG, power on, open Vivado Hardware Manager (`Open Target > Auto Connect`), confirm `xc7z020`, and program `edgeweave.bit` with no probes file. Do not program flash.
2. Release both buttons. Observe **LD3 LD2 LD1 LD0**: expect **`0111`**.
   - **LD0**: UART `A6` passed.
   - **LD1**: WAIT timeout passed.
   - **LD2**: SPI `D6` loopback, 42-byte command-`8` readback, and `STREAM` (`9`) full-duplex `0xA5` loopback (with `5` treated as data inside `LOAD_TX`, `RX_VALID` surviving `HALT`, and `POP`) all passed.
   - **LD3**: failure.
3. Hold **BTN0**, press and release **BTN1** while holding **BTN0**, then release **BTN0**. Expect **`1011`** (the internal return wire is forced low during loopback; failure stays latched).
4. With **BTN0** released, press and release **BTN1**. Expect **`0111`** again.

If LEDs stay off, check power, `DONE`, JTAG detection, button release, and the bitstream hash. On unexpected `LD3`: `LD0` off indicates UART/initial-load failure; `1001` indicates timeout-stage failure; `1011` indicates SPI `D6`, readback, or streaming-stage failure.

## What the self-test checks

At nominal 12 MHz, a ROM host drives every nibble across the Tiny Tapeout request/ack interface without resetting between programs: UART `A6` (1,144 driven clocks), a 32-observation WAIT timeout on a permanently low input, SPI `D6` loopback (8 rising edges + both sample nibbles), and the 14-word `STREAM_LOOPBACK` image in `fpga/rom.py` (all 42 command-`8` readback bytes, `STREAM` `0xA5` loopback, `RX_VALID` surviving `HALT`, `POP`, and pin release). Total cycle limit: 32,768. The loopback stays inside the FPGA, so this test does not measure external electrical timing or silicon behavior.

## Build and simulate (Vivado 2022.2)

From the repository root (archive any existing `build_pynq_verified/` first):

```text
mkdir build_pynq_verified
python -B -m fpga.rom build_pynq_verified/commands.mem
vivado -mode batch -source fpga/selftest.tcl -log build_pynq_verified/run.log -nojournal
```

Inspect `timing.rpt`, `route.rpt`, `utilization.rpt`, and `drc.rpt`. On Windows, record the digest with `Get-FileHash build_pynq_verified/edgeweave.bit`.

To simulate the `MMCME2_BASE` 12 MHz board wrapper in `build_pynq_verified/` from a Vivado Windows command prompt:

```bat
xvlog ../rtl/edgeweave.v ../rtl/tt_um_edgeweave.v ../fpga/selftest.v ../fpga/board.v ../fpga/tb_board.v "%XILINX_VIVADO%/data/verilog/src/glbl.v"
xelab -L unisims_ver tb_board glbl -s lab_sim
xsim lab_sim -runall
```

Vivado 2022.2 `xsim` passed `0111`, `1011`, `0111` for the 4-stage self-test, and Icarus Verilog `tb_selftest` additionally passed a forced streaming-stage failure (`1011`) and recovery (`0111`). Hardware execution on a physical PYNQ-Z2 and fresh 4-stage synthesis/timing reports are **not yet measured**. Earlier 3-stage implementation numbers: 779/779 nets routed, 568 LUTs, 250 FFs, 1 RAMB18 (+70.513 ns setup, +0.093 ns hold). Vivado emits `ZPS7-1` because this standalone programmable-logic build omits the PS7 block.

[AMD PYNQ-Z2 pin reference](https://github.com/Xilinx/xup_fpga_vivado_flow/blob/main/source/pynq-z2/lab5/uart_led_pins_pynq.xdc)
