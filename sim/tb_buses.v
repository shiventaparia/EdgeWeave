`timescale 1ns/1ps
module tb_buses;
  reg clk=0; always #42 clk=~clk;
  reg rst_n=0, req=0;
  reg [3:0] hosts=0;
  wire ack,busy;
  wire [3:0] status;
  wire [7:0] value,oe,sample_data;
  reg i2c=0, slave_sda=0, slave_scl=0;
  reg spi_miso=0;
  wire sda = !(oe[0] || slave_sda);
  wire scl = !(oe[1] || slave_scl);
  wire [7:0] pins=i2c ? {6'b0,scl,sda} : {6'b0,spi_miso,1'b0};
  wire [1:0] unused_sample_data;
  edgeweave dut(clk,rst_n,hosts,req,ack,busy,status,pins,value,oe,{unused_sample_data,sample_data});
  reg [23:0] spi_words [0:54], i2c_words [0:63];
  reg [7:0] spi_rx=0, i2c_rx=0;
  reg [7:0] spi_target;
  integer mode, rx, edges;
  time previous_edge;
  reg selected=0;
  integer sp=0, rises=0, starts=0, stops=0;
  reg armed=0, active=0, ack_bit=1, slave_ack=1;
  time first_rise, release_time;
  task nib;
   input [3:0] val;
   begin
     @(negedge clk); hosts=val; #7; req=~req;
     wait(ack===req); @(negedge clk);
   end
  endtask
  task load_word;
    input [23:0] w;
    integer j;
    begin nib(1); for(j=5;j>=0;j=j-1) nib(w[j*4+:4]); end
  endtask

  // Independent SPI target. The capture edge is rising in modes 0/3,
  // falling in 1/2. Launch MISO on the opposite edge, MSB first.
  always @(negedge value[3]) if (armed && !i2c && oe[3]) begin
    if (value[2] !== mode[1]) $fatal(1,"wrong SCK idle polarity");
    selected=1;
    previous_edge=$time;
    spi_miso=mode[0] ? ~spi_target[7] : spi_target[7];
  end
  always @(value[2]) if (selected) begin
    if (oe !== 13 || value[3] || $time-previous_edge != 12*84)
      $fatal(1,"SPI mode %d invalid drive or half-period at edge %d",mode,edges);
    edges=edges+1;
    previous_edge=$time;
    if (value[2] == (mode==0 || mode==3)) begin
      if (sp>=8) $fatal(1,"extra SPI capture edge");
      spi_rx={spi_rx[6:0],value[0]};
      sp=sp+1;
    end else if (sp<8) spi_miso=spi_target[7-sp];
  end
  always @(posedge value[3]) if (selected) begin
    if (edges!=16 || value[2] !== mode[1] || $time-previous_edge != 12*84)
      $fatal(1,"malformed SPI frame");
    selected=0;
  end

  always @(negedge sda) if(i2c && scl && armed) begin
     active=1; starts=starts+1;
  end
  always @(posedge sda) if(i2c && scl && active && armed) begin
     active=0; stops=stops+1;
  end
  always @(posedge scl) if(i2c && active && armed) begin
     rises=rises+1;
     if(rises==1) first_rise=$time;
     if(rises<=8) i2c_rx={i2c_rx[6:0],sda};
     else if(rises==9) ack_bit=sda;
     else if(rises>10) $fatal(1,"extra I2C clock");
  end
  always @(negedge scl) if(i2c && active && armed) begin
     if(rises==8 && slave_ack) slave_sda=1;
     if(rises==9) slave_sda=0;
  end
  always @(negedge clk) if(i2c && (oe & value)!=0)
     $fatal(1,"open drain drove high");

  integer n;
  initial begin
    $readmemh("sim/i2c_a4.hex",i2c_words);
    repeat(4) @(negedge clk); rst_n=1;
    for (mode=0; mode<4; mode=mode+1) begin
      case (mode)
        0: $readmemh("sim/spi_d6.hex",spi_words);
        1: $readmemh("sim/spi_1.hex",spi_words);
        2: $readmemh("sim/spi_2.hex",spi_words);
        3: $readmemh("sim/spi_3.hex",spi_words);
      endcase
      nib(0); for(n=0;n<55;n=n+1) load_word(spi_words[n]); nib(2);
      armed=1;
      for (rx=0; rx<256; rx=rx+1) begin
        sp=0; edges=0; spi_rx=0; spi_target=rx;
        nib(3); wait(!busy); @(negedge clk);
        if(status!==1 || selected || sp!=8 || spi_rx!==8'hd6 ||
           sample_data!==spi_target || oe!==0)
          $fatal(1,"SPI mode %d status %h TX %h RX %h expected %h",
                 mode,status,spi_rx,sample_data,spi_target);
      end
      $display("PASS SPI mode %0d: D6 sent, 256 target replies, 12 clocks per half-period",mode);
      armed=0;
    end
    i2c=1;
    nib(4); nib(0); nib(3);
    nib(0); for(n=0;n<64;n=n+1) load_word(i2c_words[n]); nib(2);
    armed=1;
    fork
      nib(3);
      begin
        wait(active && oe[1]); @(negedge clk); slave_scl=1;
        wait(oe[1]===1'b0); release_time=$time;
        repeat(21) @(negedge clk); slave_scl=0;
      end
    join
    wait(!busy); @(negedge clk);
    if(status!==1 || starts!=1 || stops!=1 || rises!=10 || i2c_rx!==8'ha4 ||
       ack_bit!==0 || sample_data[0]!==0 || oe!==0 || first_rise-release_time<1600)
      $fatal(1,"I2C status %h START %d STOP %d clocks %d address %h ACK %b RX %h",
             status,starts,stops,rises,i2c_rx,ack_bit,sample_data);
    $display("PASS I2C address-write probe: START, A4, slave ACK, clock stretching, STOP");
    starts=0; stops=0; rises=0; slave_ack=0;
    nib(3); wait(!busy); @(negedge clk);
    if(status!==1 || starts!=1 || stops!=1 || rises!=10 || ack_bit!==1 || sample_data[0]!==1)
      $fatal(1,"I2C no-target run failed to report NACK");
    $display("PASS I2C missing target is sampled as NACK");
    armed=0; slave_scl=1;
    nib(3); wait(!busy); @(negedge clk);
    if(status!==2 || oe!==0) $fatal(1,"stuck SCL did not time out/release");
    $display("PASS I2C stuck SCL timeout releases outputs");
    $finish;
  end
  initial begin #30000000; $fatal(1,"timeout"); end
endmodule
