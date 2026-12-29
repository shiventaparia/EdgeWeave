# EdgeWeave V2 streaming

[All seven jobs passed](https://github.com/shiventaparia/EdgeWeave/actions/runs/52092627488)
on `74e3994`. V2 is the submission design. [Build 15](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782)
is the archived fallback and lacks the streaming interface. The [verification record](results/v2.md)
identifies the V2 layout, netlist and precheck reports.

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

Keep exclusive control of the adapter. The helper checks busy and status before both TX nibbles. V2 lacks an atomic command and payload transfer. If the engine stops after a check, or a command is interrupted, reset and reload. A STOP nibble inside LOAD_TX is data. Cleanup only attempts STOP for a busy engine outside a partial TX frame and preserves the original exception.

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
the v2 ASIC PC against the v2 behavioral controller. It excludes idle
LOAD_TX, which the induction proof shows is unreachable. The old wrapper
comparison now accounts for the two formerly reserved output bits.

The proofs use `ADDR_BITS == 8`. The PC can jump past the image before status 5, but never exceeds 256. Executing a masked TOGGLE in STREAM must stop with status 3 and release the lanes. The proof checks TX byte stability and shift transitions. A halt may retain bits or a queued byte, and BEGIN may clear streaming while retaining TX state. Reset or a fresh start clears the valid flag and bit count. After COMMIT the readback cursor is 0–2 until execution sets it to 3. It can remain 3 after HALT.

## Physical placement

[First streaming revision with passing regression](https://github.com/shiventaparia/EdgeWeave/actions/runs/51929380308)
stopped at manual placement. V2 renumbered synthesis cells. On the repaired
DEF from stage 32, all 384 staging reset inputs now connect to ties starting
at suffix 233. The checked-in 168 combinational placements come from
projecting that net graph onto the bank grid. A further nine placements group buffer
`_4119_` with its eight sinks. In [run 51930765451](https://github.com/shiventaparia/EdgeWeave/actions/runs/51930765451)
an antenna diode on that wire raised fanout to nine against a limit of
eight. The electrical audit now fails on violations in any corner.

The 11,893 placement names
and coordinates were checked against this snapshot. Estimated peak cuts
fell from 703 to 607. This estimate does not establish routability.

To audit, extract the stage 32 DEF from GDS_logs, then run
`python asic/remap_store.py path/to/tt_um_edgeweave.def --check`.
The seed list is printed in CSV column order after the word `seed`.
Recompute after RTL, toolchain or synthesis changes.

Grouping the nine cells fixed fanout. The [next run](https://github.com/shiventaparia/EdgeWeave/actions/runs/52073616844)
failed the stricter audit with one Metal2 antenna violation on bank 14,
lane 2. Moving the input mux seed 8 µm changed the route. The
[verified V2 layout](results/v2.md) passed both checks with the original
fanout limit of eight.
