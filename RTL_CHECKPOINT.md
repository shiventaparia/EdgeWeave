# EdgeWeave v1 · host interface and instruction set

> Historical reference. For the current public 8x4 build at 12 MHz, see the [build history](BUILD_HISTORY.md) and [IHP store](asic/STORE.md). Earlier timing targets, runner plans and outstanding tasks describe that checkpoint.

## Data path

```mermaid
flowchart LR
    Host -->|4-bit loader| Store[256 x 24 words]
    Store --> Execute[PC + instruction decoder]
    Execute <--> Timers[Count, delay, wait and watchdog]
    Execute --> Drive[Output value and enable]
    Drive --> Pads[8 bidirectional lanes]
    Pads --> Sync[Two-stage input synchronizers]
    Sync --> Execute
    Execute --> Sample[Status and rolling sample byte]
    Sample --> Host
```

A single instruction stream controls all eight lanes. The engine shares one 8-bit counter and one rolling sample byte across the lanes. A two-flop synchronizer feeds input tests. A global 1,200,000-cycle budget bounds a run, including delays, waits and loops. At a nominal 12 MHz this budget represents 100 ms. Abort has priority over the watchdog, which has priority over instruction execution.

## Tiny Tapeout pinout

| Port | Meaning |
| --- | --- |
| `ui_in[3:0]`, `ui_in[4]` | Host nibble, request toggle |
| `ui_in[6]`, `ui_in[5]` | Select samples instead of status, select upper instead of lower sample nibble |
| `uo_out[5]`, `uo_out[4]`, `uo_out[3:0]` | Acknowledgment toggle, busy, status or sample nibble |
| `uio[7:0]` | Independently enabled bidirectional lanes |

Keep unused inputs low. Apply active-low reset across clock edges with request low. The wrapper releases the pads during reset and deselection. Reload after reset or power loss. The handshake synchronizes request, while data travels as a stable bundle. Present each nibble before toggling request, hold until acknowledgment equals the new request and bound the host wait. Check status separately because acknowledgment only confirms observation.

## Loading and reading

When halted, set the open-drain mask, begin, append each word, commit and run. All values below are hexadecimal nibbles. `python assemble.py examples/i2c_reg_read.ew --host 0x03` prints the load sequence through commit.

| Command | Effect |
| --- | --- |
| `4 hi lo` | Set the eight-bit open-drain mask. It persists across loads. |
| `0` | Begin, invalidate the previous program and clear status. |
| `1 d5 d4 d3 d2 d1 d0` | Append one 24-bit word, most significant nibble first. |
| `2` | Commit a nonempty program. |
| `3` | Start at word zero with a fresh budget, count and sample byte. |
| `5` | Abort and release pins. While running, the engine ignores other commands. |

Preflight the length against the instantiated capacity. Check status after APPEND before sending payload. A rejected APPEND leaves the parser waiting for commands, so continued payload could be interpreted as a new command. Reset on truncated frames or a missing acknowledgment. There is no transport CRC.

After busy falls, read status with `ui_in[6]=0`. On success, set it to 1 and use `ui_in[5]` to read both halves of the sample byte. The earliest of eight samples occupies bit 7. Reverse the eight bits on the host for UART and PS/2, which arrive least-significant bit first. For example, a PS/2 byte of `1C` leaves `38` in the register.

| Status | Meaning | Status | Meaning |
| --- | --- | --- | --- |
| 0 | Idle or running without error | 1 | Successful HALT |
| 2 | WAIT timeout | 3 | Open-drain high rejected |
| 4 | Watchdog expired | 5 | Bad instruction, wait budget or address |
| 6 | Invalid host command or state | 7 | Host stop |
| 8 | Software error HALT | | |

All termination paths clear the output enables. Open-drain lanes require external pull-ups. A timeout can release the controller while a target still holds the bus low.

## Instruction encoding

The opcode occupies bits 23:20. Every instruction takes one clock unless extended by DELAY or WAIT. Unused bits are emitted as zero. Numeric operands accept decimal and `0x` hexadecimal notation. Labels point to words in the current image.

| Op | Assembly | Fields and behavior |
| --- | --- | --- |
| 0 | `halt` or `halt 1` | Bit 0 chooses success or software error. |
| 1 | `drive oe,value` | Replace all enables [15:8] and data [7:0] atomically. Actively driving high on a masked lane halts with status 3. |
| 2 | `delay n` | [15:0] consumes max(1, n) clocks including issue. Two drives separated by `delay 103` are 104 clocks apart. |
| 3 | `wait pin,level,n` | Pin [19:17], level [16], 1–65535 observations [15:0]. A match on the last observation succeeds. |
| 4 | `sample pin` | Shift the byte left and insert pin [19:17] into bit 0. |
| 5 | `count n` | Load the loop counter from [7:0]. |
| 6 | `loop label` | If count exceeds one, decrement and branch to [7:0]. Otherwise clear and advance. |
| 7 | `jpin pin,level,label` | With bit 8 clear, branch to [7:0] when input [19:17] equals [16]. |
| 7 | `jsample level,label` | With bit 8 set, compare the last saved sample bit to [16]. |
| 8 | `jmp label` | Unconditional branch to [7:0]. |

Undefined opcodes and fetching past the committed image halt with status 5. The 9-bit program counter can represent one past word 255.

## Firmware lane assignments

| Program | Lane 0 | Lane 1 | Lane 2 | Lane 3 | Mask |
| --- | --- | --- | --- | --- | --- |
| UART | TX or RX | | | | `00` |
| SPI | MOSI | MISO | SCK | CSn | `00` |
| I²C | SDA | SCL | | | `03` |
| PS/2 | DATA | CLK | | | `03` |

The programs assume a nominal 12 MHz clock. UART uses 104 clocks/bit (about 115,385 baud) and SPI uses 24 clocks/bit (500 kHz). I²C adds variable time for target stretching and instruction overhead. [Verification details](VERIFICATION_PLAN.md)
