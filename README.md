# EdgeWeave | Programmable protocol emulator
Private, AI-assisted **Verilog prototype** with a separate early Python model. UART TX, full-duplex SPI mode 0 and an I²C register-index write followed by a repeated-START one-byte read pass RTL simulation. There is no verified layout, official precheck, board run or fabricated silicon.

## The entry
One deterministic pin engine runs different programs without changing its hardware. The judging demo should start with UART, SPI and I²C, then load an unfamiliar pulse-width protocol into the exact same synthesized image. Pair that with a robustness demo: an externally held clock causes bounded timeout and pin release, rather than a permanent bus hang.

## Reproduce checkpoint 05

Install Python 3.10+ and Icarus Verilog, then run `sh sim/run.sh`. For the test matrix, area comparison and remaining risks, see [CHECKPOINT_05.md](CHECKPOINT_05.md). For host commands and ISA encoding, see [RTL_CHECKPOINT.md](RTL_CHECKPOINT.md).

## Earlier Python model
Run `python3 -m unittest -v` (Python 3.10+, no packages). Tests cover a fixed 8N1 UART byte, SPI mode 0 transmit edges, an abstract I²C ACK clock with external stretching and timeout, rejection of a push-pull high on an open-drain pin, a watchdog limiting a blocked wait, and an extra pulse-width format on the same interpreter.

The model assumes ideal pulled-up inputs and intentionally does **not** model pad delay, push-pull contention, synchronizer latency, metastability, a full I²C transaction, hardware performance, or resource usage. Its tuple programs are illustrative, not assembled binary and not yet suitable as a final ISA specification.

## Architecture and next work
- First map a small fixed-width ISA: masked pin update, pin sample, delay, bounded pin wait, register bit/shift operations, decrement/branch, halt and defined illegal-op behavior. Confirm the exact instruction encoding after sizing the real programs; do not treat the unrolled model as a memory budget.
- One engine first. An atomic output and direction update avoids transient levels on open-drain pins. External pad inputs need synchronizers; document their delay and test phase offsets. A host-independent timeout and watchdog put output enables into the released state; distinguish timeout from contention, which this hardware cannot assume it can detect.
- Load test programs into writable instruction memory via a documented narrow host interface while halted; then verify load/readback and start. Do not put UART/SPI/I²C-specific logic in the RTL datapath. Begin with a small standard-cell RAM and synthesize before choosing its final size; evaluate an IHP macro only if resources require it.
- Expose a bounded set of sample results and fault/status flags. Do not add a large on-chip trace buffer until the flow leaves room; use a simulator and external analyzer for detailed traces.

## Evidence gates
1. **RTL + tests:** clocked core and loader, compare edge traces with a separate protocol checker, assert release on illegal opcode/reset/timeout and open-drain safety. Verify UART RX/TX framing, SPI modes and I²C START/address/data/ACK/STOP separately. Add randomized data and phase checks. Report exact tested coverage, not a blanket compliance claim.
2. **FPGA:** prototype it on the PYNQ-Z2, drive an independently checked peripheral, record logic traces and prove different programs run without rebuilding the bitstream. Verify board pin constraints and signal levels before wiring.
3. **ASIC:** integrate the official CMOS5L template, check area/timing early, pass the official 8×4 flow and precheck, and run gate-level tests. No claims of timing closure, tapeout or fabricated silicon until verified.
4. **Submission + résumé:** reproducible public repo at submission (not published yet), clean ISA docs, assembler and runnable examples, test/coverage evidence, timing/area results, and a short same-bitstream demo. Disclose AI help as requested by the organizer. Track what Shiven personally designs, debugs and measures for accurate résumé bullets.

## Primary sources
- [Jane Street rules and judging](https://blog.janestreet.com/protocol-emulator-asic-competition/)
- [Tiny Tapeout contest and submission checklist](https://www.tinytapeout.com/competitions/jane-street-tt-protocol-emulator/)
- [IHP Verilog template](https://github.com/TinyTapeout/ttihp-verilog-template)
- [RP2040 programmable I/O baseline](https://www.raspberrypi.com/documentation/pico-sdk/hardware.html)

The organizer’s Jan 18, 2027 11:59 pm Anywhere on Earth deadline is Jan 19, 5:29 pm IST. Set a personal submission target before that. AI use is allowed with disclosure. No signup, public sharing, or submission has been performed.
