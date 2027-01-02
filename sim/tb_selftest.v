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
      // Four stages (UART, WAIT, SPI, 42-byte readback + STREAM 0xA5) finish under 9000 clocks.
      repeat(10000) @(negedge clk);
      if (led !== (bad ? 4'b1011 : 4'b0111) || board.oe !== 0)
        $fatal(1,"fault=%b LEDs=%b phase=%d state=%d ticks=%d addr=%d",
               bad,led,board.phase,board.state,board.ticks,board.addr);
      $display("PASS board fault=%b LEDs=%b",bad,led);
    end
  endtask
  task stream_fault_trial;
    begin
      reset=1; inject=0;
      repeat(8) @(negedge clk);
      reset=0;
      wait(board.phase == 2'd3);
      force board.fixture = 8'h00;
      repeat(4000) @(negedge clk);
      release board.fixture;
      if (led !== 4'b1011 || board.oe !== 0)
        $fatal(1,"stream fault LEDs=%b phase=%d state=%d",led,board.phase,board.state);
      $display("PASS board stream loopback fault LEDs=%b",led);
    end
  endtask
  initial begin
    trial(0); trial(1); stream_fault_trial(); trial(0);
    $finish;
  end
endmodule
