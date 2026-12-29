# Historical, unbuilt direct 125 MHz demo. Use selftest.tcl or sensor.tcl for the 12 MHz MMCM.
# vivado -mode batch -source fpga/build.tcl
set fpga [file dirname [file normalize [info script]]]
set root [file dirname $fpga]
set dest [file join $root build_pynq]
if {[file exists $dest]} {error "Move or remove existing build_pynq before rebuilding."}
create_project edgeweave_pynq $dest -part xc7z020clg400-1
add_files [list [file join $root rtl edgeweave.v] [file join $root rtl tt_um_edgeweave.v] [file join $fpga pynq_demo.v]]
add_files -fileset constrs_1 [file join $fpga pynq_demo.xdc]
set_property top pynq_demo [current_fileset]
create_ip -name vio -vendor xilinx.com -library ip -module_name edge_vio
set_property -dict {CONFIG.C_NUM_PROBE_IN 1 CONFIG.C_PROBE_IN0_WIDTH 8 CONFIG.C_NUM_PROBE_OUT 1 CONFIG.C_PROBE_OUT0_WIDTH 14 CONFIG.C_PROBE_OUT0_INIT_VAL 0x0} [get_ips edge_vio]
create_ip -name ila -vendor xilinx.com -library ip -module_name edge_ila
set_property -dict {CONFIG.C_NUM_OF_PROBES 4 CONFIG.C_PROBE0_WIDTH 8 CONFIG.C_PROBE1_WIDTH 8 CONFIG.C_PROBE2_WIDTH 8 CONFIG.C_PROBE3_WIDTH 14 CONFIG.C_DATA_DEPTH 16384} [get_ips edge_ila]
generate_target all [get_ips]
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
if {![string match "*write_bitstream Complete*" [get_property STATUS [get_runs impl_1]]]} {error "Implementation did not produce a bitstream."}
open_run impl_1
report_timing_summary -file [file join $dest timing.txt]
write_debug_probes -force [file join $dest edgeweave.ltx]
set worst [get_timing_paths -delay_type max -max_paths 1]
if {[llength $worst] != 1 || [get_property SLACK $worst] < 0} {
  error "No passing setup timing result; do not use this bitstream as evidence."
}
