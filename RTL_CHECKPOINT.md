# EdgeWeave RTL interface (v1)

The Python model is an earlier architecture sketch, not a lockstep reference. See CHECKPOINT_05.md for verified RTL and local mapping results, and what remains unverified.

## Run
From the edgeweave directory:
```sh
python3 -m unittest -v
python3 assemble.py examples/uart_a6.ew > sim/uart_a6.hex
iverilog -g2012 -Wall -s tb -o /tmp/edgeweave.vvp rtl/*.v sim/tb.v
vvp /tmp/edgeweave.vvp
```
The testbench dumps edgeweave.vcd. The UART simulation clock is 100 MHz for convenient timestamps; the test checks the 104-clocks-per-bit relationship, not FPGA clock speed or baud. At a proposed 12 MHz, 104 clocks corresponds to 115384.6 baud, about 0.16% fast. The test sends one byte (A6), and neither UART receive nor hardware performance is claimed.

## Host interface
Apply active-low reset across clock edges. Hold request low during reset. Present a nibble before toggling request, then keep it stable until the matching acknowledgment, which says the nibble was observed, not that every command was accepted. Request and pin samples each go through two flops; the nibble is bundled data, not independently synchronized. Observe the hold contract and verify timing on target hardware.

Stopped commands: 0 begin an image (invalidates previous image); 1 append, then six data nibbles MSB first; 2 commit a nonempty image; 3 execute; 4 set open-drain mask with two MSB-first nibbles; 5 stop. Up to 256 words in the default build; the legacy regression also runs a 64-word instance. Reset discards validity, so host must reload; while busy all commands except stop are ignored. A truncated frame requires reset; a nibble lost by a compliant host is not expected, and the prototype has no CRC. Commands and data are read as nibbles, not bytes.

Status: 0 idle/running without error; 1 normal HALT; 2 wait timeout; 3 illegal active high on an open-drain pin; 4 watchdog; 5 invalid instruction/address; 6 invalid host command/state; 7 host stop; 8 program-selected software error halt. Every termination releases pins. Use an idle pull-up when a line should stay high electrically after stopping.

## ISA
24-bit words, opcode in bits 23:20. One instruction execution edge unless delayed.
- 0 HALT: bit 0 selects normal (0) or software-error (1) termination; other low bits are reserved.
- 1 DRIVE: bits 15:8 output enable, 7:0 value. Same-edge update of both registers. Enabled high on an open-drain lane fails closed.
- 2 DELAY: unsigned 16-bit number; stalls for max(0,N−1) extra clocks. DRIVE followed by DELAY N (N≥1) then DRIVE produces edges N+1 clocks apart.
- 3 WAIT: pin 19:17, desired level bit 16, observations 15:0 (nonzero). A matching synchronized input on the final allowed observation wins over timeout; abort/watchdog have priority.
- 4 SAMPLE: pin 19:17, shifts sampled bit into LSB of the rolling 8-bit sample register.
- 5 COUNT: initializes 8-bit loop count.
- 6 LOOP: branch to address 7:0 if count > 1 and decrement; otherwise clears count and falls through.
- 7 JPIN / JSAMPLE: if the observed value equals bit 16, branch to 7:0. Bit 8 = 0 selects the synchronized input at pin 19:17; bit 8 = 1 selects the last captured SAMPLE bit. Otherwise fall through. This lets a program choose after a pin has already been released or a clock has changed.
- 8 JMP: unconditional branch to address 7:0.
- Other opcodes fail closed. Going past committed length also fails closed.

Tiny Tapeout candidate wrapper pin mapping is in rtl/tt_um_edgeweave.v. The main regression tests the engine via its host pins; the wrapper is separately elaborated, not physically validated. PYNQ and RP2350 hosts are not yet implemented.

## Next
Run official CMOS5L layout/precheck, audit signal and host timing, and expand verification using gate-level traces. If the mapped size makes routing difficult, improve software density before freezing the ISA. Keep the independent fourth protocol out until after freeze.

AI assistance generated and iterated on the code, tests and documentation. For future submission, update this disclosure and log verified human-authored design work and independent hardware measurements separately.
