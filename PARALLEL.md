# Concurrent UART TX and SPI mode 0

Run `python verify.py --parallel` from this directory with Icarus Verilog and
Python 3.10+. To record the quick demo use `--vcd parallel.vcd` with a new
filename. Add `--all-replies` for the full sweep. The unchanged core and
wrapper accept one 222-word image with 34 spare words.

## What happens on the wire

With a 12 MHz engine clock, a 104-cycle bit is about 115,385 baud. SCK
is 500 kHz. Tick zero is the first driven tick after RUN. The transaction
finishes in 1,248 ticks (104 µs), excluding loading and the host handshake.

| Engine tick | UART TX on lane 4 | SPI on lanes 0–3 |
|---:|---|---|
| 0 | Idle high | CSn high and SCK low |
| 104 | Start bit | Assert CSn and put the first MOSI bit on lane 0 |
| 116 | Start bit | First rising SCK on lane 2 |
| 117 | Start bit | Check the synchronized MISO bit on lane 1 |
| 208 | Begin 55 hex, LSB first | Continue shifting MSB first |
| 416 | Data bit 2 starts | A falling edge shares the same drive instruction |
| 1040 | Stop bit | Prepare the last MOSI bit |
| 1052 | Stop bit | Sample edge 40 |
| 1076 | Stop bit | CSn high |
| 1248 | Release | Release and report success |

The generator merges simultaneous changes on disjoint lanes. It inserts
delays between absolute instruction times, accounting for each instruction's
issue cycle. The first 32 SPI reply bits must equal A53C00FF hex. Each
mismatch branches straight to an idle drive, holds for 25 ticks and returns
status 8. An interrupted UART byte is invalid. On success eight sample
instructions retain the final reply byte. This avoids storing a 40-bit frame.

## Generate another transfer

```sh
python parallel_bus.py --uart 0x55 --tx 0xD69A0071C3 --expect 0xA53C00FF > parallel.ew
python assemble.py parallel.ew --host 0
```

Use UTF-8 or ASCII for redirected text. Send each printed nibble with the
[loader handshake](RTL_CHECKPOINT.md), then RUN. The host sends 1,554
nibbles for the 222 words, plus five for mask, begin and commit. Use
push-pull outputs on 0, 2, 3 and 4. Only the peripheral should drive lane 1.
Lanes 5–7 are unused. The target must present the first reply bit after
selection and subsequent bits early in each low period. The checked input
passes through two synchronizer stages. No flow control or clock stretching
is available. Pull-ups or a board-level idle bias may be necessary after
release. No physical bus timing measurement is claimed.

## Evidence and replay

[The testbench](sim/tb_parallel.v) predicts the output byte every engine tick
using the bus timing and transmitted payloads, without inspecting the
program counter. It checks simultaneous edges, the enable mask, host
acknowledgments, sampled result, error timing and release. Each of the
32 prefix bits is inverted separately. A final correct exchange verifies
recovery on the same instance. In the RTL run a one-cycle delay is moved
from the first low interval to the leading idle period. The pin comparison
catches it at tick 104. The generated program otherwise keeps the same duration.

The full RTL and functional gate runs exercised all 256 final reply bytes.
For gates, use the [build 15 artifact](https://github.com/shiventaparia/EdgeWeave/actions/runs/49983244782/artifacts/17090921847)
and the [published hashes](BUILD_HISTORY.md#shorter-control-paths-in-build-15).
Combine its routed Verilog with the pinned CMOS5L UDP and standard-cell
models and the FUNCTIONAL and SIM defines as in the
[routed workflow](.github/workflows/routed-pins.yml). Run this from the project root.

```sh
python verify.py --parallel --all-replies --netlist design.v
```

The historical netlist comes from commit `79fbef546788a34598612b1a79b68fc13a7677db`.
The wrapper matches byte for byte and the archived core has the ASIC
define prepended. The new firmware and bench require no RTL change.
The VCD uses 10 ns per simulated engine tick for convenience. Gate tests
have no SDF. Review the [original timing margins](COMPETITION.md) separately.
