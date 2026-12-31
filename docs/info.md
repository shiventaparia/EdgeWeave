## How it works

EdgeWeave V3 executes a program of up to 256 24-bit instructions at 12 MHz. One instruction stream controls eight bidirectional pins. Firmware sets output values and enables, waits for synchronized inputs, samples bits, branches and counts loops. The host can also supply and consume bytes during execution.

Load the program after reset. Present each hexadecimal nibble on ui_in[3:0] before toggling ui_in[4]. Hold the data until uo_out[5] matches the new request level. Bound each wait and reset if a transfer is interrupted. The acknowledgment means the request was seen. Check status separately. Command 6 always owns the next two transfers. Send the high then low nibble even if the command is rejected or execution ends. If framing becomes uncertain, reset and reload.

With ui_in[6] low, uo_out[3:0] reports status and uo_out[4] reports busy. With ui_in[6] high, ui_in[5] selects the low (0) or high (1) half of the sample byte. Keep ui_in[7] low. The program controls uio[7:0].

## How to test

Select the project, leave the eight lanes undriven and supply a 12 MHz clock. Hold all dedicated inputs low and assert active-low reset for six clocks, then release reset and wait four clocks.

Send these nibbles with one request toggle per digit. The spaces separate nibbles.

```text
0
1 1 0 0 1 0 1
1 2 0 0 0 5 A
1 0 0 0 0 0 0
2
3
```

This begins a load, appends DRIVE, DELAY and HALT, commits the image and runs it. Lane 0 drives high for 91 clocks (about 7.58 microseconds) and then releases. Expect busy low and status 1. The other lanes remain inputs. A weak pull-down on lane 0 makes the release visible on a scope.

For readback, instead issue command 8 nine times between COMMIT (2) and RUN (3). Read both sample nibbles after each command. Expect bytes `10 01 01 20 00 5A 00 00 00` in that order.

For streaming firmware start with command 9 instead of 3. When uo_out[7] is high, send 6 followed by the two TX nibbles, high first. When uo_out[6] is high, read both halves of the RX byte and send 7 to consume it. Drain the last byte even after busy falls. Consuming a valid RX byte while streaming renews the 100 ms watchdog. Reset on a partial command.

## External hardware

Use a digital host with a common ground and compatible logic levels. A logic analyzer is useful for the pulse test. Open-drain buses require external pull-ups. Provide level translation where needed, especially for LED strips. The SPI peripheral demo needs a dedicated bus with chip select held active for the entire frame.

See the [host interface and instruction set](https://github.com/shiventaparia/EdgeWeave/blob/main/RTL_CHECKPOINT.md) and [firmware examples](https://github.com/shiventaparia/EdgeWeave/tree/main/examples).
