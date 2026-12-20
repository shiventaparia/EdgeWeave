# 1-Wire on the frozen EdgeWeave design

This extension changes **firmware and verification only**. Lane 0 first
sends UART `0xA6` in push-pull mode. After it goes idle, the host loads
an 81-word image, sets the lane 0 open-drain mask, commits it and starts
the engine. The test never resets the chip between the protocols.

```sh
python verify.py --onewire
python verify.py --onewire --vcd onewire.vcd
python verify.py
```

Python 3.10+ and Icarus Verilog are required. The fast demo covers six
representative bytes; the full RTL regression checks every possible
one-byte reply. Both use a separate target model that measures the
reset and slot widths, decodes the controller's writes and replies
with varied timing. It cannot read the DUT's program counter or registers.
The host reads status and data through the public nibble interface.

## On the wire

The example follows the standard-speed timing of the
[DS18B20 data sheet](https://www.analog.com/media/en/technical-documentation/data-sheets/ds18b20.pdf#page=15).
It models a single, externally powered target and reads only the first
scratchpad byte. `CC` is Skip ROM; `BE` is Read Scratchpad. This example
does not start a temperature conversion, perform ROM discovery, read
the full scratchpad, verify a CRC, or implement a strong pull-up.

| Phase | Program at 12 MHz |
| --- | --- |
| Reset | Drive low for 6,000 clocks (500 µs), then release. |
| Presence | Let the input synchronizer see the release, then wait for low and high with separate bounded waits. |
| Writes | Send the command bytes LSB first. Low pulses are 72 or 744 clocks (6 or 62 µs) in 840-clock slots (70 µs). |
| Reads | Drive low for 72 clocks; release and sample near 13 µs. Repeat eight times. |
| Return | The first bit moves toward the sample register's MSB. The host reverses the bit order to reconstruct the byte. |

For a manual load, `python assemble.py examples/onewire_read.ew --host 0x01`
emits the host image and open-drain setup. See the
[host protocol and pinout](RTL_CHECKPOINT.md). A physical open-drain bus
needs a pull-up; the simulation uses ideal digital levels and does not
model rise time, capacitance, voltage or pad delays.

## What the checks catch

- Missing presence, low before reset, and stuck-low presence each return
  timeout with the output released; a clean retry succeeds without reload.
- Reducing the post-reset settle delay makes the synchronizer report the
  master's own low before it reports release. That falsely satisfies the
  low/high pair. The monitor catches the first command sent too early
  after the target's real presence pulse.
- Moving the read sample earlier while keeping the total slot length
  unchanged returns a wrong byte. The bench catches the mismatch.

In the VCD, view `oe[0]` (controller enable), `target_low` (target pulling
low), `dq` (observed bus) and `busy`. After the UART burst and program
load, the first long low on DQ is reset; the next low comes from the
target with controller OE clear. One 10 ns VCD clock represents **one
12 MHz engine tick**; read the durations as cycles, not hardware nanoseconds.

## Replaying the routed build

The six-byte demo, the three fault cases and recovery also passed a
functional gate simulation of the [archived build #15 package](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/artifacts/17090921847).
The archive identifies source `79fbef546788a34598612b1a79b68fc13a7677db`.
The extracted wrapper netlist matched the [published checksum](BUILD_HISTORY.md#shorter-control-paths-in-build-15).
No new layout was generated.

To reproduce, combine the pinned IHP cell models (with the `FUNCTIONAL`
and `SIM` macros) and the routed wrapper netlist as in the
[routed regression workflow](.github/workflows/routed-pins.yml). Then run:

```sh
python verify.py --onewire --netlist design.v
```

The routed run uses functional cell models without delay annotation. It
does not establish analog timing, positive setup margin, FPGA behavior
or silicon interoperability. The 256-byte sweep and intentional firmware
mutations are RTL results, not claims about the six-byte gate run.
