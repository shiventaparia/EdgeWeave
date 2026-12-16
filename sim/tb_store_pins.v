`timescale 1ns/1ps
// Black-box test for the RTL, prepared IHP design and routed wrapper.
// The only observations are on Tiny Tapeout pins. No peek into memory.
module tb_store_pins;
  reg clk=0, rst_n=0, req=0;
  reg [3:0] host=0;
  wire [7:0] uo, oe, data;
  wire ack=uo[5], busy=uo[4];
  wire [3:0] status=uo[3:0];
  tt_um_edgeweave dut(.ui_in({3'b000,req,host}), .uo_out(uo),
      .uio_in(8'h00), .uio_out(data), .uio_oe(oe), .ena(1'b1),
      .clk(clk), .rst_n(rst_n));
  always #42 clk=~clk;

  task nib(input [3:0] n);
    integer t;
    begin
      @(negedge clk); host=n; #16; req=~req;
      for(t=0; t<12 && ack!==req; t=t+1) @(negedge clk);
      if(ack!==req) $fatal(1,"missing acknowledgment for %h at %t",n,$time);
    end
  endtask
  task append(input [23:0] word);
    integer k;
    begin
      nib(1);
      for(k=5;k>=0;k=k-1) nib(word[k*4+:4]);
    end
  endtask
  task idle(input [3:0] reason);
    begin
      if({busy,status,oe,data} !== {1'b0,reason,16'b0})
        $fatal(1,"expected idle %d, got uo=%h oe=%h data=%h",reason,uo,oe,data);
    end
  endtask
  task reset;
    begin
      @(negedge clk); rst_n=0; req=0; host=0;
      repeat(6) @(negedge clk);
      idle(0);
      rst_n=1;
      repeat(4) @(negedge clk);
      nib(3); idle(6); // No image is valid after reset.
    end
  endtask

  integer i,pass;
  reg [7:0] expected_oe, expected_data;
  initial begin
    reset();
    for(pass=0;pass<2;pass=pass+1) begin
      nib(0); idle(0);
      for(i=0;i<256;i=i+1) begin
        // Every bank sees both polarities on every data and enable bit.
        append({8'h10,{i[3:0],i[7:4]} ^ (pass ? 8'h5a : 8'ha5),
                      i[7:0] ^ (pass ? 8'hc3 : 8'h3c)});
      end
      nib(1); idle(6); // Reject a 257th APPEND without corrupting the image.
      nib(2); idle(0); nib(3);
      for(i=0;i<256;i=i+1) begin
        @(negedge clk);
        expected_oe={i[3:0],i[7:4]} ^ 8'ha5;
        expected_data=i[7:0] ^ 8'h3c;
        if(pass) begin expected_oe=~expected_oe; expected_data=~expected_data; end
        if({uo,oe,data} !== {2'b0,req,1'b1,4'b0,expected_oe,expected_data})
          $fatal(1,"fetch pass=%0d slot=%0d expected=%h/%h got uo=%h oe=%h data=%h",
                 pass,i,expected_oe,expected_data,uo,oe,data);
      end
      @(negedge clk); idle(5); // PC reaches 256. It must not wrap to word zero.
    end
    // A jump to 255 must skip every intervening error halt.
    nib(0); append(24'h8000ff);
    for(i=1;i<255;i=i+1) append(24'h000001);
    append(24'h10ff96); nib(2); nib(3);
    @(negedge clk);
    if({busy,status,oe,data}!=={1'b1,4'b0,16'h0000}) $fatal(1,"bad jump cycle");
    @(negedge clk);
    if({busy,status,oe,data}!=={1'b1,4'b0,16'hff96}) $fatal(1,"word 255 missing");
    reset();
    nib(0); append(24'h000000); nib(2); nib(3);
    @(negedge clk); idle(1);
    $display("PASS pin store: 512 sequential fetches, overflow, jump 255, reset, reload");
    $finish;
  end
  initial begin #4000000; $fatal(1,"pin store watchdog expired"); end
endmodule
