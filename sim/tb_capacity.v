`timescale 1ns/1ps
module tb_capacity;
  reg clk=0; always #5 clk=~clk;
  reg rst_n=0,req=0;
  reg [3:0] host=0;
  wire ack,busy;
  wire [3:0] status;
  wire [7:0] pins,oe,samples;
  wire [1:0] unused_samples;
  edgeweave dut(clk,rst_n,host,req,ack,busy,status,8'h0,pins,oe,{unused_samples,samples});
  task nib;
    input [3:0] v;
    begin @(negedge clk); host=v; #1; req=~req; wait(ack===req); @(negedge clk); end
  endtask
  task word;
    input [23:0] w;
    integer k;
    begin nib(1); for(k=5;k>=0;k=k-1) nib(w[k*4+:4]); end
  endtask
  integer i;
  initial begin
    repeat(4) @(negedge clk); rst_n=1;
    nib(0); word(24'h7000ff);
    for(i=1;i<255;i=i+1) word(24'h000001);
    word(24'h400000);
    nib(1);
    if(status!==6) $fatal(1,"257th append was accepted");
    nib(2); nib(3); wait(!busy); @(negedge clk);
    if(status!==5 || oe!==0 || samples!==0)
      $fatal(1,"256 word image wrapped or branch lost high address");
    $display("PASS 256-word image, 8-bit branch to word 255, overflow rejection and no PC wrap");
    nib(0); word(24'h8000ff); nib(2); nib(3); wait(!busy); @(negedge clk);
    if(status!==5 || oe!==0) $fatal(1,"invalid jump not rejected");
    $display("PASS out-of-image jump fails closed");
    nib(0); word(24'h800002); word(24'h000001); word(24'h000000);
    nib(2); nib(3); wait(!busy); @(negedge clk);
    if(status!==1) $fatal(1,"JMP within image did not reach success halt");
    $display("PASS in-image unconditional jump reaches target");
    $finish;
  end
  initial begin #1000000; $fatal(1,"testbench timed out"); end
endmodule
