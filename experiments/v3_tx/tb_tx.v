`timescale 1ns/1ps
module tb_tx;
  reg clk=0, rst_n=0, req=0;
  reg [3:0] data=0;
  wire ack, busy;
  wire [3:0] status;
  wire [7:0] value, oe;
  wire [9:0] result;
  wire ready=result[9], valid=result[8];
  integer i;
  always #5 clk=~clk;
`ifdef ROUTED_PINS
  // The hard macro exposes only TT pins and uses the production watchdog.
  wire [7:0] uo;
  tt_um_edgeweave dut(.clk(clk), .rst_n(rst_n), .ena(1'b1),
                      .ui_in({3'b000,req,data}), .uo_out(uo),
                      .uio_in(8'h01), .uio_out(value), .uio_oe(oe));
  assign {result[9:8],ack,busy,status}=uo;
  assign result[7:0]=0;  // sample read mode is not used by these tests
`else
  edgeweave #(.WATCHDOG(24'd32)) dut(clk, rst_n, data, req, ack, busy, status,
                                    8'h01, value, oe, result);
`endif

  task reset_host;
    begin
      rst_n=0; req=0; data=0;
      repeat(3) @(negedge clk);
      if ({ack,busy,status,oe,result} !== 0) $fatal(1,"reset");
      rst_n=1;
    end
  endtask

  // Check the latency as well as the result, including discarded transfers.
  task send(input [3:0] nib);
    begin
      @(negedge clk); data=nib; #1; req=~req;
      repeat(2) begin
        @(negedge clk);
        if (ack !== !req) $fatal(1,"early ack");
      end
      @(negedge clk);
      if (ack !== req) $fatal(1,"late ack");
    end
  endtask

  task word(input [23:0] w);
    integer j;
    begin
      send(1);
      for (j=5;j>=0;j=j-1) send(w[j*4+:4]);
    end
  endtask

  task run_image;
    begin
      send(9);
      if ({busy,ready,status} !== 6'b110000) $fatal(1,"stream start");
    end
  endtask

  task stopped(input [3:0] reason);
    begin
      if ({busy,ready,oe,value,status} !== {18'b0,reason})
        $fatal(1,"expected idle %d, busy=%b status=%d case=%d",reason,busy,status,i);
    end
  endtask

  // Handshakes are at relative cycles 4, 8 and 12. Force the engine to
  // terminate at each cycle from just before the header to just after data.
  task boundary(input integer at_cycle, input watchdog);
    begin
      send(0);
      if (watchdog) word(24'h800000);           // JMP 0, expires on cycle 33
      else begin word(24'h200000+at_cycle-1); word(0); end
      send(2); run_image;
      if (watchdog) repeat(33-at_cycle) @(negedge clk);
      send(6);
      if (busy !== (at_cycle>4)) $fatal(1,"header boundary %d",at_cycle);
      send(0);                                // must never invalidate COMMIT
      if (busy !== (at_cycle>8)) $fatal(1,"high boundary %d",at_cycle);
      send(9);                                // must never start a new run
      if (busy !== (at_cycle>12)) $fatal(1,"low boundary %d",at_cycle);
      @(negedge clk);
      stopped(at_cycle<4 ? 6 : (watchdog ? 4 : 1));
      run_image;                              // first real command works
    end
  endtask

  initial begin #500000; $fatal(1,"timeout"); end
  initial begin
    reset_host;
    send(0); word(24'h200002); word(0); send(2);
    run_image;
    send(6);                                  // HALT one cycle before ACK
    stopped(6);
    send(9);                                  // high nibble resembles STREAM
`ifdef WITNESS_V2
    if ({busy,ready,status} !== 6'b110000) $fatal(1,"missing V2 restart witness");
    $display("PASS reproduced V2 restart on late TX payload 9");
`else
    stopped(6); send(5); stopped(6);
    for (i=0;i<256;i=i+1) begin
      send(6); stopped(6);
      send(i[7:4]); stopped(6);
      send(i[3:0]); stopped(6);
      run_image;
      repeat(3) @(negedge clk); stopped(1);
    end
    $display("PASS rejected TX, all 256 bytes and immediate reuse");

    for (i=3;i<=13;i=i+1) begin
      boundary(i,0);
      repeat(14) @(negedge clk); stopped(1);
`ifndef ROUTED_PINS
      boundary(i,1);
      send(5); stopped(7);
`endif
    end
`ifdef ROUTED_PINS
    $display("PASS 11 HALT alignments at TT pins");
`else
    $display("PASS 11 HALT and 11 watchdog alignments");
`endif

    // First TX is queued. Reject the next one, then consume the first
    // byte during the rejected frame. Space must stay hidden until drain.
    send(0); word(24'ha00000); word(24'h200010); word(24'h900000);
    word(24'h800003); send(2); run_image;
    send(6); send(8); send(6);                // payload 86, not a new header
    if ({valid,ready} !== 2'b10) $fatal(1,"mailbox state");
    send(6); send(7);                         // no POP
    if ({busy,valid,ready,oe,value} !== {3'b110,8'h01,8'h01})
      $fatal(1,"premature ready or POP");
    send(5);                                  // no STOP
    if ({busy,valid,ready} !== 3'b111) $fatal(1,"failed to drain while busy");
    send(5); stopped(7);
    if (valid !== 1) $fatal(1,"lost pending RX");
    send(6); send(7); send(0); stopped(6);
    if (valid !== 1) $fatal(1,"idle TX payload removed RX");
    send(7);
    if (valid !== 0) $fatal(1,"real POP blocked");

    // A non-streaming run rejects TX. STOP is data until both ACKs.
    send(0); word(24'h800000); send(2); send(3);
    send(6); send(5); send(5);
    if (busy !== 1) $fatal(1,"legacy run aborted");
    send(5); stopped(7);

    // A frame interrupted after its header holds across arbitrary host
    // silence and engine timeout. Reset is the out-of-band abort.
    for (i=0;i<2;i=i+1) begin
      send(0); word(24'h800000); send(2);
      run_image; send(6);
      if (i) send(6);
`ifndef ROUTED_PINS
      repeat(80) @(negedge clk); stopped(4);
      if (!i) send(9);
      stopped(4); send(5); stopped(4);
      run_image; send(6);
      if (i) send(6);
`endif
      reset_host;
      send(4); send(6); send(6);             // OD data, never a TX command
      send(0); word(24'h200006); word(0); send(2);
      run_image;
      repeat(7) @(negedge clk); stopped(1);
    end
    $display("PASS full TX, POP, STOP, non-streaming, reset and payload 6");
`endif
    $finish;
  end
endmodule
