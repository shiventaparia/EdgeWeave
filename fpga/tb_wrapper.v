`timescale 1ns/1ps
// Behavioral debug-IP stubs used only in this test, not in the board build.
module edge_vio(input clk, input [7:0] probe_in0, output reg [13:0] probe_out0=0); endmodule
module edge_ila(input clk, input [7:0] probe0,probe1,probe2,input [13:0] probe3); endmodule
module tb_wrapper;
 reg sysclk=0; always #4 sysclk=~sysclk;
 pynq_demo demo(sysclk);
 reg [23:0] pulse [0:4], uart [0:22];
 reg [9:0] observed;
 reg req=0;
 integer i;
 time start;
 string pulse_file,uart_file;
 task nib;
   input [3:0] data;
   begin
     @(negedge sysclk); demo.vio_i.probe_out0[3:0]=data;
     @(negedge sysclk); req=~req; demo.vio_i.probe_out0[4]=req;
     wait(demo.status[5]===req); @(negedge sysclk);
   end
 endtask
 task word;
   input [23:0] data;
   integer j;
   begin
     nib(1);
     for(j=5;j>=0;j=j-1) nib(data[j*4+:4]);
   end
 endtask
 initial begin
   if(!$value$plusargs("pulse=%s",pulse_file)) pulse_file="/tmp/edge-pulse.hex";
   if(!$value$plusargs("uart=%s",uart_file)) uart_file="/tmp/edge-uart.hex";
   $readmemh(pulse_file,pulse);
   $readmemh(uart_file,uart);
   repeat(3) @(negedge sysclk);
   demo.vio_i.probe_out0[5]=1;
   nib(0); for(i=0;i<5;i=i+1) word(pulse[i]); nib(2); nib(3);
   wait(demo.oe==2 && demo.driven==2); start=$time;
   wait(demo.driven==0 && demo.oe==2);
   if($time-start!=6400) $fatal(1,"Expected 800-clock pulse");
   wait(demo.status[3:0]==1);
   if(demo.oe!==0) $fatal(1,"Expected pins released");
   nib(0); for(i=0;i<23;i=i+1) word(uart[i]); nib(2); nib(3);
   wait(demo.oe==1 && demo.driven==1);
   @(negedge demo.driven[0]); #4340;
   for(i=0;i<10;i=i+1) begin
     if(demo.oe!==1) $fatal(1,"UART released prematurely");
     observed[i]=demo.driven[0]; #8680;
   end
   wait(demo.status[3:0]==1);
   if(observed!=={1'b1,8'ha6,1'b0} || demo.oe!==0) $fatal(1,"Bad UART frame or halt");
   $display("PASS: wrapper wiring, 800-clock pulse, UART A6 at 1085 clocks per bit, same instance");
   $finish;
 end
 initial begin #150000; $fatal(1,"test timed out"); end
endmodule
