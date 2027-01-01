# EdgeWeave | When the right byte arrives on the wrong clock

[Jane Street Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/) · [V3 verification](experiments/v3_tx/asic.md) · [Reproduce the experiment](REPLAY.md)

Two I²C programs read the same register. Both return `0x4C`, finish on the same cycle and report success. One releases the clock a tick late. How would a test catch it?

We built EdgeWeave to let software decide exactly when eight pins drive, release and sample a bus. That makes the timing of a program part of its observable behavior. A decoder that checks only the returned byte misses a change a real peripheral can see.

## What if the other end runs EdgeWeave too?

After layout we replaced the simulated I²C device with a second copy of the same routed design. We loaded the existing 202-word controller into one copy and a new [100-word target](examples/i2c_target.ew) into the other. They share two open-drain wires and run on slightly different clocks. The testbench hosts have no connection to the bus drivers.

The controller asks for register `19`. The target publishes that number to its host. The host answers `B5` on the first read and `4C` on the next, without changing either program. On the second read we deliberately make the host late.

![Controller releases SCL before the target, stretching the low phase by 146 clocks](results/i2c-pair.svg)

The target turns a stalled instruction into clock stretching. It pulls SCL low and executes `shiftout`. If the mailbox is empty the instruction stalls, preserving the pin enables. When the byte arrives, a [short local jumper](I2C_PAIR.md#why-a-jumper) lets firmware turn each push-pull bit into either a pull-down or a release on SDA. The controller sees SCL rise only when the target has prepared the bit.

That trick has a cost. It uses two additional target pins, and a silent host can outlast the controller's timeout. In the fault test the controller releases its pins, yet SCL stays low until the target host sends STOP. Checking the bus alone would miss which side had recovered.

The two routed copies matched all 5,114 RTL samples in the delayed read. A separate RTL sweep exercised all 256 indices and response values. [Replay the experiment](I2C_PAIR.md) or run `python i2c_pair.py --inspect` with Python 3.10+ to check the saved capture.

### Declining the read before it is too late

We moved the wait one step earlier, before the target acknowledges the read address. The [107-word version](I2C_PAIR.md#declining-a-read-when-the-host-is-late) feeds two mailbox flags back into spare lanes. The host queues the entire reply before popping the register index. That distinction matters because TX ready can fall as soon as the host begins a byte. A half-written byte must never count as a reply.

Our first deadline of 224 target clocks rejected a valid late response. The two chips start their timers at different points in the clock's low phase. With 256 target clocks, the last eligible observation succeeds. One clock later the target releases the lines, the controller sees a NACK and sends STOP, and the next transaction works without resetting either chip. The [deadline tests](I2C_PAIR.md#check-the-deadline) matched 69,203 samples between RTL and functional gates. This result depends on the tested clock rates, wiring and host command order.

## A smaller program with the same pin timing

Our first register read used 242 of 256 words. Reading eight bits took eight copies of a six-instruction sequence. Replacing those 48 words with a counter, one copy and a loop saved 40 words. It also introduced a timing problem. Each loop instruction consumes a cycle.

We charged that cycle to the next low phase of SCL. The initial counter load uses one tick of the first low phase. Each loop consumes one tick of the next, including the transition to the final NACK. Reducing the corresponding delay from 64 to 63 clocks preserves the edge positions.

| Register read | Words | Free words | Host handshakes for the instruction stream |
| --- | ---: | ---: | ---: |
| Unrolled | 242 | 14 | 1,694 |
| Counted loop | 202 | 54 | 1,414 |

Each word needs one command and six nibbles. The host saves 280 handshakes. Execution time stayed the same in the seven cases we measured.

We compared every cycle from RUN acknowledgment through the first idle cycle, including status, data, output enables and the observed bus. Output enables matter on an open-drain bus. If the target holds SCL low, the bus can look correct even while the controller forgets to release it.

The two correct programs agreed for **22,218 cycles** across normal reads, clock stretching, three NACK positions and two stuck-clock cases. Then we deliberately moved one tick from the high phase into the low phase. The first mismatch appeared at cycle **3,719** of the unstretched read.

```text
SCL original  00000111111
SCL shifted   00000011111
                   ^
```

Run `python verify.py --demo --report edgeweave-trace.html` with Python 3.10+ and Icarus Verilog. Open the report and inspect that edge. The test requires the checker to catch the faulty program. These traces establish agreement for the [tested scenarios](VERIFICATION_PLAN.md), with no claim of equivalence for every possible target response.

## Adding a protocol without changing the chip

A host loads [24-bit instructions](RTL_CHECKPOINT.md#instruction-encoding) through a four-bit request/acknowledge interface. After COMMIT and RUN, the engine executes from its own memory. One instruction stream controls all eight lanes. A drive changes the value and enable masks together. A wait observes a synchronized input for a bounded number of clocks. Branches can depend on a live input or the last sampled bit.

| Example | Who sets the pace? | What the program does |
| --- | --- | --- |
| [UART](examples/uart_rx.ew) | Local clock after the start edge | Delays to the sampling point and checks the stop bit |
| [SPI](bus_examples.py) | Controller | Schedules data changes and sampling edges for all four modes |
| [I²C](examples/i2c_reg_read.ew) | Controller and target | Releases SCL, waits for the observed rise and handles NACKs |
| [PS/2](examples/ps2_rx.ew) | External device | Follows falling edges and checks odd parity in 27 words |
| [1-Wire](ONEWIRE.md) | Controller and single-wire target | Uses one bidirectional open-drain lane; sends commands and reads a byte in 81 words |

PS/2 exposed a useful trick. The rolling sample register holds exactly one byte. Sampling a ninth bit would discard a data bit. Instead, we wrote two equal-length paths, one for even parity so far and one for odd. A sampled one switches paths. A zero stays on the same path. The **instruction address carries the parity bit**. After eight bits, a branch checks the parity input directly and preserves the payload.

[One test](sim/tb_reload.v) loads UART transmit, UART receive and PS/2 receive consecutively on the same instance without reset. The receiver suite covers 256 PS/2 payloads, all eleven single-bit corruptions of one frame, incomplete frames and recovery. Odd parity still misses even numbers of bit errors.

### A new protocol after layout

We left the RTL, constraints and physical implementation alone and wrote an 81-word 1-Wire image. One Tiny Tapeout wrapper sends a UART frame on lane 0, then the host changes that same lane to open drain and reloads it for a timed reset, presence exchange, two command writes and a byte read. The RTL regression checks all 256 reply bytes with varied target timing, then forces a missing device, a stuck-low line and a stuck presence pulse. The same loaded image recovers on a clean retry.

The first version of the firmware could mistake its own reset pulse for the device’s presence because the input synchronizer had yet to see the released line. A second deliberate error sampled too early without changing the slot length. The [pin-level bench](sim/tb_onewire.v) rejects both. Run `python verify.py --onewire` for the fast replay. The six-byte demo and fault recovery also passed the [V3 routed pin replay](https://github.com/shiventaparia/EdgeWeave/actions/runs/52974914160). This covers a single transaction in digital simulation. Interoperability with a real thermometer remains untested.

## Changing the data while the program runs

For the first SPI programs we encoded every MOSI edge into the image. Sending another payload meant loading another program. A rolling sample register also lost the oldest bit on the ninth sample. The streaming interface separates the stream of bytes from the schedule of edges.

The [66-word controller](examples/spi_stream16.ew) uses the only counter for the number of bytes. It repeats this instruction sequence eight times inside the loop, once per bit.

```text
shiftout 0
delay 10
toggle 2
delay 8
sample 1
delay 2
toggle 2
```

The two toggles mark the rising and falling SCK edges. With data ready, one bit takes 24 clocks. The last toggle leaves SCK low. That is where the program can safely pause to publish a received byte or wait for more TX data, provided the peripheral tolerates gaps. At 12 MHz, each buffered byte buys the host roughly 16 µs of shifting time. Slower service extends the low interval.

The host can verify the full image before the first frame, then change the payload between frames without touching instruction memory. [The routed V3 wrapper](experiments/v3_tx/asic.md) sent and received two different 16-byte frames. For a long-running program, consuming a published byte refreshes the watchdog. The host must keep servicing it. A wedged host leaves the pins released after the watchdog expires.

### The byte that restarted the chip

A second bug lived between the host and the running program. The host could legitimately see TX ready, then lose the race to HALT while the request crossed the synchronizer. We forced that ordering with a two-word program, `DELAY 2` followed by `HALT`. The header arrived one cycle late. V2 rejected it, but then treated the next two nibbles as commands. For example, sending `6 9 5` could restart the program and immediately stop it.

We tried every possible byte, reloading the same image for each one. **56 of 256** restarted V2. In 32 cases the first nibble did it. In 24 more, the second did. V3 uses a two-bit counter to remember how many transfers belong to the byte, independently of engine state. **No byte restarted V3**, and the first deliberate STREAM worked all 256 times. The [comparison](experiments/v3_tx/) produced the same result on RTL and routed netlists. During normal SPI traffic, all 24 outputs and enables matched for 22,498 clocks.

There is a cost. The engine cannot distinguish a lost payload from a delayed one. If the host loses its position it must reset and reload. We kept the 12 MHz target and the same electrical constraints. The tightest hold margin fell from about 136 ps to 31 ps.

### Switching sides of the bus

Reload the [SPI peripheral program](PERIPHERALS.md) and the same pins listen for the sensor ID command `D0` and return `60`. A wrong command takes the software error path. If the clock stops, a bounded wait releases the pins. The firmware models one register on a dedicated bus and expects chip select to stay asserted. Another image drives a WS2812B pixel by choosing 4 or 10 high clocks in each 15-clock bit cell. Neither example needs a protocol-specific hardware block.

## Two protocols on one instruction stream

Can the same engine transmit UART without missing a single SPI edge?
At 12 MHz, the [parallel scheduler](PARALLEL.md) assigns 104 clocks to
each UART bit and 12 to each SPI half-period. At tick 416 a UART transition
and the falling SCK edge coincide. One masked output word updates both.
The engine checks the first 32 incoming bits as they arrive, so its only
sample byte stays free for the final eight. Five lanes and 222 words
handle the entire transaction. Run `python verify.py --parallel --all-replies`
to test every final byte, each possible single prefix-bit error and recovery.
The fixed schedule requires a cooperative SPI peripheral. A prefix failure
terminates both transfers, including any unfinished UART character.

## What can go wrong

- **A program never finishes.** Legacy RUN has a 1,200,000-cycle budget (100 ms at 12 MHz). Only a valid RX consumption during STREAM can renew it. A host stop can also release the outputs. [Control proofs](REPLAY.md#can-arbitrary-firmware-leave-a-pin-driven) use arbitrary fetched instructions. Removing the open-drain guard must produce a counterexample.
- **An address wraps.** A nine-bit counter represents the address after slot 255. The [pin test](sim/tb_store_pins.v) checks all 256 slots twice, overflow, a direct jump to 255 and reset while driving. The ASIC uses sixteen banks of sixteen 24-bit words. A [SAT comparison](asic/store_miter.py) checks the store logic against the earlier implementation under ideal cell functions.
- **The physical implementation changes behavior.** In [build #12](BUILD_HISTORY.md#why-22d9cb9-was-rejected), the first word was correct but two fetch-address bits stayed unknown. Reset and reload failed at 9,450 ns. Dedicated multiplexers now select zero at all nine program-counter inputs on synchronous reset.
- **A passing layout still has overloaded nets.** Build #13 spent 17,620 seconds repairing timing after clock tree synthesis and timed out during DRC. We placed 384 recurring feedback delays up front. Build #14 passed the official jobs but left 24 distinct nets above electrical limits. All 24 reached beyond 300 µm in a placement survey. Using that threshold for global-route repair inserted 1,454 buffers on 793 nets. Standard-cell area increased 2.40% and minimum hold slack fell from +0.1280 to +0.0636 ns. [The final electrical checks](BUILD_HISTORY.md#shorter-control-paths-in-build-15) found zero remaining violations.

## What the evidence supports

[EdgeWeave V3](experiments/v3_tx/asic.md#verified-main-build) passed all seven jobs in [the main layout run at 38fbc68](https://github.com/shiventaparia/EdgeWeave/actions/runs/52956755184). The 8 × 4 layout passed all ten prechecks with zero route DRC, antenna, Magic DRC and LVS errors. We verified 11,900 named placements against the repaired netlist. The [electrical audit](asic/check_routed.py) rejects any reported fanout, capacitance or slew failure in any corner. The two-chip I²C experiment uses that same routed netlist with new firmware and a separate testbench.

The extracted reports cover fast, typical and slow corners with nominal interconnect at 83.33 ns and 0.25 ns uncertainty. Worst setup slack is **0.0000 ns** with latch time borrowing. Worst hold slack is **+0.031021 ns**. There is no demonstrated positive setup margin. Functional gate simulations used cell models without delay annotation. The [PYNQ-Z2 lab](fpga/LAB.md) is a procedure for future hardware measurements. We have no physical board or silicon results to report.

A host must reload after power loss. Open-drain buses need external pull-ups. The two-stage synchronizer adds latency, and one instruction stream shares its timing budget across lanes. A new protocol must fit the 256-word store and the available cycles between edges.

## Tools and AI disclosure

We used AI assistance to develop and revise RTL, firmware, the assembler, tests, diagnostic scripts and documentation. For V3, Codex helped implement the TX guard, extend the pin and formal tests, derive placements from the repaired netlist and review timing, DRC and LVS evidence. Codex also wrote the I²C target firmware, two-chip testbench, trace checks and plot generator, and ran the comparison against the routed design. The repository records the [failed attempts and their evidence](BUILD_HISTORY.md), including the checkers that rejected earlier designs. The [verification plan](VERIFICATION_PLAN.md) distinguishes software tests, RTL simulation, formal abstractions and extracted physical results. Code, RTL and documentation use [Apache-2.0](LICENSE).
