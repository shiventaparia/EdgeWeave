 `timescale 1ns/1ps
module tb_service;
 reg clk=0,rst=0,req=0;
 reg [3:0] nib=0;
 wire ack,busy;
 wire [3:0] status;
 wire [7:0] value,oe;
 wire [9:0] result;
 integer i;
 always #5 clk=~clk;
 edgeweave #(.WATCHDOG(24'd64)) dut(clk,rst,nib,req,ack,busy,status,8'h01,value,oe,result);
 task host(input [3:0] d);begin
   @(negedge clk);nib=d;#1;req=~req;
   do @(negedge clk);while(ack!==req);
 end endtask
 task word(input [23:0] w);integer j;begin
   host(1);for(j=5;j>=0;j=j-1)host(w[j*4+:4]);
 end endtask
 initial begin #30000;$fatal(1,"timeout");end
 initial begin
   repeat(3)@(negedge clk);rst=1;
   host(0);word(24'h100202);word(24'h400000);word(24'ha00000);word(24'h800001);host(2);
   host(9);
   for(i=0;i<32;i=i+1)begin
      repeat(24)@(negedge clk);
      if(!busy || result[8]!==1 || result[7:0]!==((1<<(i+1))-1 & 255))$fatal(1,"lost sample");
      host(7);
   end
   repeat(70)@(negedge clk);
   if(busy || oe!==0 || status!==4 || result[8]!==1)$fatal(1,"no fail-safe");
   host(7);
   if(result[8]!==0)$fatal(1,"final pop");
   host(3);repeat(10)@(negedge clk);
   if(busy || status!==5)$fatal(1,"stream opcode in legacy RUN");
   $display("PASS 32 serviced RX publications across 14 watchdog windows, then stalled host releases pins");
   $finish;
 end
endmodule
