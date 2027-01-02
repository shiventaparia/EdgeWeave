# One chip reads a register. A second chip invents the answer.

[Competition write-up](COMPETITION.md) · [Target firmware](examples/i2c_target.ew) · [Controller firmware](examples/i2c_reg_read.ew) · [Pin capture](results/i2c-pair.csv) · [Testbench](sim/tb_i2c_pair.v)

Two instances of the same EdgeWeave V3 wrapper share SDA and SCL. Both run assembled firmware. The testbench loads the programs and acts as their two hosts. Neither host drives a bus wire. The target learns which register was requested through its own input synchronizers, then forwards that byte to its host.

Here is one complete transaction, in hexadecimal. The 7-bit device address is `52`. The low bit of the address byte selects write (`A4`) or read (`A5`).

```text
Controller   START   A4       19       RESTART   A5            NACK   STOP
Target                    ACK      ACK                ACK   4C
```

## See it in a minute

From the repository root with Python 3.10 or newer, run `python i2c_pair.py --inspect`. This checks the saved trace without any simulator. The [decoder](pair_trace.py) expands the run lengths, checks the bits and ACKs, identifies the driver of each sampled low bit, checks the two mailbox flags and regenerates the chart. It rejects a mismatch with the stored SVG.

![Pin capture showing 146 clocks of stretching between the read address ACK and the first data bit](results/i2c-pair.svg)

The blue trace rises at sample **3,726**. The controller has released SCL, but the target is still pulling it down. The simulated bus stays low until **3,872**. The 146 extra clocks are about **12.17 µs** at 12 MHz. The target sets SDA low before SCL rises, so the first bit of `4C` is zero.

## How the target works

1. Arm the 100-word [target](examples/i2c_target.ew) with STREAM (`9`) just before starting the 202-word [controller](examples/i2c_reg_read.ew) with RUN (`3`). Set both open-drain masks to `03`. Only one target is present.
2. Firmware checks `A4` bit by bit, acknowledges it, samples the eight index bits and executes `publish`. The host reads both nibbles of the index while RX is valid, then sends POP (`7`). Firmware checks the repeated START and `A5` independently.
3. The host chooses a reply. For index `19`, the first run computes `19 XOR AC = B5`. The next run computes `19 XOR 55 = 4C` with no change to either program. A lookup table could replace this calculation. Once TX is ready the host sends `6` and both data nibbles.
4. After the read address ACK, the target holds SCL low. The first `shiftout` stalls until TX arrives. A later bit comes from the shifter immediately. The test deliberately waits 120 controller clocks **after** spotting the stretch before starting the host transfer. The handshake and firmware account for the rest of the measured interval.

### Why a jumper?

`shiftout` drives zeros and ones. On an open-drain bus, a one must release the line. Directly shifting a one onto a masked lane would trigger status 3. We use two spare target pins to turn the bit into a branch decision.

