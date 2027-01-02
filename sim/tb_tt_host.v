`timescale 1ns/1ps
// Replay host inputs only. MISO is wired from the DUT, not the Python model.
module tb_tt_host;
  reg clk = 0, rst_n = 0;
  reg [7:0] ui = 0;
  wire [7:0] uo, data, oe;
  wire selected = oe[3] && !data[3];
  wire miso = selected && !data[0];
  tt_um_edgeweave dut(.clk(clk), .rst_n(rst_n), .ena(1'b1),
    .ui_in(ui), .uo_out(uo), .uio_in({6'b0, miso, 1'b0}),
    .uio_out(data), .uio_oe(oe));

  reg [32:0] trace [0:`CYCLES-1];
  reg [23:0] expected;
  reg prev_cs_active = 0, prev_sck = 0;
  reg [7:0] tx;
  integer i, edges = 0, frames = 0, aborted = 0;
  initial begin
    $readmemh("host.hex", trace);
    for (i = 0; i < `CYCLES; i = i + 1) begin
      {rst_n, ui, expected} = trace[i];
      #5 clk = 1;
      #5 clk = 0;
      if ({uo, data, oe} !== expected || ^expected === 1'bx || ui[7] !== 0)
        $fatal(1, "cycle %0d ui=%h expected UO/data/OE=%h got %h",
               i, ui, expected, {uo, data, oe});

      // Independent MSB-first mode-0 decoder, including the aborted frame.
      if (selected) begin
        if (oe !== 8'h0d) $fatal(1, "incorrect SPI direction at cycle %0d", i);
        if (data[2] && !prev_sck) begin
          case (frames)
            0: tx = edges/8;
            1: tx = 15 - edges/8;
            2: tx = (edges/8)*73 + 5;
            default: $fatal(1, "unexpected extra frame");
          endcase
          if (edges >= 128 || data[0] !== tx[7-edges%8])
            $fatal(1, "frame %0d MOSI bit %0d", frames, edges);
          edges = edges + 1;
        end
      end else if (prev_cs_active) begin
        if (!rst_n && frames == 2 && edges == 0) aborted = aborted + 1;
        else if (edges == 128 && rst_n) frames = frames + 1;
        else $fatal(1, "short transfer at cycle %0d, %0d bits", i, edges);
        edges = 0;
      end
      prev_cs_active = selected;
      prev_sck = data[2];
    end
    if (frames != 3 || aborted != 1 || oe !== 0 || uo[7:6] !== 0 || uo[4:0] !== 1)
      $fatal(1, "bad final state: frames=%0d aborted=%0d uo=%h oe=%h", frames, aborted, uo, oe);
    $display("PASS 3 x 128 MOSI bits, reset before stalled frame clocks, final release");
    $finish;
  end
endmodule
