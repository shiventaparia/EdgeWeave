# EdgeWeave checkpoint 04
No RTL changes were necessary for the new programmed SPI/I²C demos. No public work was posted.

## Evidence
- Icarus 11.0: 13 Python tests (old model and scoreboard), 8 original RTL checks, and 4 new bus checks passed. SPI mode 0 full duplex exchanges D6/39 with simultaneous independent testbench TX/RX. The I²C program demonstrates START, 7-bit address 0x52 + write bit, ACK and NACK sampling, STOP, finite SCL stretch and stuck-clock timeout. It is an address probe, not a read/write payload engine, not multimaster, and does not establish electrical compliance.
- Both examples are ordinary programs for the same hardware. SPI uses 55 instructions. The selected I²C address uses all 64 words; other address patterns can exceed the store. The next revision should improve program density or measure a larger store; do not call it a general I²C controller as-is.
- Yosys 0.23 + Berkeley ABC mapped the complete top to the IHP CMOS5L typical 1.20 V, 25 °C standard-cell library: 6,903 cells, 138,786.4044 µm² summed library cell area (~0.139 mm²), 0 structural check issues. This is an unmapped-to-geometry area sum after logic mapping, not die area, timing, placement, wiring, pad, power-grid, clock-tree, or routing evidence.
- Two programs also passed the wrapper regression through the **local mapped functional netlist**, using zero-delay functional cell models generated from the Liberty. Untouched upstream Verilog cell models timed out in local Icarus 11 because this version does not drive the delayed nets in those cell timing checks. This does not count as official gate-level simulation, SDF, or precheck.
- Exact upstream IHP template commit 3b87b05b738e62103995470f655c4d218d6407fb, support-tools commit 213aaa9129cba4434c079619dd96121ba8984f9a. Both RTL source files integrated at 8x4; support tools generated the user config (native Yosys substituted for the Wasm path check). LibreLane 3.1.0rc1 entered the harden path and stopped at **No compatible container engine found**. No GDS, official gate-level or precheck result. The PYNQ handoff remains a simulated wrapper with stub debug probes; no Vivado bitstream or board data.

## Run
```sh
python3 -m unittest -v
python3 bus_examples.py
iverilog -g2012 -Wall -s tb_buses -o /tmp/edge-bus.vvp rtl/*.v sim/tb_buses.v
vvp /tmp/edge-bus.vvp
# Separately, to reproduce the trial logic mapping:
LIBERTY=/absolute/path/to/sg13cmos5l_stdcell_typ_1p20V_25C.lib sh asic/synth_map.sh
```
The exact downloaded Liberty file's SHA-256 was 34163f3e7de9f854afac57332ba06f1739b78e7ac35660a8a5ddd39c570124ad. Use a compatible Berkeley ABC (tested Debian git70cb339; the older 2019 binary does not accept Yosys's script). To run the functional mapped check, follow fpga/README.md but replace the rtl/*.v arguments with /tmp/edgeweave-map/functional.v and /tmp/edgeweave-map/mapped.v.

For the official flow, clone the TinyTapeout IHP template, check out the template commit above, then from the EdgeWeave root use `python3 asic/prepare_template.py /absolute/path/to/template`. Review the overlay and run the official ttihp27a workflow on an authorized private runner or use a compatible locally installed/containerized LibreLane. The overlay installs a gate-compatible cocotb reset/reload smoke; it has not yet run under the official runner. Run GDS, precheck and official gate-level tests as separate checkpoints. See the [official local hardening guide](https://tinytapeout.com/guides/local-hardening/) and [template flow](https://github.com/TinyTapeout/ttihp-verilog-template/blob/main/.github/workflows/gds.yaml).