| Connection | Purpose |
| --- | --- |
| Both chips' lane 0 and lane 1 | Shared SDA and SCL respectively. Each line has an ideal pull-up in simulation. |
| Target lane 2 to target lane 3 | Private jumper from the push-pull staging output to a synchronized input. The bench reads the jumper as low when lane 2 is released. Keep this connection off the bus. |
| Separate host ports | Each host uses the [standard nibble handshake](RTL_CHECKPOINT.md#loading-and-reading). |

The target shifts onto lane 2 with SCL held low, waits two clocks, then tests lane 3. A zero enables the SDA pull-down. A one releases SDA. The target gives the bit time to settle before releasing SCL. The two copies share no internal signal or memory.

## Reproduce the simulation

With Icarus Verilog and `vvp` on PATH, run the following from the repository root.

```sh
python3 -B i2c_pair.py
python3 -B i2c_pair.py --sweep
```

| Scenario | Observed outcome | Evidence |
| --- | --- | --- |
| Read `19` twice with different host responses | `B5` then `4C`. The second read includes deliberate stretching. | RTL and functional gates |
| Host consumes the index but sends no reply | Controller times out with status 2 and releases its pins. Target still holds SCL. Host STOP (`5`) gives target status 7. Retry succeeds without reloading. | RTL and functional gates |
| Address `53` instead of `52` | Target leaves SDA released. Both sides report software error 8. Next valid request for `E7` returns `B2`. | RTL and functional gates |
| All 256 register indices | All 256 replies checked against `index XOR 55`, with varying service delays. Only the controller is reloaded between indices. | RTL sweep |

To compare against the routed design, use the [main ZIP](https://github.com/shiventaparia/EdgeWeave/actions/runs/52956755184/artifacts/18330837022) and the two IHP model files from the [pinned simulator setup](.github/actions/setup-ihp-sim/action.yml). Use Icarus 13. The following Bash commands assume the ZIP is in the current directory and write to new directories.

```sh
mkdir ew-models
base=https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/e73adb4045731ddec21634146d536380057f6a26
for kind in udp stdcell; do
  file="sg13cmos5l_$kind.v"
  curl -fsSL "$base/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/$file" -o "ew-models/$file"
done
python3 -B i2c_pair.py --package tt_submission.zip --ihp-cells ew-models --export pair-run
```

The runner checks the SHA-256 of both models and the [V3 functional netlist](experiments/v3_tx/asic.md#verified-main-build). It compares all **5,114 controller-clock samples** of the delayed transaction across the two simulations. Each sample records the two bus levels, each chip's two bus enables and the target's TX-ready and RX-valid flags. The CSV stores identical consecutive samples as one row and a count. Separate [negative controls](test_i2c_pair.py) change the driver at ACK and shorten the stretch by one tick while leaving both bus levels intact.

## Declining a read when the host is late

The first target acknowledges the read before waiting for TX. If its host disappears, the controller times out and the target can hold SCL low until STOP from the host or the watchdog. The optional [107-word image](examples/i2c_target_bounded.ew) moves the wait to the low phase **before the read address ACK**. It can decline a request while the controller still has time to issue a normal bus STOP. Both images run on the same V3 netlist.

Keep the private lane 2 to 3 jumper. On the target only, also connect `uo_out[6]` (RX valid) to lane 4 and `uo_out[7]` (TX ready) to lane 5. Leave these lanes as inputs. The [generator](i2c_pair.py) adds seven instructions to the 100-word target. Use a dedicated host and the following ordering for this variant.

1. Start STREAM and wait for RX valid. Read both halves of the register index. **Leave the index pending.**
2. When TX is ready, send `6` and both payload nibbles. Wait for each handshake to complete. Only then send POP (`7`). The falling RX-valid flag tells the firmware that the host committed its response.
3. During the final address low phase, the target holds SCL and leaves SDA released. It waits at most 256 target clocks for RX valid to fall. A timeout releases both lines. If TX ready is still high after POP, firmware rejects the read. Otherwise it establishes the ACK on SDA, releases SCL, then shifts the queued byte.

TX ready can fall while the host is still sending a byte. Its level alone cannot serve as the commit signal. Use both connections, one producer and the documented command order. A host that sends unrelated commands after a premature POP or miswires the feedback can defeat this check.

### Check the deadline

```sh
python3 -B i2c_pair.py --emit-bounded > bounded.ew
python3 -B assemble.py bounded.ew --host 3
python3 -B i2c_pair.py --bounded --sweep
python3 -B i2c_pair.py --bounded --package tt_submission.zip --ihp-cells ew-models
```

The assembler reminds you to use STREAM. The third command varies the host delay over 0–159 controller clocks and covers every register index in RTL. The fourth compares the shorter suite against the pinned functional gates. The original capture and `--inspect` still describe the 100-word program.

| Target host behavior | Controller / target status | Bus observation |
| --- | --- | --- |
| Silent, header only, one data nibble, or completed TX without POP | 8 / 2 | Four cases. Target pulls SCL low for 256 target clocks, then releases it. NACK and STOP. |
| POP with no byte queued | 8 / 8 | NACK and STOP |
| POP observed on target WAIT observation 256 | 1 / 1 | ACK, data `4C`, controller NACK and STOP |
| POP observed one target clock later | 8 / 2 | NACK and STOP |

The [bench](sim/tb_i2c_pair.v) launches the POP request 250 or 251 target clocks after the first falling target clock edge with its SCL driver enabled. The host handshake and flag synchronization consume the other six clocks. On a failure the monitor checks that **both** endpoints release SDA at the read ACK and that the controller generates a STOP. Only then does the host finish any known pending TX nibbles and drain a retained index. If framing is uncertain, reset and reload instead.

Each of the seven cases is followed by a successful retry without reset or reload. The delayed reference transfer, seven cases and seven retries matched across **69,203 samples** in RTL and functional gate simulation. Changing the wait by one tick in either direction failed the duration check. Removing the TX-ready test broke the early-POP case.

The controller also uses 256 observations, but its timer starts later, when it releases SCL. The target starts counting during the controller's low phase. An earlier 224-clock target budget rejected a valid late host response in the sweep. The 256-clock choice accommodates the simulated clock rates and host delays. Recheck that relationship for a different controller or clock ratio.

### Audit the bounded pin capture

Run `python3 -B i2c_pair.py --inspect-bounded` to audit the [saved CSV](results/i2c-pair-bounded.csv) with Python alone. To reproduce it from both RTL and the verified functional netlist, use the same IHP models and package as above and a **new** output directory.

```sh
python3 -B i2c_pair.py --bounded --package tt_submission.zip --ihp-cells ew-models --export bounded-run
python3 -B i2c_pair.py --inspect-bounded bounded-run/i2c-pair-bounded.csv
```

Omit both `--package` and `--ihp-cells` for RTL-only export. When given a netlist, the runner audits each simulation separately and requires their raw rows to match before exporting. Neither mode writes to the original capture.

The [auditor](pair_trace.py) splits the 69,203 samples at SDA transitions while SCL stays high. Each transaction must contain a START, repeated START and STOP. Between transactions both lines must be released. The first transaction is the delayed read of register `19`. Next come seven pairs, each with one boundary case and a successful `B3` retry. Header-only, half-byte and missing-POP stimuli can look identical at the pins. The [bench order](sim/tb_i2c_pair.v) identifies the stimulus. The auditor checks the bus result, mailbox flag transitions and driving endpoint independently.

| Transaction | Read response | Samples with only the target pulling SCL low |
| --- | --- | ---: |
| Delayed read | ACK, `4C` | 147 |
| Silent, header only, half byte, no POP | NACK | 195 each |
| Early POP | NACK | 0 |
| Last observation | ACK, `4C` | 203 |
| One observation late | NACK | 195 |
| Each of seven retries | ACK, `B3` | 0 |

Any stretching must be contiguous immediately before the read ACK clock. Counts use the controller clock and exclude time when both sides drive SCL low. That explains why 256 target clocks on timeout produce 195 target-only samples. The 146-clock interval in the original SVG belongs to the 100-word image.

## Limits

This is a single-register, single-byte read on a dedicated bus. Arm the target while idle. The initial START wait is 2,400 target clocks and most edge waits are 512. The controller allows 256 observations for SCL to rise. With the original target a host that misses that window can leave the target waiting for TX after the controller has given up. Stop the target explicitly or allow its watchdog to expire. If a host frame is incomplete, follow the [TX recovery rules](STREAMING.md#host-interface).

The controller and target clock periods are 83.334 ns and 83.500 ns respectively. This exercises drifting phase in digital simulation. Timing through the jumper, pad delays, rise times, metastability and real host latency need bench measurements. The functional netlist replay has no delay annotation. There is no claim of general I²C compliance or measured hardware behavior.
