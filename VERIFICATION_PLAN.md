# How to tell whether two pin programs are equivalent

[IHP store comparison](asic/STORE.md#reproduce-the-functional-comparison) | [V3 physical verification](experiments/v3_tx/asic.md) | [Previous layouts](BUILD_HISTORY.md)

## Two independent I²C endpoints

The [paired replay](I2C_PAIR.md) runs the controller and register target as two instances of the same wrapper, first in RTL and then with the pinned V3 functional netlist. The target clock drifts relative to the controller clock. The [monitor](pair_trace.py) checks bus levels against both sets of driver enables and verifies which endpoint owns SDA at each sampled bit. The [negative controls](test_i2c_pair.py) leave the bus unchanged while altering ownership or stretching. Run `python i2c_pair.py --sweep` for all 256 register indices in RTL or `python i2c_pair.py --inspect` to audit the delayed read saved from the gate replay.

## V3 recovery and compatibility

[The comparison bench](experiments/v3_tx/tb_late.v) resets and reloads the engine for each byte. It launches TX while running and checks for HALT one clock before the header acknowledgment. A restart is counted once per byte if busy goes high after either payload nibble. The test checks that V3 keeps the original image and can start it again on the first real STREAM. The [pin comparator](experiments/v3_tx/compare.v) separately compares valid traffic on all 24 output and enable bits. The two tests run on RTL and can also run on [paired routed netlists](experiments/v3_tx/).

## Streaming test strategy

[The bench](sim/tb_stream.v) fills all 256 addresses with varying words and compares each of the 768 readback bytes. One extra read must raise status 6. It then loads the 66-word mode 0 program once. A target model changes MISO on falling edges and checks MOSI on rising edges. Each of two different frames needs exactly 128 rising edges under a single active chip select. Each high phase and every low phase within a byte must last 12 clocks. Between bytes the consumer can stall. The host deliberately withholds a POP for 300 clocks, reads both nibbles and checks the final byte even after HALT. The same bench runs against RTL, functional IHP cells and the routed wrapper.

[The service test](sim/tb_service.v) uses a shortened 64-clock watchdog in RTL to cross multiple timeouts with regular reads. It stops servicing RX and requires status 4, released outputs and the pending byte still readable. [The formal checks](STREAMING.md#formal-checks) cover control invariants separately. [The routed peripheral tests](sim/tb_peripherals.v) cover wrong commands, clock stalls and the timing of the reply, pixel and sensor waveforms.

## An experiment with a negative control

For the simultaneous SPI and UART test with a one-tick fault, see
[concurrent timing checks](PARALLEL.md). This test drives the real
wrapper inputs and observes its public outputs.

The I²C register read at [checkpoint 05](https://github.com/shiventaparia/EdgeWeave/blob/8cbfd78b4940c83d7d6e4bd6a55b71e523010548/examples/i2c_reg_read.ew) used 242 of 256 words. Its read phase repeated six instructions eight times. Replacing those 48 words with `COUNT`, one six-word body and `LOOP` frees 40 words. Each word costs one APPEND command and six data nibbles. That saves 280 handshakes and leaves 54 words available in this image.

Every instruction has a timing cost. `COUNT` occupies the first clock of the first low phase. Each `LOOP` occupies the first clock of the following low phase, including the final fall-through to the master NACK. The low delay drops from 64 to 63 for both the data loop and NACK. The silicon still has a 256-word store. This optimization affects program density and load time.

[Run the experiment](verify.py) with `python verify.py --demo`. It checks a SHA-256 of the original assembled hex, runs that image on the bare engine and runs the compact image through the Tiny Tapeout wrapper. The same [target and bus monitor](sim/tb_i2c_transfer.v) drive both experiments. They use the pins, without peeking at the instruction pointer or program RAM.

| Target behavior | Required observation |
| --- | --- |
| Return `B3` and stretch SCL during the read | `A4 19`, repeated START, `A5 B3`, controller NACK, STOP, status 1 |
| Return `4C` at normal speed | The same program returns a different byte and releases the bus |
| NACK the write address, register or read address | STOP at the rejected stage, status 8 in each case |
| Hold SCL low at entry or during the read | Bounded wait ends with status 2 and all output enables clear |

Every falling edge of the engine clock from RUN acknowledgment through the first idle cycle contributes one row. Each row contains busy, status, output enables, output values, SCL and SDA. This catches a controller driving low even when the target also holds a line low. Load time is outside the comparison. The monitor checks the completed sample byte separately, through the wrapper's nibble selector for the compact image. Unknown or high-impedance trace digits fail the comparison.

**Negative control.** A temporary program adds one clock to the low delay and removes one from the high delay in the read loop. It still passes the transaction checker. On the unstretched second transaction the frame length and returned byte agree, while the first differing SCL rise is one tick late at cycle 3,719 (zero-based). The demo fails if this mutation goes undetected. The equivalence check covers the seven listed scenarios.

## Changing the source of timing

The [reload test](sim/tb_reload.v) begins with a UART transmitter. It loads a receiver into the same instance while halted, then loads PS/2. During both receive programs a separate assertion checks that every output enable stays clear.

- **UART RX.** The firmware checks the start midpoint at tick 52, samples data at ticks 156 through 884 in steps of 104, then checks the stop at 988. Ticks are relative to synchronized start detection. A separate driver sends each byte at 101.9, 104 and 106.1 clocks per bit. The chosen start phases lie on opposite sides of a sampling edge. The test covers 768 valid frames plus a short false start and a low stop bit.
- **PS/2 RX.** The device supplies 11 bits, least-significant data bit first, with odd parity. The firmware waits for each falling edge, then samples synchronized data. Two copies of the loop encode even and odd parity. A sampled one branches to the other loop's decrement instruction. A zero falls through to its own. When the count reaches zero, `JPIN` validates the parity and stop bits without consuming sample storage. [PS/2 frame timing](https://www-ug.eecg.toronto.edu/msl/nios_devices/datasheets/PS2%20Protocol.htm)
- **Fault cases.** For PS/2 the 256 payloads use four start phases across the sweep and deterministic high/low intervals of 360–600 ticks. At 12 MHz these correspond to 30–50 µs. For `1C` each of the 11 bits is flipped in turn. Each corrupted frame must report 8. Every prefix of length 0–10 and a stuck-low clock must report 2. A clean retry must succeed. Odd parity can miss even numbers of data errors.
- **SPI.** A separate [target](sim/tb_buses.v) decodes MOSI on rising edges for modes 0 and 3 and falling edges for modes 1 and 2. It drives MISO on the opposite edge, with the initial bit ready for phase zero. The checker requires 16 edges under chip select and measures each half-period. This tests one transmitted byte and every reply in each mode. The Python assembler test also generates every transmit byte.

The testbenches scale time. Real pad timing, oscillator jitter and metastability margins require physical characterization. The earlier [Python sketch](model.py) operates on tuples. The experiments above execute assembled 24-bit words in Verilog. The optional I²C sweep checks capacity, including reserved address encodings, without sending transactions to devices.

## Remaining physical experiment

For an independent post-freeze exercise, retain the final bitstream and ISA hashes before implementing 1-Wire reset/presence and a single externally powered DS18B20 Read ROM transaction. Check the ROM CRC on the host. Record timestamps, observed pad values and available output enables across program reloads. Measure capture resolution and rise time against the device timing windows. The current [presence checker](wire_scoreboard.py) covers synthetic waveforms only. [DS18B20 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/DS18B20.pdf)

## Checking all program addresses through the pins

Run `python3 verify.py` for RTL. For a single self-contained gate netlist with its functional cell models, run `python3 verify.py --demo --netlist /path/to/design.v`. The [external test](sim/tb_store_pins.v) uses the top-level host handshake, data lines and output enables. It never inspects an internal register.

1. Load 256 DRIVE instructions. Each address produces a different pair of output and enable bytes. Attempt a 257th APPEND and require status 6.
2. Commit and run. Check each byte, enable mask, busy signal and status at every slot. After slot 255, require a stopped engine with status 5 and both output buses cleared. The program intentionally contains no HALT.
3. Repeat with both bytes complemented, without an intervening reset.
4. Jump directly to word 255 over 254 error halts. Reset while the last word drives the outputs. Check that RUN rejects the old image, then load a fresh successful HALT.

[The archived comparison](https://github.com/shiventaparia/EdgeWeave/actions/runs/49885217051) passed on build #10 and the revised CTS netlist from run 49854240396. The negative control deliberately uses the unmodified, rejected #12 netlist. It must fail at the first slot with an unknown output. The test job requires this specific failure, and a successful negative control never qualifies the rejected design for use. The repaired CTS snapshot precedes final routing.

[The separate proof run](https://github.com/shiventaparia/EdgeWeave/actions/runs/49885998457) checks loader and pad invariants with arbitrary fetched words and compares the ASIC store and next address to build #10. The open-drain mutation must produce a counterexample. The sweep assembles all 32,768 I²C address and register combinations. It does not simulate every assembled image.

## Recheck the routed archives

Build #15 ran its [pin comparison](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/job/154122780528) inside the layout workflow. The job checks both the source SHA and the run URL in `commit_id.json` before simulation. The [independent archive check](https://github.com/shiventaparia/EdgeWeave/actions/runs/50000763702/job/154126222961) reads the original ZIPs and verifies their hashes. Its negative control must reject #14 on the measured fanout, capacitance and slew violations. It compares the active timing constraints across both builds, then requires #15 to pass. The synthetic tests also exercise the failure path for DRC, LVS, antenna, negative hold and missing setup data.

To repeat the physical report check, download the original [GDS_logs ZIP](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/artifacts/17090607735). Keep the ZIP intact and run these commands from a checkout containing [the checker](asic/check_routed.py). It was added after the layout run.

```sh
echo 'c62c4290b33dc6998a782fd86684cf74c373052edd1e50dd623cc2a09b630cf1  GDS_logs.zip' | sha256sum -c - &&
python3 asic/check_routed.py GDS_logs.zip
```

The checker reads the final manufacturability state, three extracted reports and their resolved constraints. It requires nonnegative setup and hold slack, zero total negative slack and no reported electrical or physical violations. The [Tiny Tapeout precheck, gate simulation and routed pin checks](BUILD_HISTORY.md#shorter-control-paths-in-build-15) are separate evidence. Functional simulation uses cell models without back-annotated delays.

## Post-layout tests

1. Check the [official jobs](https://github.com/shiventaparia/EdgeWeave/actions/workflows/edgeweave-ihp.yml) for physical checks, extracted timing, precheck and the [reset and reload test](asic/test.py). Check setup and hold at all reported corners. A successful logic simulation alone cannot establish the maximum clock rate.
2. Following a successful main build, the [pin regression](.github/workflows/routed-pins.yml) checks out that build's commit and downloads its tt_submission artifact by run ID. The job records the netlist hash, uses pinned IHP cell models, and compares the wrapper pins with the reference over 22,218 I2C cycles. It also runs the UART, timeout and SPI self-test in normal, injected fault and recovery scenarios. The netlist simulation uses functional models without extracted delays.
3. Look for **Routed pin comparison** in [the job list](https://github.com/shiventaparia/EdgeWeave/actions/workflows/routed-pins.yml). Manual dispatch on main selects the latest main layout and requires its GDS job to have passed. Replays also check streaming, readback, peripheral and pixel scenarios plus the quick 1-Wire and concurrent UART/SPI demos. It checks the source commit and workflow URL in the package before simulating. A missing or expired package fails the check. Earlier versions ran a cell-model rehearsal on edits. [The first rehearsal](https://github.com/shiventaparia/EdgeWeave/actions/runs/49618177465) matched the traces, produced 0111, 1011 and 0111 on the simulated LEDs, and caught the deliberate one-cycle timing shift at cycle 3,719.
