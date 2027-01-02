// Four programs over one host port. Only the public wrapper pins are observed.
// Phases: 0=UART A6, 1=WAIT timeout, 2=SPI D6, 3=cmd-8 readback (42 B) + STREAM 0xA5.
module selftest(input wire clk, reset, inject, output reg [3:0] led);
  reg [4:0] rom [0:1023];
  initial $readmemh("commands.mem", rom);
  reg [9:0] addr;
  reg [3:0] data;
  reg req;
  reg [1:0] phase;
  reg [3:0] state;
  localparam PREP=0, SEND=1, ACK=2, RUN=3, LOW=4, HIGH=5, DONE=6, FAIL=7,
             STR_SEND=8, STR_ACK=9, STR_LO=10, STR_HI=11, STR_WAIT=12;
  localparam [1:0] ACT_NONE=0, ACT_RB=1, ACT_STREAM=2, ACT_TX=3;
  reg [1:0] action;
  reg [5:0] rb_idx;
  reg [3:0] tx_step;
  wire [7:0] status, pins, oe;
  reg fault;
  wire [7:0] fixture = {6'b0, pins[0] & oe[0] & ~fault, 1'b0};
  wire readback = (state==LOW || state==HIGH || state==STR_LO || state==STR_HI);
  wire sel_hi = (state==HIGH || state==STR_HI);
  tt_um_edgeweave dut(.clk(clk), .rst_n(!reset), .ena(1'b1),
    .ui_in({1'b0,readback,sel_hi,req,data}), .uo_out(status),
    .uio_in(fixture), .uio_out(pins), .uio_oe(oe));

  // Expected bytes of the 14-word STREAM_LOOPBACK image in fpga/rom.py.
  function [7:0] stream_byte;
    input [5:0] idx;
    case (idx)
      6'd0: stream_byte = 8'h10;  6'd1: stream_byte = 8'h0d;  6'd2: stream_byte = 8'h08;
      6'd3: stream_byte = 8'h10;  6'd4: stream_byte = 8'h0d;  6'd5: stream_byte = 8'h00;
      6'd6: stream_byte = 8'h50;  6'd7: stream_byte = 8'h00;  6'd8: stream_byte = 8'h08;
      6'd9: stream_byte = 8'h90;  6'd10: stream_byte = 8'h00; 6'd11: stream_byte = 8'h00;
      6'd12: stream_byte = 8'h20; 6'd13: stream_byte = 8'h00; 6'd14: stream_byte = 8'h0a;
      6'd15: stream_byte = 8'hb4; 6'd16: stream_byte = 8'h00; 6'd17: stream_byte = 8'h00;
      6'd18: stream_byte = 8'h20; 6'd19: stream_byte = 8'h00; 6'd20: stream_byte = 8'h08;
      6'd21: stream_byte = 8'h42; 6'd22: stream_byte = 8'h00; 6'd23: stream_byte = 8'h00;
      6'd24: stream_byte = 8'h20; 6'd25: stream_byte = 8'h00; 6'd26: stream_byte = 8'h02;
      6'd27: stream_byte = 8'hb4; 6'd28: stream_byte = 8'h00; 6'd29: stream_byte = 8'h00;
      6'd30: stream_byte = 8'h60; 6'd31: stream_byte = 8'h00; 6'd32: stream_byte = 8'h03;
      6'd33: stream_byte = 8'ha0; 6'd34: stream_byte = 8'h00; 6'd35: stream_byte = 8'h00;
      6'd36: stream_byte = 8'h10; 6'd37: stream_byte = 8'h0d; 6'd38: stream_byte = 8'h08;
      6'd39: stream_byte = 8'h00; 6'd40: stream_byte = 8'h00; 6'd41: stream_byte = 8'h00;
      default: stream_byte = 8'h00;
    endcase
  endfunction

  reg [14:0] elapsed;
  reg [10:0] ticks;
  reg [6:0] sub;
  reg [10:0] frame;
  reg [3:0] rises;
  reg prev_sck;
  reg [7:0] sent;
  reg [7:0] exp_byte;
  always @(posedge clk) begin
    if (reset) begin
      state<=PREP; led<=0; addr<=0; data<=0; req<=0; elapsed<=0; phase<=0;
      fault<=inject; action<=ACT_NONE; rb_idx<=0; tx_step<=0; exp_byte<=0;
    end else if (state!=DONE && state!=FAIL) begin
      elapsed<=elapsed+1'b1;
      case (state)
        PREP: begin data<=rom[addr][3:0]; state<=SEND; end
        SEND: begin req<=~req; state<=ACK; end
        ACK: if (status[5]==req) begin
          addr<=addr+1'b1;
          if (phase==3 && rom[addr][4]) begin
            if (status[4:0] != 5'b00000) state<=FAIL;
            else begin
              rb_idx<=0; exp_byte<=stream_byte(6'd0);
              data<=4'h8; action<=ACT_RB; state<=STR_SEND;
            end
          end else if (status[4:0] != {rom[addr][4],4'b0}) state<=FAIL;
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
            default: state<=FAIL;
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
          default: state<=FAIL;
        endcase
        LOW: state<=status[3:0]==6 ? HIGH : FAIL;
        HIGH: if (status[3:0]!=13) state<=FAIL;
              else begin phase<=3; state<=PREP; end

        // Phase 3: 42-byte cmd-8 readback, then STREAM (9) with TX byte 0xA5
        // (low nibble 5 proves STOP is treated as data inside LOAD_TX).
        STR_SEND: begin req<=~req; state<=STR_ACK; end
        STR_ACK: if (status[5]==req) begin
          case (action)
            ACT_RB: begin
              if (status[4:0] != 5'b00000) state<=FAIL;
              else state<=STR_LO;
            end
            ACT_STREAM: begin
              if (status[4:0] != 5'b10000 || !status[7]) state<=FAIL;
              else begin
                tx_step<=0; data<=4'h6; action<=ACT_TX; state<=STR_SEND;
              end
            end
            ACT_TX: begin
              if (tx_step==0) begin tx_step<=1; data<=4'ha; state<=STR_SEND; end
              else if (tx_step==1) begin tx_step<=2; data<=4'h5; state<=STR_SEND; end
              else if (tx_step==2) begin tx_step<=3; state<=STR_WAIT; end
              else begin
                // After POP (7): rx_valid must be clear; busy is 0 and sticky HALT status (1) stays.
                if (status[6] || status[4:0] != 5'b00001) state<=FAIL;
                else begin led[2]<=1; state<=DONE; end
              end
            end
            default: state<=FAIL;
          endcase
        end
        STR_LO: if (status[3:0] != exp_byte[3:0]) state<=FAIL;
                else state<=STR_HI;
        STR_HI: if (status[3:0] != exp_byte[7:4]) state<=FAIL;
                else if (action==ACT_RB) begin
                  if (rb_idx == 6'd41) begin
                    data<=4'h9; action<=ACT_STREAM; state<=STR_SEND;
                  end else begin
                    rb_idx<=rb_idx+1'b1; exp_byte<=stream_byte(rb_idx+1'b1);
                    data<=4'h8; state<=STR_SEND;
                  end
                end else begin
                  // Finished reading rx_byte 0xA5 after HALT; send POP (7).
                  data<=4'h7; action<=ACT_TX; state<=STR_SEND;
                end
        STR_WAIT: if (!status[4]) begin
                    if (oe!=0 || status[3:0]!=4'd1 || !status[6]) state<=FAIL;
                    else begin exp_byte<=8'ha5; state<=STR_LO; end
                  end
        default: state<=FAIL;
      endcase
      if (&elapsed) state<=FAIL;
    end else led[3]<=state==FAIL;
  end
endmodule
