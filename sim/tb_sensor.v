 `timescale 1ns/1ps
module tb_sensor;
  reg clk=0,rst=0;
  reg [15:0] reply=16'h0060, received;
  wire cs,sck,mosi;
  wire [3:0] led;
  always #41.667 clk=~clk;
  sensor dut(clk,rst,reply[15],cs,sck,mosi,led);
  integer edges=0;
  always @(posedge sck) begin
    if(cs!==0)$fatal(1,"CS");
    edges=edges+1;received={received[14:0],mosi};
  end
  always @(negedge sck) if(!cs) reply={reply[14:0],1'b0};
  initial begin
    repeat(4)@(negedge clk); rst=1;
    wait(led[2]);if(edges!=16 || received!==16'hd000)$fatal(1,"frame");
    reply=16'h0058;wait(led[3]);if(edges!=32)$fatal(1,"repeat");
    $display("PASS FPGA sensor loader, ID 60 accepted and 58 rejected");$finish;
  end
  initial begin #130000000;$fatal(1,"timeout led=%h edges=%d rx=%h samples=%h",led,edges,received,dut.dut.samples);end
endmodule
