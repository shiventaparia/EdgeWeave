// Vivado simulation of board clocking, pushbuttons and visible LEDs.
`timescale 1ns/1ps
module tb_board;
  reg clk=0, inject=0, reset=0;
  wire [3:0] led;
  board dut(clk,inject,reset,led);
  always #4 clk=!clk;
  task check_led(input [3:0] expected);
    begin
      #1000000;
      if (led !== expected) $fatal(1,"Expected %b got %b",expected,led);
      $display("PASS PYNQ-Z2 LEDs %b",led);
    end
  endtask
  initial begin
    check_led(4'b0111);
    reset=1; inject=1; #2000;
    if (led !== 0) $fatal(1,"Reset failed");
    reset=0; #5000; inject=0;
    check_led(4'b1011);
    reset=1; #2000; reset=0;
    check_led(4'b0111);
    $finish;
  end
endmodule
