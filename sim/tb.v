`timescale 1ns/1ps
module tb;
 reg clk=0;
 always #5 clk=~clk;
 reg rst_n=0, h_req=0;
 reg [3:0] h_data=0;
 reg [7:0] pad_in=0;
 wire h_ack, busy;
 wire [3:0] status;
 wire [7:0] pad_out,pad_oe,samples;
 wire [1:0] unused_samples;
  edgeweave #(.WATCHDOG(24'd4096),.ADDR_BITS(6)) dut(clk,rst_n,h_data,h_req,h_ack,busy,status,
                                     pad_in,pad_out,pad_oe,{unused_samples,samples});
 integer i,k;
 reg [23:0] uart_words [0:22];
 reg [9:0] frame;
 task n;
   input [3:0] val;
   begin
     @(negedge clk); #1; h_data=val;
     #2; h_req=~h_req;
     wait (h_ack===h_req);
     @(negedge clk);
   end
 endtask
 task word;
   input [23:0] w;
   integer j;
   begin n(1); for(j=5;j>=0;j=j-1) n(w[j*4 +: 4]); end
 endtask
 task expect_stop;
   input [3:0] s;
   begin
     wait(!busy); @(negedge clk);
     if(status!==s || pad_oe!==0) $fatal(1,"status/oe %h %h, expected %h/0",status,pad_oe,s);
   end
 endtask
 task pulse;
   input [7:0] mask;
   input integer cycles;
   time t0;
   begin
     wait(pad_oe===mask && pad_out===mask); t0=$time;
     wait(pad_out===0 && pad_oe===mask);
     if ($time-t0 != cycles*10) $fatal(1,"pulse %0t expected %d cycles",$time-t0,cycles);
   end
 endtask
 initial begin
   $dumpfile("edgeweave.vcd"); $dumpvars(0,tb);
   repeat(3) @(negedge clk); rst_n=1;
   n(3); expect_stop(6);
   n(0); word(24'h100101); n(3); expect_stop(6);
   $display("PASS atomic commit / reject partial image");
   word(24'h200003); word(24'h100100); word(0); n(2);
   fork n(3); pulse(8'h01,4); join
   expect_stop(1);
   n(0); word(24'h100202); word(24'h200006); word(24'h100200); word(0); n(2);
   fork n(3); pulse(8'h02,7); join
   expect_stop(1);
   $display("PASS same RTL reload produces distinct lanes and exact pulse widths");
   n(0); word(24'h31000c); word(24'h400000); word(0); n(2);
   pad_in=0;
   n(3); repeat(3) @(negedge clk); pad_in=1;
   expect_stop(1); if(samples!==1) $fatal(1,"pin sample failed");
   pad_in=0; repeat(4) @(negedge clk);
   n(3); expect_stop(2);
   $display("PASS synchronized wait, sample, and timeout");
   // n(3) returns immediately before observation 1. A change before
   // observation 10 passes the two input flops in time for observation 12.
   n(3); repeat(9) @(negedge clk); pad_in=1;
   expect_stop(1); if(samples!==1) $fatal(1,"last legal observation missed");
   pad_in=0; repeat(4) @(negedge clk);
   n(3); repeat(10) @(negedge clk); pad_in=1;
   expect_stop(2); if(samples!==0) $fatal(1,"late sample accepted");
   n(0); word(24'h310000); word(0); n(2); n(3); expect_stop(5);
   n(0); word(24'hf00000); word(0); n(2); n(3); expect_stop(5);
   $display("PASS WAIT deadline, one-cycle miss, zero budget and illegal opcode");
   n(4); n(0); n(1); n(0); word(24'h100101); word(0); n(2); n(3); expect_stop(3);
   $display("PASS illegal open-drain drive is rejected");
   n(0); word(24'h100202); word(24'h200080); word(0); n(2); n(3);
   wait(pad_oe===2); n(0); // Acknowledged, ignored while running.
   if(!busy || pad_oe!==2) $fatal(1,"loader affected a running program");
   n(5); expect_stop(7);
   n(3); wait(pad_oe===2);
   @(negedge clk); h_req=0; rst_n=0;
   repeat(3) @(negedge clk);
   if(pad_oe!==0 || busy!==0) $fatal(1,"reset did not release pads");
   rst_n=1; n(3); expect_stop(6);
   $display("PASS running image insulation, host abort, reset invalidation");
   n(0); word(24'h100202); word(24'h201fff); word(0); n(2); n(3); expect_stop(4);
   $display("PASS watchdog releases driven pin during long delay");
   n(0);
   for(i=0;i<63;i=i+1) word(24'h200000);
   word(0); n(1); expect_stop(6);
   n(2); n(3); expect_stop(1);
   $display("PASS last valid memory word and overflow rejection");
   $readmemh("sim/uart_a6.hex",uart_words);
   n(0);
   for(k=0;k<23;k=k+1) word(uart_words[k]);
   n(2); n(3);
   wait(pad_oe[0] && pad_out[0]);
   @(negedge pad_out[0]);
   #520;
   for(k=0;k<10;k=k+1) begin
     if(!pad_oe[0]) $fatal(1,"UART pin released mid-frame");
     frame[k]=pad_out[0];
     #1040;
   end
   if(frame !== {1'b1,8'ha6,1'b0}) $fatal(1,"UART decoded %b",frame);
   expect_stop(1);
   $display("PASS assembled UART 8N1 frame, independently sampled at bit midpoints");
   $finish;
 end
 initial begin #200000; $fatal(1,"test timed out"); end
endmodule
