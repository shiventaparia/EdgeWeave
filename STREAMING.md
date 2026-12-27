# Streaming candidate • decision on 4 January 2027

This branch changes the hardware. Use [the Build 15 demo branch](https://github.com/shiventaparia/EdgeWeave/tree/demo/build15-peripherals)
for existing silicon files. Keep [Build 15 at 79fbef5](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782)
as the submission choice unless the candidate passes all seven layout jobs
by **4 January 2027, 23:59 India time**. Require nonnegative setup and hold at
12 MHz, zero electrical, routing, DRC, antenna and LVS errors, all prechecks,
gate smoke and the routed SPI tests on the same revision. Keep the resulting
artifacts and their commit ID together. A passing RTL test alone cannot
promote this branch. No submission is automatic.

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
