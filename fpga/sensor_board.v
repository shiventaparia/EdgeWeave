module sensor_board(input wire sysclk, btn1, miso, output wire cs_n, sck, mosi, output wire [3:0] led);
  wire raw, clk, fb, locked;
  MMCME2_BASE #(.CLKIN1_PERIOD(8.000), .CLKFBOUT_MULT_F(6.0),
    .DIVCLK_DIVIDE(1), .CLKOUT0_DIVIDE_F(62.5)) synth_clk (
    .CLKIN1(sysclk), .CLKFBOUT(fb), .CLKFBIN(fb), .CLKOUT0(raw),
    .LOCKED(locked), .PWRDWN(1'b0), .RST(1'b0));
  BUFG buffer_clk(.I(raw), .O(clk));
  (* ASYNC_REG="TRUE" *) reg [3:0] ready=0;
  always @(posedge clk) begin
    ready<={ready[2:0],locked && !btn1};
  end
  sensor reader(clk,ready[3],miso,cs_n,sck,mosi,led);
endmodule
