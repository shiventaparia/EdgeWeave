# From repository root after generating sensor.mem (see PERIPHERALS.md).
set root [file dirname [file dirname [file normalize [info script]]]]
set out [file join $root build_pynq_sensor]
cd $out
if {[file exists edgeweave.bit]} {error "Archive existing build_pynq_sensor before rebuilding"}
read_verilog [list [file join $root rtl edgeweave.v] [file join $root rtl tt_um_edgeweave.v] [file join $root fpga sensor.v] [file join $root fpga sensor_board.v]]
read_xdc [file join $root fpga sensor.xdc]
synth_design -top sensor_board -part xc7z020clg400-1
opt_design
place_design
route_design
report_timing_summary -report_unconstrained -file timing.rpt
report_utilization -file utilization.rpt
report_drc -file drc.rpt
report_route_status -file route.rpt
foreach which {max min} {
    set paths [get_timing_paths -delay_type $which -max_paths 1]
    if {[llength $paths]!=1 || [get_property SLACK $paths]<0} {error "Failed $which timing"}
    puts "EdgeWeave $which slack [get_property SLACK $paths] ns"
}
write_bitstream edgeweave.bit
