`timescale 1ns/1ps
// One 10 ns simulation period models one engine tick. Only public pins used.
module tb_parallel;
  parameter WORDS=1;
  parameter CASES=256;
  reg clk=0, rst_n=0, req=0, samples=0, upper=0, miso=0;
  reg [3:0] host=0;
  wire [7:0] out, value, oe;
  wire ack=out[5], busy=out[4];
  wire [3:0] status=out[3:0];
  reg [23:0] image [0:WORDS-1];
  localparam [39:0] TX = 40'hd69a0071c3;
  localparam [9:0] FRAME = {1'b1,8'h55,1'b0};
  integer i, j;
  string trace;
  always #5 clk=~clk;
  tt_um_edgeweave dut(.clk(clk),.rst_n(rst_n),.ena(1'b1),
    .ui_in({1'b0,samples,upper,req,host}),.uo_out(out),
    .uio_in({6'b0,miso,1'b0}),.uio_out(value),.uio_oe(oe));

  task nib(input [3:0] data);
    integer timeout;
    begin
      @(negedge clk); host=data; #2; req=~req;
      timeout=0;
      while(ack!==req && timeout<12) begin
        @(negedge clk); timeout=timeout+1;
      end
      if(ack!==req || status!==0) $fatal(1,"host transaction failed %h status %h",data,status);
    end
  endtask

  task check_run(input [7:0] reply, input integer corrupt);
    integer t,k,bad_tick,bit_index,edges;
    reg [7:0] observed, pins;
    reg [39:0] response, sent;
    reg [9:0] received_uart;
    begin
      response={32'ha53c00ff,reply};
      // First discrepant bit takes a jump one tick after SCK rises.
      // The subsequent drive idles the bus for 25 ticks before halt 1.
      bad_tick=1248;
      if(corrupt>=0) begin
        response[39-corrupt]=~response[39-corrupt];
        bad_tick=118+24*corrupt;
      end
      sent=0; edges=0; received_uart=0; miso=0;
      nib(3);
      if(busy!==1 || oe!==0) $fatal(1,"RUN entry");
      for(t=0;t<bad_tick;t=t+1) begin
        @(negedge clk);
        if(busy!==1 || oe!==8'h1d || status!==0) $fatal(1,"drive mask or busy at tick %0d",t);
        pins=8'h18;
        if(t>=104 && t<1144) begin
          k=(t-104)/104;
          pins[4]=FRAME[k];
          if((t-104)%104==52) received_uart[k]=value[4];
        end
        if(t>=104 && t<1076) begin
          pins[3]=0;
          bit_index=(t-104)/24;
          pins[0]=TX[bit_index<40 ? 39-bit_index : 0];
          pins[2]=(t<1064 && ((t-104)%24>=12));
          // A peripheral changes MISO in response to the physical output.
          // It has the rest of the 12-tick low half-period to settle.
          if(value[3]===0 && value[2]===0 && edges<40) miso=response[39-edges];
          if((t-104)%24==12) begin
            sent={sent[38:0],value[0]}; edges=edges+1;
          end
        end
        if(value!==pins) $fatal(1,"pin mismatch at tick %0d expected %h saw %h",t,pins,value);
      end
      if(corrupt>=0) begin
        repeat(25) begin
          @(negedge clk);
          if(busy!==1 || oe!==8'h1d || value!==8'h18) $fatal(1,"bad prefix recovery");
        end
      end
      @(negedge clk);
      if(oe!==0 || busy!==0 || status!==(corrupt<0 ? 4'h1 : 4'h8))
        $fatal(1,"exit tick, status or pin release %0d",corrupt);
      if(corrupt<0) begin
        if(sent!==TX || edges!=40 || received_uart!==FRAME) $fatal(1,"wire decode");
        samples=1; upper=0; #1; observed[3:0]=out[3:0];
        upper=1; #1; observed[7:4]=out[3:0]; samples=0; upper=0;
        if(observed!==reply) $fatal(1,"SPI reply %h expected %h",observed,reply);
      end
    end
  endtask

  initial begin
    if($value$plusargs("vcd=%s",trace)) begin $dumpfile(trace); $dumpvars(0,tb_parallel); end
    $readmemh("sim/parallel.hex",image);
    repeat(6) @(negedge clk); rst_n=1;
    nib(4); nib(0); nib(0); nib(0);
    for(i=0;i<WORDS;i=i+1) begin
      nib(1);
      for(j=5;j>=0;j=j-1) nib(image[i][4*j+:4]);
    end
    nib(2);
    for(i=0;i<CASES;i=i+1) check_run((i*73+11)&255,-1);
    for(i=0;i<32;i=i+1) check_run(8'h5a,i);
    check_run(8'ha6,-1);
    $display("PASS simultaneous UART TX and SPI mode 0, %0d replies, 32 prefix faults and clean restart", CASES);
    $finish;
  end
endmodule
