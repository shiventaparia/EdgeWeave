 `timescale 1ns/1ps
module tb_stream;
 reg clk=0, rst=0, req=0, rd=0, hi=0, miso=0;
 reg [3:0] data=0;
 wire [7:0] o,v,e;
 wire ready=o[7], valid=o[6], busy=o[4];
 reg [23:0] rom[0:255];
 reg [7:0] got;
 integer i,j,k,pass,edges,cycles,last,frames;
 always #41.667 clk=~clk;
 tt_um_edgeweave dut(.ui_in({1'b0,rd,hi,req,data}),.uo_out(o),.clk(clk),
   .rst_n(rst),.ena(1'b1),.uio_in({6'b0,miso,1'b0}),.uio_out(v),.uio_oe(e));
 task tick;begin @(negedge clk);end endtask
 task nib(input [3:0] d); begin
    tick; data=d; #4;req=~req;
    do tick; while(o[5]!==req);
 end endtask
 task readbyte;begin
    rd=1;hi=0;tick;got[3:0]=o[3:0];hi=1;tick;got[7:4]=o[3:0];rd=0;tick;
 end endtask
 task load(input integer n);integer a,b;begin
    nib(0);
    for(a=0;a<n;a=a+1)begin
       nib(1);for(b=5;b>=0;b=b-1)nib(rom[a][4*b+:4]);
    end
    nib(2);
    for(a=0;a<n;a=a+1)for(b=2;b>=0;b=b-1)begin
       nib(8);readbyte;
       if(got!==rom[a][8*b+:8])$fatal(1,"readback word %0d byte %0d",a,b);
    end
    nib(8);if(o[3:0]!==6)$fatal(1,"readback overrun");
 end endtask
 function [7:0] tx(input integer a);tx=(pass*16+a)*73+5;endfunction
 function [7:0] rx(input integer a);rx=tx(a)^8'hbd;endfunction
 task send(input [7:0] d);begin
    while(!ready)tick;
    nib(6);nib(d[7:4]);nib(d[3:0]);
 end endtask
 task drain(input integer index);begin
    while(!valid)tick;
    if(index==1)repeat(300)tick;
    readbyte;
    if(!valid || got!==rx(index))$fatal(1,"lost rx %h %d",got,index);
    nib(7);
 end endtask
 reg previous,selected;
 always @(negedge clk) if(rst)begin
    cycles=cycles+1;
    if(e[3] && !v[3])begin
       if(!selected)begin frames=frames+1; miso=rx(0)>>7; end
       if(e!==13)$fatal(1,"direction");
       if(v[2] && !previous)begin
          if(edges>=128 || v[0]!==((tx(edges/8)>>(7-edges%8))&1))$fatal(1,"MOSI %d",edges);
          if(edges%8!=0 && cycles-last!=12)$fatal(1,"low width");
          last=cycles;edges=edges+1;
       end
       if(!v[2] && previous)begin
          if(cycles-last!=12)$fatal(1,"high width");
          last=cycles;
          miso=rx(edges/8)>>(7-edges%8);
       end
    end
    previous=v[2];selected=e[3] && !v[3];
 end
 initial begin #15000000;$fatal(1,"stream timeout");end
 initial begin
    cycles=0;frames=0;edges=0;pass=0;
    repeat(6)tick;rst=1;
    for(i=0;i<256;i=i+1)rom[i]=(i*24'h92c55b)^24'h55aaaa;
    load(256);
    $display("PASS 256-word readback, 768 bytes and bounds");
    $readmemh("stream.hex",rom,0,`N-1);
    load(`N);
    for(pass=0;pass<2;pass=pass+1)begin
      edges=0;frames=0;nib(9);repeat(40)tick;
      if(!busy || edges!=0)$fatal(1,"TX stall");
      send(tx(0));send(tx(1));
      for(i=0;i<16;i=i+1)begin
        drain(i);if(i<14)send(tx(i+2));
      end
      while(busy)tick;
      if(o[3:0]!==1 || e!==0 || valid || edges!=128 || frames!=1)$fatal(1,"frame");
    end
    $display("PASS two 16-byte full duplex SPI frames, one load, TX/RX stalls and final drain");
    nib(9);repeat(20)tick;nib(5);
    if(busy || e!==0 || o[3:0]!==7)$fatal(1,"stop");
    nib(4);nib(0);nib(1);nib(9);send(8'hff);repeat(24)tick;
    if(busy || o[3:0]!==3 || e!==0)$fatal(1,"OD");
    $display("PASS STOP and illegal open-drain shift");
    $finish;
 end
endmodule
