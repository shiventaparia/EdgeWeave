# Frozen-image verification checkpoint

The extra post-freeze program will implement 1-Wire reset/presence and a single externally powered DS18B20 Read ROM transaction, with decoded ROM CRC checked by the host. Do not implement this program or tune RTL for it before freezing the core. An independent capture checker may be developed now; it does not drive the bus or encode the instruction set.

Use one small waveform schema for both simulation and board capture: timestamp, observed pad value, and (where available) host output enable. Compare timing windows to the part datasheet; report capture resolution and calibrate the timestamp baseline. Do not substitute exact simulator cycles for physical timing tolerance. Stamp the build and log the same bitstream hash across program reloads.

The reset/presence checker currently verifies only the reset and presence timings of synthetic waveforms. It reports the first timestamp where a fault can be identified and distinguishes incomplete captures from observed timeouts. Tests mutate boundary timestamps by one nanosecond and remove or stick the presence pulse. No device, RTL, or FPGA waveform has been tested. Physical capture needs a clear host-release reference and separate rise-time characterization.

Implementation decisions: one halted-only loader, initially 64 x 24 bits of program memory, executable only after an explicit valid commit, generic atomic mask/value/OE update, synchronized pin samples, bounded waits, and off-chip traces. Capacity must be measured with assembled examples and actual synthesis; no area claim yet. For Tiny Tapeout, harden the loader/UART slice early under the official CMOS5L template rather than waiting on all protocols.

Source: [DS18B20 datasheet, AC Electrical Characteristics and Fig. 2](https://www.analog.com/media/en/technical-documentation/data-sheets/DS18B20.pdf); [official Tiny Tapeout flow](https://github.com/TinyTapeout/ttihp-verilog-template/blob/main/.github/workflows/gds.yaml).
