// Load the sensor ID firmware once, then repeat at roughly 10 Hz.
module sensor(input clk, rst_n, miso, output cs_n, sck, mosi, output [3:0] led);
  localparam [9:0] COMMANDS = 10'd724;  // Must match sensor_rom.py
  reg [3:0] commands [0:COMMANDS-1];
  initial $readmemh("sensor.mem",commands);
  reg [9:0] ptr;
  reg [3:0] nib;
  reg req;
  reg [2:0] state;
  reg [20:0] pause;
  reg good, valid;
  wire [7:0] result, oe, val;
  wire ack=result[5], busy=result[4];
  wire [3:0] data=result[3:0];
  wire read_mode=(state==4 || state==5);
  tt_um_edgeweave dut(.clk(clk),.rst_n(rst_n),.ena(1'b1),
      .ui_in({1'b0,read_mode,state==5,req,nib}),.uo_out(result),
      .uio_in({6'b0,miso,1'b0}),.uio_oe(oe),.uio_out(val));
  assign cs_n=!oe[3] || val[3];
  assign sck=oe[2] && val[2];
  assign mosi=oe[0] && val[0];
  assign led={valid && !good,valid && good,busy,rst_n};
  always @(posedge clk) begin
    if(!rst_n) begin
      state<=0; ptr<=0; req<=0; nib<=0; pause<=120000; valid<=0; good<=0;
    end else case(state)
      0: if(pause!=0) pause<=pause-1'b1;
         else begin nib<=commands[ptr]; state<=1; end
      1: begin req<=~req; state<=2; end
      2: if(req==ack) begin
           if(ptr==COMMANDS-1'b1) state<=3;
           else begin ptr<=ptr+1'b1; state<=0; end
         end
      3: if(!busy) begin good<=data==1; valid<=0; state<=4; end
      4: begin good<=good && data==0; state<=5; end
      5: begin good<=good && data==6; valid<=1; pause<=1200000; state<=0; end
      default: state<=0;
    endcase
  end
endmodule
