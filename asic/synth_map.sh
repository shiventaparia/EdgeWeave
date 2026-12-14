#!/bin/sh
# Functional trial, not the Tiny Tapeout physical/signoff flow.
set -eu
: "${LIBERTY:?Set an absolute IHP SG13CMOS5L Liberty file path}"
: "${ABC:=berkeley-abc}"
: "${YOSYS:=yosys}"
: "${OUT:=/tmp/edgeweave-map}"
mkdir -p "$OUT"
"$YOSYS" -Q -p "read_verilog rtl/edgeweave.v rtl/tt_um_edgeweave.v; synth -top tt_um_edgeweave -flatten -noabc; dfflibmap -liberty $LIBERTY; abc -exe $ABC -liberty $LIBERTY; clean; write_verilog -noattr -noexpr $OUT/mapped.v; read_liberty -lib $LIBERTY; check -assert; stat -liberty $LIBERTY"
"$YOSYS" -Q -p "read_liberty -ignore_miss_func -ignore_miss_data_latch -ignore_miss_dir -setattr blackbox $LIBERTY; setattr -mod -unset blackbox; write_verilog -noattr $OUT/functional.v"
