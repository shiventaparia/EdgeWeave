`timescale 1ns/1ps
// Cycle-by-cycle differential testbench for isa_model.py vs rtl/edgeweave.v.
module tb_diff;
  parameter integer CYCLES = 1;
  parameter [23:0] WATCHDOG = 24'd64;
  reg clk = 0;
  reg rst_n = 0;
  reg [3:0] h_data = 0;
  reg h_req = 0;
  reg [7:0] pad_in = 0;
  wire h_ack, busy;
  wire [3:0] status;
  wire [7:0] pad_out, pad_oe;
  wire [9:0] samples;

  reg [15:0] stim [0:CYCLES-1];
  integer i, fd;

  edgeweave #(.WATCHDOG(WATCHDOG)) dut(
    .clk(clk), .rst_n(rst_n), .h_data(h_data), .h_req(h_req),
    .h_ack(h_ack), .busy(busy), .status(status),
    .pad_in(pad_in), .pad_out(pad_out), .pad_oe(pad_oe), .samples(samples)
  );

  initial begin
    $readmemh("stim.hex", stim);
    fd = $fopen("rtl_out.hex", "w");
    if (!fd) $fatal(1, "failed to open rtl_out.hex");
    for (i = 0; i < CYCLES; i = i + 1) begin
      // Drive inputs before the rising edge; sample outputs at negedge.
      {rst_n, h_req, h_data, pad_in} = stim[i][13:0];
      #5 clk = 1;
      #5 clk = 0;
      $fdisplay(fd, "%08h", {h_ack, busy, status, pad_out, pad_oe, samples});
    end
    $fclose(fd);
    $finish;
  end
endmodule
