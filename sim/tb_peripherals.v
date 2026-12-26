 `timescale 1ns/1ps
module tb_peripherals;
 reg clk=0,rst=0,req=0,readback=0,upper=0;
 reg [3:0] data=0;
 reg [7:0] pins=8;
 wire [7:0] o,v,e;
 reg [23:0] rom[0:255];
 localparam [23:0] color=`GRB;
 localparam [15:0] response=16'h0060;
 integer i,j,k,h;
 reg [7:0] reply;
 reg [15:0] sent;
 always #41.667 clk=~clk;
 tt_um_edgeweave dut(.ui_in({1'b0,readback,upper,req,data}),.uo_out(o),.uio_in(pins),
    .uio_out(v),.uio_oe(e),.ena(1'b1),.clk(clk),.rst_n(rst));
 task tick; begin @(negedge clk); end endtask
 task nib(input [3:0] d); begin
    tick;data=d;#5;req=~req;
    do tick; while(o[5]!==req);
    if(o[3:0]!==0) $fatal(1,"load");
 end endtask
 task load(input integer n); integer a,b; begin
    nib(0);
    for(a=0;a<n;a=a+1) begin
      nib(1);for(b=5;b>=0;b=b-1)nib(rom[a][b*4+:4]);
    end
    nib(2);nib(3);
 end endtask
 task done(input integer code);begin
    while(o[4]) tick;
    if(o[3:0]!==code || e!==0)$fatal(1,"bad exit %h",o);
 end endtask
 task level(input integer value,input integer clocks);integer t;begin
    for(t=0;t<clocks;t=t+1)begin
       tick;if(e!==1 || v!==value)$fatal(1,"pixel %d",i);
    end
 end endtask
 initial begin #20000000;$fatal(1,"timeout");end
 initial begin
    repeat(8)tick;rst=1;
    $readmemh("target.hex",rom,0,`TARGET-1);
    load(`TARGET);
    for(k=0;k<3;k=k+1)begin
      if(k)nib(3);
      h=12+3*k;
      repeat(6)tick;pins[3]=0;
      for(i=15;i>=0;i=i-1)begin
        pins[0]=(16'hd000>>i)&1;
        repeat(h-3)tick;
        repeat(3)begin
          tick;
          if(e!==(i<8?2:0) || (i<8 && v[1]!==response[i]))$fatal(1,"setup %d",i);
        end
        pins[2]=1;
        repeat(h)begin tick;if(i<8 && v[1]!==response[i])$fatal(1,"hold");end
        pins[2]=0;
      end
      repeat(h)tick;pins[3]=1;done(1);
    end
    nib(3);pins=0;repeat(12)tick;pins=4;done(8);
    pins=8;nib(3);pins=0;done(2);
    $display("PASS SPI peripheral D0 -> 60, 12/15/18 tick halves, wrong command and stalled clock");
    $readmemh("pixel.hex",rom,0,`PIXEL-1);
    load(`PIXEL); level(0,3600);
    for(i=23;i>=0;i=i-1)begin
       h=color[i]?10:4;level(1,h);level(0,15-h);
    end
    level(0,3600);tick;done(1);
    $display("PASS WS2812B GRB %h, 24 pulse widths and reset intervals",color);
    $readmemh("sensor.hex",rom,0,`SENSOR-1);
    load(`SENSOR);
    while(e!==13 || v[3])tick;
    for(i=15;i>=0;i=i-1)begin
       pins[1]=response[i];
       for(j=0;j<24;j=j+1)begin
         if(e!==13 || v[3]!==0 || v[2] !== (j>=12))$fatal(1,"sensor timing");
         if(j==12)sent[i]=v[0];
         tick;
       end
    end
    done(1);readback=1;tick;reply[3:0]=o[3:0];upper=1;tick;reply[7:4]=o[3:0];
    if(sent!==16'hd000 || reply!==8'h60)$fatal(1,"sensor");
    $display("PASS simulated BME280 ID over 16 SPI clocks");
    $finish;
 end
endmodule
