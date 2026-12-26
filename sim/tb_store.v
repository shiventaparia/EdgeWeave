`timescale 1ns/1ps
// Compare every interface output every cycle, and all bits after each load.
module tb_store;
  reg clk=0, rst_n=0, req=0;
  reg [3:0] data=0;
  reg [7:0] pads=0;
  wire ack0, ack1, run0, run1;
  wire [3:0] st0, st1;
  wire [7:0] val0, val1, oe0, oe1, sample0, sample1;
  wire [1:0] unused_sample0;
  edgeweave_ref ref_i(clk,rst_n,data,req,ack0,run0,st0,pads,val0,oe0,{unused_sample0,sample0});
  wire [1:0] unused_sample1;
  edgeweave dut(clk,rst_n,data,req,ack1,run1,st1,pads,val1,oe1,{unused_sample1,sample1});
  always #42 clk=~clk;
  always @(negedge clk) begin
    if ({ack0,run0,st0,val0,oe0,sample0} !== {ack1,run1,st1,val1,oe1,sample1})
      $fatal(1,"store mismatch at time %t",$time);
    pads <= pads+1;
  end
  task nib(input [3:0] n);
    begin
      @(negedge clk); data=n; #5; req=~req;
      wait(ack0===req);
    end
  endtask
  task word(input [23:0] op);
    integer k;
    begin
      nib(1);
      for(k=5;k>=0;k=k-1) nib(op[k*4+:4]);
    end
  endtask
  integer i,j;
  reg [23:0] pattern;
  initial begin
    repeat(4) @(negedge clk); rst_n=1;
    nib(0); word(24'h10ffff);
    // Reset while the final APPEND write is pending.
    @(negedge clk); rst_n=0; req=0;
    repeat(3) @(negedge clk); rst_n=1;
    nib(3); @(negedge clk);
    if(st1!==6) $fatal(1,"reset retained valid image");
    for(j=0;j<3;j=j+1) begin
      nib(0);
      for(i=0;i<256;i=i+1) begin
        pattern={i[7:0],i[7:0]^8'ha5,~i[7:0]};
        if(j==2) word(i==255 ? 24'b0 : (24'h10ff00 | i));
        else word(j==0 ? pattern : ~pattern);
      end
      nib(2);
      for(i=0;i<256;i=i+1)
        if(dut.mem[i]!==ref_i.mem[i] || ^dut.mem[i]===1'bx)
          $fatal(1,"bad row %d in pass %d",i,j);
    end
    nib(3);
    for(i=0;i<255;i=i+1) begin
      @(posedge clk); @(negedge clk);
      if(oe1!==255 || val1!==i[7:0]) $fatal(1,"bad drive %d",i);
    end
    @(negedge clk);
    if(run1!==0 || oe1!==0 || st1!==1) $fatal(1,"bad halt");
    $display("PASS IHP and reference: reset during write, 3 x 256 rows, 255 drives and release");
    $finish;
  end
  initial begin #3000000; $fatal(1,"store test timed out"); end
endmodule
