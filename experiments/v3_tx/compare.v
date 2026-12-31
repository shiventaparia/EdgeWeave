`timescale 1ns/1ps
module tt_um_edgeweave (
  input wire [7:0] ui_in, output wire [7:0] uo_out,
  input wire [7:0] uio_in, output wire [7:0] uio_out, uio_oe,
  input wire ena, clk, rst_n
);
  wire [7:0] ref_out, ref_pads, ref_oe;
  // The routed top lists the pins in a different order from the RTL.
  v2 baseline(.ui_in(ui_in), .uo_out(ref_out), .uio_in(uio_in),
              .uio_out(ref_pads), .uio_oe(ref_oe), .ena(ena), .clk(clk), .rst_n(rst_n));
  v3 candidate(.ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in),
               .uio_out(uio_out), .uio_oe(uio_oe), .ena(ena), .clk(clk), .rst_n(rst_n));

  wire [23:0] observed = {uo_out, uio_out, uio_oe};
  wire [23:0] expected = {ref_out, ref_pads, ref_oe};
  integer cycles = 0;
  // The host changes inputs at negedge. Sample before the next state update.
  always @(posedge clk) if (rst_n && ena) begin
    cycles = cycles + 1;
    if ((^observed === 1'bx) || observed !== expected)
      $fatal(1, "pin mismatch at %0d, V2=%h V3=%h", cycles, expected, observed);
  end
  final begin
    if (!cycles) $error("no active cycles compared");
    $display("V2/V3 pin comparisons: %0d cycles", cycles);
  end
endmodule
