`timescale 1ns/1ps
module tb_i2c_transfer;
  parameter WORDS=202;
  reg clk=0; always #42 clk=~clk;
  reg rst_n=0, req=0, target_sda=0, target_scl=0, armed=0;
  reg [3:0] host=0;
  wire ack,busy;
  wire [3:0] status;
  wire [7:0] value,oe;
  wire sda=!(oe[0] || target_sda), scl=!(oe[1] || target_scl);
`ifdef TT_TOP
  reg read_sample=0, upper=0;
  reg [7:0] samples;
  wire [7:0] uo;
  assign {ack,busy,status}=uo[5:0];
  tt_um_edgeweave dut (
    .ui_in({1'b0,read_sample,upper,req,host}), .uo_out(uo),
    .uio_in({6'b0,scl,sda}), .uio_out(value), .uio_oe(oe),
    .ena(1'b1), .clk(clk), .rst_n(rst_n));
`else
  wire [7:0] samples;
  wire [1:0] unused_samples;
  edgeweave dut(clk,rst_n,host,req,ack,busy,status,{6'b0,scl,sda},value,oe,{unused_samples,samples});
`endif
  reg [23:0] image[0:WORDS-1];
  integer starts=0, stops=0, rises=0, nak=-1;
  reg active=0;
  reg [7:0] b0=0,b1=0,b2=0;
  reg read_not_acked=0;
  reg [7:0] target_data=8'hb3;
  time released,bus_high;
  // Compare observable outputs from the run acknowledgment onward.
  // Loading has a different duration for each program.
  integer trace=0;
  string trace_file;
  reg previous_busy = 0;
  initial if ($value$plusargs("trace=%s", trace_file)) begin
    trace = $fopen(trace_file, "w");
    if (!trace) $fatal(1, "cannot open trace");
  end
  always @(negedge clk) begin
    if (trace && (busy || previous_busy))
      $fstrobe(trace, "%b %h %h %h %b%b", busy, status, oe, value, scl, sda);
    previous_busy <= busy;
  end
  task nib;
    input [3:0] v;
    begin @(negedge clk); host=v; #7; req=~req; wait(ack===req); @(negedge clk); end
  endtask
  task word;
    input [23:0] w;
    integer k;
    begin nib(1); for(k=5;k>=0;k=k-1) nib(w[k*4+:4]); end
  endtask
  task clear;
    begin starts=0; stops=0; rises=0; active=0; b0=0; b1=0; b2=0; read_not_acked=0; end
  endtask
  task finish_run;
    input [3:0] expect_status;
    input integer expect_starts;
    input integer expect_stops;
    begin
      wait(!busy); @(negedge clk);
      if(status!==expect_status || starts!=expect_starts || stops!=expect_stops ||
         oe!==0 || (expect_status!=2 && target_sda!==0))
        $fatal(1,"status %h START %0d STOP %0d OE %h slave SDA %b",
               status,starts,stops,oe,target_sda);
      // Record final status before sample reads or the next target stimulus.
      #1;
`ifdef TT_TOP
      read_sample=1; upper=0; #2; samples[3:0]=uo[3:0];
      upper=1; #2; samples[7:4]=uo[3:0];
      read_sample=0; upper=0; #2;
`endif
    end
  endtask
  // Monitor bus edges, without DUT pc or internal register access.
  always @(negedge sda) if(armed && scl) begin
    if(starts==1 && rises!=19) $fatal(1,"repeated START before payload complete: %0d",rises);
    active=1; starts=starts+1; rises=0;
  end
  always @(posedge sda) if(armed && scl && active) begin
    active=0; stops=stops+1;
  end
  always @(posedge scl) if(armed && active) begin
    rises=rises+1;
    if(starts==1) begin
      if(rises<=8) b0={b0[6:0],sda};
      if(rises>=10 && rises<=17) b1={b1[6:0],sda};
      if(rises==9 && sda !== (nak==0)) $fatal(1,"bad write address ACK");
      if(rises==18 && sda !== (nak==1)) $fatal(1,"bad register ACK");
    end else if(starts==2) begin
      if(rises<=8) b2={b2[6:0],sda};
      if(rises==9 && sda !== (nak==2)) $fatal(1,"bad read address ACK");
      if(nak!=2 && rises>=10 && rises<=17 && sda!==target_data[17-rises])
        $fatal(1,"read data corrupt / controller drove SDA");
      if(rises==18) read_not_acked=sda;
    end
  end
  always @(negedge scl) if(armed && active) begin
    if(starts==1) begin
      target_sda=(rises==8 && nak!=0) || (rises==17 && nak!=1);
    end else if(starts==2) begin
      if(rises==8) target_sda=(nak!=2);
      else if(rises>=9 && rises<=16 && nak!=2) target_sda=~target_data[16-rises];
      else target_sda=0;
    end
  end
  always @(negedge clk) if(armed && (oe & value)!=0)
    $fatal(1,"controller drove open drain high");

  integer n;
  initial begin
    $readmemh("sim/i2c_reg_read.hex",image);
    repeat(4) @(negedge clk); rst_n=1;
    nib(4); nib(0); nib(3);
    nib(0); for(n=0;n<WORDS;n=n+1) word(image[n]); nib(2);
    armed=1;
    fork
      nib(3);
      begin
        // Slave stretches the read phase, not just the initial address.
        wait(starts==2 && rises==11 && oe[1]); @(negedge clk); target_scl=1;
        wait(!oe[1]); released=$time;
        repeat(23) @(negedge clk); target_scl=0;
        @(posedge scl); bus_high=$time;
        if(bus_high-released<1800) $fatal(1,"short clock stretch");
      end
    join
    finish_run(1,2,1);
    if(b0!==8'ha4 || b1!==8'h19 || b2!==8'ha5 || samples!==8'hb3 ||
       !read_not_acked || rises!=19) $fatal(1,"bad transfer: %h %h %h %h",b0,b1,b2,samples);
    $display("PASS I2C A4/19 repeated START A5/B3, final master NACK/STOP, data-phase clock stretch");
    clear; target_data=8'h4c; nib(3); finish_run(1,2,1);
    if(samples!==8'h4c || !read_not_acked || rises!=19) $fatal(1,"second target byte corrupt");
    $display("PASS same loaded image samples different read byte 4C");
    for(n=0;n<3;n=n+1) begin
      clear; nak=n; nib(3); finish_run(8,n==2?2:1,1);
      if(rises != (n==1?19:10) || samples[0]!==1)
        $fatal(1,"NACK stage %0d not aborted after ACK slot; clocks %0d",n,rises);
      $display("PASS I2C software abort/STOP on NACK stage %0d",n);
    end
    clear; nak=-1; target_scl=1; nib(3); finish_run(2,0,0);
    $display("PASS I2C busy bus times out before START and releases both pins");
    target_scl=0; clear;
    fork
      nib(3);
      begin
        wait(starts==2 && rises==11 && oe[1]); @(negedge clk); target_scl=1;
      end
    join
    finish_run(2,2,0);
    $display("PASS I2C stuck clock mid-read times out and releases both pins");
    $finish;
  end
  initial begin #9000000; $fatal(1,"testbench timed out"); end
endmodule
