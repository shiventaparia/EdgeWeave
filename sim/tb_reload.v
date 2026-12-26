`timescale 1ns/1ps
// Reload UART TX, UART RX and PS/2 RX into one DUT. One 10 ns
// testbench clock represents one cycle at the intended 12 MHz.
module tb_reload;
  reg clk=0, rst_n=0, req=0, data=1, ps_clk=1;
  reg [3:0] host=0;
  wire ack, busy;
  wire [3:0] status;
  wire [7:0] value, oe, samples;
  reg [23:0] image [0:26];
  reg [23:0] uart [0:22];
  reg [23:0] uart_rx [0:11];
  reg receiving=0;
  reg [9:0] uart_frame;
  integer i, bit_index, phase, low_ticks, high_ticks;
  always #5 clk = ~clk;
  wire [1:0] unused_samples;
  edgeweave dut(clk, rst_n, host, req, ack, busy, status,
                {6'b0,ps_clk,data}, value, oe, {unused_samples,samples});

  always @(negedge clk)
    if (receiving && oe !== 0) $fatal(1, "receiver drove the bus");

  task nib;
    input [3:0] v;
    begin
      @(negedge clk); host=v; #2; req=~req;
      wait(ack===req); @(negedge clk);
    end
  endtask
  task word;
    input [23:0] w;
    integer k;
    begin
      nib(1);
      for(k=5;k>=0;k=k-1) nib(w[k*4+:4]);
    end
  endtask

  // The source is independent of the 104-clock receive loop. Its bit
  // period is in testbench time units, and it need not be a whole clock.
  task send_uart;
    input [7:0] payload;
    input integer bit_period;
    input stop_bit;
    reg [9:0] frame;
    integer k;
    begin
      frame={stop_bit,payload,1'b0};
      // A clock edge occurs 75 time units after nib() returns.
      // Exercise both sides of it without a zero-time simulation race.
      nib(3); #(payload[0] ? 74 : 76);
      for (k=0; k<10; k=k+1) begin
        data=frame[k]; #(bit_period);
      end
      data=1;
      wait(!busy); @(negedge clk);
      if (status !== (stop_bit ? 1 : 8))
        $fatal(1,"UART byte=%h period=%d status=%h",payload,bit_period,status);
      if (stop_bit)
        for (k=0; k<8; k=k+1)
          if (samples[7-k] !== payload[k]) $fatal(1,"UART sample mismatch %h",payload);
    end
  endtask

  // This independent sender has no knowledge of the receiver program.
  // Put data on the bus 120 ticks before falling CLK (10 us at 12 MHz).
  task send_frame;
    input [7:0] payload;
    input [10:0] flip;
    input integer nbits;
    input [3:0] expected;
    reg [10:0] frame;
    integer k;
    begin
      frame = {1'b1, ~^payload, payload, 1'b0} ^ flip;
      nib(3);
      if (busy !== 1) $fatal(1, "start rejected");
      #(phase);
      for (k=0; k<nbits; k=k+1) begin
        #((high_ticks-120)*10); data=frame[k];
        #1200; ps_clk=0;
        #(low_ticks*10); ps_clk=1;
      end
      data=1;
      wait(!busy); @(negedge clk);
      if (status !== expected)
        $fatal(1, "byte=%h flip=%h length=%d status=%h expected=%h",
               payload, flip, nbits, status, expected);
      if (expected == 1)
        for (k=0; k<8; k=k+1)
          if (samples[7-k] !== payload[k]) $fatal(1, "bad byte %h: %h",payload,samples);
    end
  endtask

  initial begin
    $readmemh("sim/ps2_rx.hex",image);
    $readmemh("sim/uart_a6.hex",uart);
    $readmemh("sim/uart_rx.hex",uart_rx);
    repeat(4) @(negedge clk); rst_n=1;
    nib(0); for (i=0; i<23; i=i+1) word(uart[i]); nib(2); nib(3);
    wait(oe[0] && value[0]);
    @(negedge value[0]); #520;
    for (i=0; i<10; i=i+1) begin
      if (oe !== 1) $fatal(1,"UART pin released");
      uart_frame[i]=value[0]; #1040;
    end
    wait(!busy);
    if (uart_frame !== {1'b1,8'ha6,1'b0} || status !== 1 || oe !== 0)
      $fatal(1,"UART failure before reload");
    receiving=1;
    nib(0); for (i=0; i<12; i=i+1) word(uart_rx[i]); nib(2);
    for (i=0; i<256; i=i+1) begin
      send_uart(i,1019,1);
      send_uart(i,1040,1);
      send_uart(i,1061,1);
    end
    send_uart(8'ha6,1040,0);
    nib(3); #73; data=0; #200; data=1;
    wait(!busy);
    if (status !== 8) $fatal(1,"false UART start accepted");
    $display("PASS UART RX 256 bytes x 3 bit periods, bad stop and false start rejected");
    nib(4); nib(0); nib(3);
    nib(0); for (i=0; i<27; i=i+1) word(image[i]); nib(2);
    for (i=0; i<256; i=i+1) begin
      phase = (i%4)*2;  // avoid racing the DUT posedge at phase 5
      low_ticks = 360 + (i*31)%241;
      high_ticks = 360 + (i*67)%241;
      send_frame(i,0,11,1);
    end
    $display("PASS same instance: UART TX A6 -> UART RX -> PS/2 RX, no reset");
    $display("PASS PS/2 all 256 bytes, four phases, variable clock");
    // Flip each wire bit separately, leaving the original parity in place.
    for (bit_index=0; bit_index<11; bit_index=bit_index+1)
      send_frame(8'h1c,11'b1 << bit_index,11,8);
    $display("PASS PS/2 all 11 single-bit corruptions of 1C rejected");
    for (i=0; i<11; i=i+1) send_frame(8'h1c,0,i,2);
    ps_clk=0; nib(3); wait(!busy);
    if (status !== 2) $fatal(1,"stuck-low clock accepted");
    ps_clk=1;
    send_frame(8'h1c,0,11,1);
    $display("PASS PS/2 prefixes 0..10 and stuck-low clock time out, clean retry succeeds");
    $finish;
  end
  initial begin #50000000; $fatal(1,"reload regression timeout"); end
endmodule
