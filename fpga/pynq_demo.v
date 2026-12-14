`timescale 1ns/1ps
module pynq_demo(input wire sysclk);
  wire [13:0] control;
  wire [7:0] status, driven, oe;
  wire [7:0] fixture_in = control[13:6];
  // Fixture input, driven value and OE are internal; no PMOD is driven.
  tt_um_edgeweave dut(.ui_in({3'b000,control[4:0]}), .uo_out(status),
    .uio_in(fixture_in), .uio_out(driven), .uio_oe(oe), .ena(1'b1),
    .clk(sysclk), .rst_n(control[5]));
  edge_vio vio_i(.clk(sysclk), .probe_out0(control), .probe_in0(status));
  edge_ila ila_i(.clk(sysclk), .probe0(status), .probe1(driven), .probe2(oe),
                 .probe3(control));
endmodule
