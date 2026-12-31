`timescale 1ns/1ps
// Pin-only comparison. Reset and reload for each payload so the previous
// failure cannot affect the following case. ACKs occur four ticks apart.
module tb_late;
  reg clk=0, rst_n=0, req=0;
  reg [3:0] data=0;
  wire [7:0] ui={3'b0,req,data};
  wire [7:0] old_out, new_out, old_oe, new_oe;
  integer b, high_starts=0, low_only_starts=0, v3_starts=0;
  reg started_high, watch_halt=0;

  always #42 clk=~clk;
  v2 reference(.ui_in(ui), .uo_out(old_out), .uio_in(8'b0), .uio_oe(old_oe),
               .uio_out(), .ena(1'b1), .clk(clk), .rst_n(rst_n));
  v3 candidate(.ui_in(ui), .uo_out(new_out), .uio_in(8'b0), .uio_oe(new_oe),
               .uio_out(), .ena(1'b1), .clk(clk), .rst_n(rst_n));

  task send(input [3:0] nib);
    begin
      @(negedge clk); data=nib; #1; req=~req;
      repeat(2) @(negedge clk);
      if (watch_halt &&
          {old_out[4:0],new_out[4:0]} !== {5'd1,5'd1}) $fatal(1,"no HALT");
      @(negedge clk);
      if ({old_out[5],new_out[5]} !== {2{req}} || ^{old_out,new_out} === 1'bx)
        $fatal(1,"broken handshake on payload %02h", b);
    end
  endtask

  task append(input [23:0] word);
    integer i;
    begin
      send(1);
      for (i=5;i>=0;i=i-1) send(word[i*4+:4]);
    end
  endtask

  task check_tail;
    begin
      if (new_out[4]) v3_starts=v3_starts+1;
      if ({new_out[7:6],new_out[4:0],new_oe} !== {2'b0,5'd6,8'b0})
        $fatal(1,"payload %02h escaped V3 TX frame",b);
    end
  endtask

  initial begin
    for (b=0;b<256;b=b+1) begin
      rst_n=0; req=0; data=0;
      repeat(6) @(negedge clk); rst_n=1;
      send(0); append(24'h200002); append(0); send(2); send(9);
      if ({old_out[4],new_out[4]} !== 2'b11) $fatal(1,"no start");
      // With TX ready high launch the next request. HALT wins one clock before ACK.
      watch_halt=1; send(6); watch_halt=0;
      if ({old_out[4:0],new_out[4:0]} !== {5'd6,5'd6}) $fatal(1,"not rejected");
      send(b[7:4]); check_tail;
      started_high=old_out[4];
      send(b[3:0]); check_tail;
      if (started_high) high_starts=high_starts+1;
      else if (old_out[4]) low_only_starts=low_only_starts+1;
      send(9);
      if (new_out[4:0] !== 5'b10000) $fatal(1,"could not reuse image %02h",b);
    end
    $display("Late TX restart cases out of 256: V2=%0d (high=%0d, low only=%0d), V3=%0d",
             high_starts+low_only_starts,high_starts,low_only_starts,v3_starts);
    if (high_starts!=32 || low_only_starts!=24 || v3_starts!=0)
      $fatal(1,"unexpected restart counts");
    $display("PASS V3 preserved the image and accepted the next STREAM in all 256 cases");
    $finish;
  end
endmodule
