`timescale 1ns/1ps
module tb_selftest;
  reg clk=0, reset=1, inject=0;
  wire [3:0] led;
  selftest board(clk,reset,inject,led);
  always #5 clk=!clk;
  task trial(input bad);
    begin
      reset=1; inject=bad;
      repeat(8) @(negedge clk);
      reset=0;
      // A normal run finishes in under 6000 clocks. Avoid simulating
      // thousands of idle memory clocks on a synthesized netlist.
      repeat(6500) @(negedge clk);
      if (led !== (bad ? 4'b1011 : 4'b0111) || board.oe !== 0)
        $fatal(1,"fault=%b LEDs=%b phase=%d ticks=%d addr=%d",bad,led,board.phase,board.ticks,board.addr);
      $display("PASS board fault=%b LEDs=%b",bad,led);
    end
  endtask
  initial begin
    trial(0); trial(1); trial(0);
    $finish;
  end
endmodule
