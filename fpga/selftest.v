// Three programs over one host port. Only the public wrapper pins are observed.
module selftest(input wire clk, reset, inject, output reg [3:0] led);
  reg [4:0] rom [0:1023];
  initial $readmemh("commands.mem", rom);
  reg [9:0] addr;
  reg [3:0] data;
  reg req;
  reg [1:0] phase;
  reg [3:0] state;
  localparam PREP=0, SEND=1, ACK=2, RUN=3, LOW=4, HIGH=5, DONE=6, FAIL=7;
  wire [7:0] status, pins, oe;
  reg fault;
  wire [7:0] fixture = {6'b0, pins[0] & oe[0] & ~fault, 1'b0};
  wire readback = state==LOW || state==HIGH;
  tt_um_edgeweave dut(.clk(clk), .rst_n(!reset), .ena(1'b1),
    .ui_in({1'b0,readback,(state==HIGH),req,data}), .uo_out(status),
    .uio_in(fixture), .uio_out(pins), .uio_oe(oe));

  reg [14:0] elapsed;
  reg [10:0] ticks;
  reg [6:0] sub;
  reg [10:0] frame;
  reg [3:0] rises;
  reg prev_sck;
  reg [7:0] sent;
  always @(posedge clk) begin
    if (reset) begin
      state<=PREP; led<=0; addr<=0; data<=0; req<=0; elapsed<=0; phase<=0;
      fault<=inject;
    end else if (state!=DONE && state!=FAIL) begin
      elapsed<=elapsed+1'b1;
      case (state)
        PREP: begin data<=rom[addr][3:0]; state<=SEND; end
        SEND: begin req<=~req; state<=ACK; end
        ACK: if (status[5]==req) begin
          addr<=addr+1'b1;
          if (status[4:0] != {rom[addr][4],4'b0}) state<=FAIL;
          else if (!rom[addr][4]) state<=PREP;
          else begin
            state<=RUN; ticks<=0; sub<=0; frame<={1'b1,8'ha6,2'b01};
            rises<=0; prev_sck<=0; sent<=0;
          end
        end
        RUN: if (status[4]) begin
          ticks<=ticks+1'b1;
          case (phase)
            0: begin
              if (oe!=1 || pins[0]!=frame[0]) state<=FAIL;
              if (sub==103) begin frame<=frame>>1; sub<=0; end
              else sub<=sub+1'b1;
            end
            1: if (oe!=0) state<=FAIL;
            2: begin
              if (oe!=13) state<=FAIL;
              prev_sck<=pins[2];
              if (!prev_sck && pins[2]) begin
                if (pins[3] || rises>=8) state<=FAIL;
                rises<=rises+1'b1; sent<={sent[6:0],pins[0]};
              end
            end
          endcase
        end else if (oe!=0 || status[3:0]!=(phase==1 ? 2 : 1)) state<=FAIL;
        else case (phase)
          0: if (ticks!=1144) state<=FAIL;
             else begin led[0]<=1; phase<=1; state<=PREP; end
          // ACK observes the first WAIT cycle. RUN sees the other 31.
          1: if (ticks!=31) state<=FAIL;
             else begin led[1]<=1; phase<=2; state<=PREP; end
          2: if (rises!=8 || sent!=8'hd6) state<=FAIL;
             else state<=LOW;
        endcase
        LOW: state<=status[3:0]==6 ? HIGH : FAIL;
        HIGH: if (status[3:0]!=13) state<=FAIL;
              else begin led[2]<=1; state<=DONE; end
        default: state<=FAIL;
      endcase
      if (&elapsed) state<=FAIL;
    end else led[3]<=state==FAIL;
  end
endmodule
