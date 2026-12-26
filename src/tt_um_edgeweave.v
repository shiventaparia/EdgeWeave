`timescale 1ns/1ps
// Tiny Tapeout pin mapping. See BUILD_HISTORY.md for revision-specific evidence.
module tt_um_edgeweave (
  input wire [7:0] ui_in, output wire [7:0] uo_out,
  input wire [7:0] uio_in, output wire [7:0] uio_out, uio_oe,
  input wire ena, clk, rst_n
);
  wire ack, busy;
  wire [3:0] status;
  wire [7:0] samples;
  wire [7:0] oe;
  // ui_in[5] selects a nibble of the latest sample byte in read mode.
  // Mode is sampled only by host and should be read after busy falls.
  edgeweave core(clk, rst_n & ena, ui_in[3:0], ui_in[4], ack, busy, status,
                 uio_in, uio_out, oe, samples);
  assign uio_oe = (rst_n && ena) ? oe : 8'b0;
  assign uo_out = {2'b00, ack, busy, ui_in[6] ?
                  (ui_in[5] ? samples[7:4] : samples[3:0]) : status};
endmodule
