`timescale 1ns/1ps
module tb_onewire;
  parameter WORDS=81;
  parameter CASES=256;
  // Ten simulation ns represents one 12 MHz tick, not real pad time.
  reg clk=0, rst_n=0, req=0, read_sample=0, upper=0, target_low=0;
  reg check_od=0;
  reg [3:0] host=0;
  wire [7:0] out, value, oe;
  wire ack=out[5], busy=out[4];
  wire [3:0] status=out[3:0];
  wire dq=!(oe[0] && !value[0]) && !target_low;
  reg [23:0] image[0:WORDS-1], uart[0:22];
  reg [9:0] frame;
  integer i;
  reg [7:0] payload;
  string waveform;
  always #5 clk=~clk;

  tt_um_edgeweave dut (
    .ui_in({1'b0,read_sample,upper,req,host}), .uo_out(out),
    .uio_in({7'b0,dq}), .uio_out(value), .uio_oe(oe),
    .ena(1'b1), .clk(clk), .rst_n(rst_n)
  );

  always @(negedge clk) if (check_od) begin
    if (oe[7:1] !== 0 || (oe[0] && value[0] !== 0))
      $fatal(1, "bad open-drain drive: oe=%h value=%h", oe, value);
    if (!busy && oe !== 0) $fatal(1, "bus driven while idle");
    if (target_low && dq !== 0) $fatal(1, "target low was not observed");
  end

  task nib(input [3:0] v);
    begin
      @(negedge clk); host=v;
      #2; req=~req;
      wait(ack===req); @(negedge clk);
    end
  endtask
  task word(input [23:0] w);
    integer n;
    begin
      nib(1); for(n=5;n>=0;n=n-1) nib(w[n*4+:4]);
    end
  endtask

  // Decode via pad output, not the firmware instruction stream.
  task uart_first;
    integer n;
    begin
      nib(0); for(n=0;n<23;n=n+1) word(uart[n]); nib(2); nib(3);
      wait(oe[0] && value[0]); @(negedge value[0]); #520;
      for(n=0;n<10;n=n+1) begin
        if (oe !== 1) $fatal(1, "UART pin released mid-frame");
        frame[n]=value[0]; #1040;
      end
      wait(!busy); @(negedge clk);
      if(frame !== {1'b1,8'ha6,1'b0} || status !== 1 || oe !== 0)
        $fatal(1, "UART before 1-Wire reload failed");
    end
  endtask

  task result(input [3:0] expected, input [7:0] payload);
    reg [7:0] sample;
    reg [7:0] reversed;
    integer n;
    begin
      wait(!busy); @(negedge clk);
      if(status !== expected || oe !== 0)
        $fatal(1, "expected status %h and release, got %h, oe=%h", expected, status, oe);
      if(expected==1) begin
        read_sample=1; upper=0; #1; sample[3:0]=out[3:0];
        upper=1; #1; sample[7:4]=out[3:0];
        read_sample=0; upper=0; #1;
        // The engine shifts the first bit toward MSB; wire order is LSB first.
        for(n=0;n<8;n=n+1) reversed[n]=sample[7-n];
        if(reversed !== payload)
          $fatal(1, "1-Wire payload mismatch: expected %h observed %h", payload, reversed);
      end
    end
  endtask

  task reset_pulse;
    time started;
    begin
      @(negedge dq); started=$time;
      @(posedge dq);
      if($time-started < 57600 || $time-started > 72000)
        $fatal(1, "reset not in checked 480–600 us window");
    end
  endtask

  // A pad-level target: decode write bits from pulse width; reply using timing
  // in bus-clock ticks and an independently chosen phase, not firmware delays.
  task target(input [7:0] payload, input integer variant);
    reg [15:0] command;
    time started, prior, released;
    integer n, after_reset, presence_ticks, response_ticks;
    begin
      reset_pulse();
      after_reset = (variant==0 ? 180 : (variant==1 ? 420 : 720));
      presence_ticks = (variant==0 ? 720 : (variant==1 ? 1440 : 2880));
      response_ticks = (variant==0 ? 93 : (variant==1 ? 119 : 137));
      #(10*after_reset+2); target_low=1;
      #(10*presence_ticks); target_low=0;
      released=$time; prior=0;

      for(n=0;n<16;n=n+1) begin
        @(negedge dq); started=$time;
        if(n==0 && started-released < 57600) $fatal(1, "short reset recovery: %0t from %0t to %0t (variant %0d)", started-released, released, started, variant);
        if(n>0 && (started-prior < 7200 || started-prior > 14400))
          $fatal(1, "invalid write slot length");
        @(posedge dq);
        if($time-started>=120 && $time-started<=1800) command[n]=1;
        else if($time-started>=7200 && $time-started<=14400) command[n]=0;
        else $fatal(1, "invalid write low pulse");
        prior=started;
      end
      if(command !== 16'hbecc) $fatal(1, "write command mismatch: %h", command);

      for(n=0;n<8;n=n+1) begin
        @(negedge dq); started=$time;
        if(started-prior < 7200 || started-prior > 14400)
          $fatal(1, "invalid read slot length");
        @(posedge dq);
        if($time-started < 120 || $time-started > 1800)
          $fatal(1, "invalid read initiation pulse");
        if(!payload[n]) begin
          #(10*response_ticks + 2 - ($time-started)); target_low=1;
          #(5400 - 10*response_ticks); target_low=0;
        end
        prior=started;
      end
    end
  endtask

  initial begin
    if ($value$plusargs("vcd=%s", waveform)) begin
      $dumpfile(waveform);
      $dumpvars(1,tb_onewire);
    end
    $readmemh("sim/onewire_read.hex",image);
    $readmemh("sim/uart_a6.hex",uart);
    repeat(4) @(negedge clk); rst_n=1;
    uart_first();
    check_od=1;
    nib(0); nib(4); nib(0); nib(1);
    for(i=0;i<WORDS;i=i+1) word(image[i]);
    nib(2);
    for(i=0;i<CASES;i=i+1) begin
      // Cycle through all byte values in full regression. The first
      // value is zero so even the quick test detects premature sampling.
      case (i)
        1: payload=8'hff;
        2: payload=8'ha6;
        3: payload=8'h55;
        4: payload=8'h80;
        5: payload=8'h01;
        default: payload=0;
      endcase
      if (CASES!=6) payload=i[7:0];
      fork
        target(payload,i%3);
        begin nib(3); result(1,payload); end
      join
    end
    $display("PASS same wrapper: UART TX A6 -> 1-Wire, without reset");
    $display("PASS 1-Wire decoded CC BE and received %0d distinct byte values",CASES);
    fork reset_pulse(); begin nib(3); result(2,0); end join
    target_low=1; nib(3); result(2,0); target_low=0;
    fork
      begin
        reset_pulse(); #1802; target_low=1;
        wait(!busy); @(negedge clk); #1; target_low=0;
      end
      begin nib(3); result(2,0); end
    join
    fork target(8'ha6,2); begin nib(3); result(1,8'ha6); end join
    $display("PASS no presence, bus low at start, stuck presence, then recovery");
    $finish;
  end
  initial begin #100000000; $fatal(1,"1-Wire bench timeout"); end
endmodule
