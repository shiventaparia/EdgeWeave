#!/bin/sh
# Run from any directory. Optional IVL_BASE is the backend for a relocated Icarus.
set -eu
cd "$(dirname "$0")/.."
dir="$(mktemp -d)"
trap 'rm -rf "$dir"' EXIT
: "${IVERILOG:=iverilog}"
: "${VVP:=vvp}"
if [ -n "${IVL_BASE:-}" ]; then
    iv() { "$IVERILOG" -B "$IVL_BASE" "$@"; }
    vv() { "$VVP" -M "$IVL_BASE" "$@"; }
else
    iv() { "$IVERILOG" "$@"; }
    vv() { "$VVP" "$@"; }
fi
python3 bus_examples.py
for name in tb_capacity tb_buses tb_i2c_transfer tb; do
    iv -g2012 -s "$name" -o "$dir/a.out" "sim/$name.v" rtl/edgeweave.v
    vv "$dir/a.out"
done
iv -g2012 -s tb_wrapper -o "$dir/a.out" fpga/tb_wrapper.v fpga/pynq_demo.v rtl/edgeweave.v rtl/tt_um_edgeweave.v
python3 assemble.py fpga/pulse_lane1.ew > "$dir/pulse.hex"
python3 assemble.py fpga/uart_a6_125m.ew > "$dir/uart.hex"
vv "$dir/a.out" "+pulse=$dir/pulse.hex" "+uart=$dir/uart.hex"
python3 -m unittest -v
