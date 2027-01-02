# EdgeWeave V3 streaming

V3 preserves the V2 instruction set and makes a late TX frame safe to finish. The [recovery test](experiments/v3_tx/) forces HALT one clock before the TX header acknowledgment. The [V3 verification record](experiments/v3_tx/asic.md) covers the routed implementation. [V2 remains archived](https://github.com/shiventaparia/EdgeWeave/tree/archive/v2).

## Reproduce the 16-byte challenge

```sh
python stream.py
python stream.py --emit 16 > frame.ew
python assemble.py frame.ew --host 0
python stream.py --emit 0 > repeat.ew
iverilog -g2012 -s tb_service -o service.vvp rtl/edgeweave.v sim/tb_service.v
vvp service.vvp
```

[stream.py](stream.py) emits a 66-word SPI mode 0 controller. The eight
bits are unrolled and the single loop counter counts bytes. CS stays low
for all 128 rising edges. SCK is high for 12 engine clocks and normally low
for 12. Publishing, looping and host stalls extend the low phase between
bytes. Use a target that tolerates pauses. A 12 MHz engine therefore has
a 500 kHz burst clock. This is not an uninterrupted 500 kHz data rate.

The [bench](sim/tb_stream.v) checks every MOSI bit and all 16 returned bytes
twice with different payloads on one firmware load. A slow consumer holds
a pending byte for 300 ticks. Tests also check all 768 bytes of a full-size
image, a read past the end, final drain after HALT, abort and open-drain
rejection. [Local results](results/stream.txt) distinguish generic synthesis
and functional IHP latches from routed evidence.

## Replay the Tiny Tapeout host

From the repository root with Python 3.10+ and Icarus Verilog, run

```sh
python tt_replay.py --inject-fault
```

The [replay](tt_replay.py) runs the [board example](examples/tt_demo_spi16.py) under CPython with a simulated board. The driver loads 66 words, checks 198 bytes by readback and sends `00 … 0F` and `0F … 00` without reloading. In this test MISO inverts MOSI while CS is low, so the replies are `FF … F0` and `F0 … FF`. The host then loses an ACK after the high TX nibble of a separate transfer. Reset and reload recover a third 16-byte exchange with both nibbles varying.

The [Verilog bench](sim/tb_tt_host.v) replays the driver's reset and input pins. It derives MISO from the device's own MOSI, checks all 24 output and enable bits against the [cycle model](isa_model.py) each clock, and decodes MOSI independently at rising SCK edges. It requires three sets of 128 bits, one aborted transfer with zero SCK edges, and released pins at the end. `--inject-fault` separately flips the first expected ACK. The comparison must reject it at cycle 25 (zero-based).

With Icarus 13 and the [pinned models and main ZIP](I2C_PAIR.md#reproduce-the-simulation), run

```sh
python tt_replay.py --ihp-cells ew-models --package tt_submission.zip --inject-fault
```

The behavioral RTL, prepared IHP latch implementation and archived V3 functional netlist each matched **36,964 clocks**. Fast CI checks the first two. The package option verifies the model and netlist hashes before routed replay. Board accesses take a fixed number of simulated clocks. This test does not measure MicroPython speed, validate the physical board or apply SDF delays.

## Host interface

Use [stream_host.py](stream_host.py) with an adapter implementing the
[request/acknowledge handshake](RTL_CHECKPOINT.md). On each transaction
preserve the request level until the data settles. Bound waits. Read both
nibbles before POP. Only issue TX when ready. Reset and reload if a frame
is truncated. Recheck busy before a new command. A receiver can use
SAMPLE eight times followed by PUBLISH and JMP in a loop. Use a source
that can pause between bytes, since this is one byte of buffering in each
direction plus the working shift registers.

```python
from assemble import assemble
from stream import spi_stream
from stream_host import load_verified, exchange16

load_verified(io, assemble(spi_stream(16)))
first = exchange16(io, range(16))
second = exchange16(io, reversed(range(16)))
```

`load_verified(io, words, od=0)` validates the image and mask before traffic. BEGIN clears sticky status before setting the mask. A busy engine, failed handshake, rejected APPEND, failed COMMIT or mismatched byte stops the transfer. Use `exchange(io, payload, timeout=1.0)` with a program that sends and receives exactly that many bytes. The optional `sleep` callable takes the idle poll interval in seconds. Both exchange helpers default to polling without a sleep.

Keep exclusive control of the adapter. TX ready can change between observation and acknowledgment. Command `6` always consumes two subsequent transfers. When accepted, they form the byte, high nibble first. When rejected or interrupted by engine termination, any outstanding payload is discarded. Even `5` (STOP) counts as data. A host that previously probed with a lone `6` must change.

A low-level driver can finish a known frame and read status. The Python helper checks busy and status before both nibbles and raises on interruption. After a possible partial transfer, reset and reload before reusing it. Both Python helpers attempt STOP only when busy at a confirmed command boundary. A failed STREAM, POP or TX handshake leaves the request state uncertain. Cleanup preserves the original exception and sends nothing in that case.

The [board adapter](tt_host.py) holds the last nibble and request after an ACK timeout. Reads also change input pins, so the adapter blocks both reads and commands until reset. Call `host.reset_and_reload(words, od=mask)` to assert reset before clearing the request, check idle outputs, reload the image and verify readback. After a confirmed header followed by an interrupted payload, reset even if no ACK timed out.

RUN 3 retains the fixed watchdog and rejects opcodes 9–B. STREAM 9 renews
the budget only when a pending RX byte is consumed during execution.
With no traffic the watchdog still releases the pins after 100 ms.
Continuous operation requires servicing the engine, including during long
idle periods through firmware heartbeat publications or host restart.
There is no nested hardware loop stack.

## Formal checks

Run `python prove.py --mutation` with native Yosys. An induction proof
with arbitrary fetch data checks the pad rules, parser states, stalled RX
data, watchdog refresh and stop priorities. The guard-removal mutation must
produce a counterexample. The store miter compares latch inputs, enables,
payload and read paths against revision 65bade4. It separately compares
the V3 ASIC PC against the V3 behavioral controller. It excludes idle
LOAD_TX, which the induction proof shows is unreachable. The old wrapper
comparison now accounts for the two formerly reserved output bits.

The proofs use `ADDR_BITS == 8`. The PC can jump past the image before status 5, but never exceeds 256. Executing a masked TOGGLE in STREAM must stop with status 3 and release the lanes. The proof checks TX byte stability and shift transitions. A halt may retain bits or a queued byte, and BEGIN may clear streaming while retaining TX state. Reset or a fresh start clears the valid flag and bit count. After COMMIT the readback cursor is 0–2 until execution sets it to 3. It can remain 3 after HALT.

## Physical placement

The V3 post-repair graph contains 11,332 named memory sites, 384 reset ties beginning at suffix 234 and 184 selected control placements. The planner checks the feedback delays and tie wiring before selecting bounded groups of control cells. For example, keeping eight loads near their buffer limits exposure to an antenna repair that could add a ninth load. The fanout limit remains eight.

To reproduce the placement audit, extract the `OpenROAD.RepairDesignPostGPL` DEF from the matching GDS logs and run `python asic/remap_store.py path/to/tt_um_edgeweave.def --check`. Every one of the 11,900 names and coordinates must agree. The [historical V2 placement study](https://github.com/shiventaparia/EdgeWeave/blob/archive/v2/STREAMING.md#physical-placement) explains why placement numbers cannot be reused across revisions.
