`timescale 1ns/1ps
// Prototype. h_req toggles after h_data settles, held until matching h_ack.
module edgeweave #(parameter [23:0] WATCHDOG = 24'd1200000, parameter integer ADDR_BITS = 8)
(input wire clk, rst_n, input wire [3:0] h_data, input wire h_req,
 output reg h_ack, output reg busy, output reg [3:0] status,
 input wire [7:0] pad_in, output reg [7:0] pad_out, pad_oe,
 output reg [7:0] samples);
  localparam IDLE=0, LOAD_WORD=1, LOAD_OD=2;
  (* ASYNC_REG = "TRUE" *) reg req_m, req_s;
  (* ASYNC_REG = "TRUE" *) reg [7:0] in_m, in_s;
  reg [1:0] parser;
  reg [2:0] parts;
  reg [23:0] shift;
`ifdef EDGEWEAVE_IHP
  wire [23:0] mem [0:(1<<ADDR_BITS)-1];
`else
  reg [23:0] mem [0:(1<<ADDR_BITS)-1];
`endif
  reg [8:0] length, pc;
  reg loading, committed, waiting;
  reg [7:0] od, loop_count;
  reg [15:0] delay_left, wait_left;
  reg [23:0] budget;
`ifdef EDGEWEAVE_IHP
  wire [23:0] bank_read [0:(1<<(ADDR_BITS-4))-1];
  wire [23:0] op = bank_read[pc[ADDR_BITS-1:0] >> 4];
`else
  wire [23:0] op = mem[pc[ADDR_BITS-1:0]];
`endif
  wire request = req_s != h_ack;
  wire stop_now = request && parser == IDLE && h_data == 4'h5;
  wire [7:0] drive_oe = op[15:8];
  wire [7:0] drive_data = op[7:0];

`ifdef EDGEWEAVE_IHP
  // Stage an accepted APPEND. The next high phase writes one row.
  // COMMIT and RUN are distinct later requests, so fetch cannot race it.
  reg pending;
  reg [ADDR_BITS-1:0] row;
  // The physical array uses complete 16-word banks (ADDR_BITS >= 4).
  localparam BANK_BITS = 4;
  wire [23:0] incoming = {shift[19:0],h_data};
  localparam BANKS = 1 << (ADDR_BITS - BANK_BITS);
  wire [23:0] payload [0:BANKS-1];
  wire append = rst_n && request && !busy && parser == LOAD_WORD && parts == 5;
  always @(posedge clk) begin
    pending <= append;
    if (append) begin
      row <= length[ADDR_BITS-1:0];
    end
  end

  // Route copies only. No extra cycle or change to the write gate.
  wire [23:0] local_data [0:2*BANKS-1];
  localparam COLUMNS = BANKS < 4 ? BANKS : 4;
  wire [23:0] write_col [0:COLUMNS-1];
  wire [3:0] addr_col [0:COLUMNS-1];
  genvar bank, w, b, lane, group, col, bitno, slice, sel, half;
  generate
    for (col=0; col<COLUMNS; col=col+1) begin : columns
      for (bitno=0; bitno<24; bitno=bitno+1) begin : inputs_i
        (* keep *) sg13cmos5l_buf_4 bus_i(.A(incoming[bitno]), .X(write_col[col][bitno]));
      end
      for (sel=0; sel<4; sel=sel+1) begin : addr_i
        (* keep *) sg13cmos5l_buf_4 pc_i(.A(pc[sel]), .X(addr_col[col][sel]));
      end
    end
    for (bank=0; bank<BANKS; bank=bank+1) begin : banks
      wire accept = append && (length >> BANK_BITS) == bank;
      wire [3:0] local_accept;
      wire [3:0] bank_pc;
      wire [3:0] slice_pc [0:3];
      wire [1:0] group_pc [0:15];
      for (sel=0; sel<4; sel=sel+1) begin : roots
        (* keep *) sg13cmos5l_buf_2 pc_i(.A(addr_col[bank%COLUMNS][sel]), .X(bank_pc[sel]));
      end
      for (slice=0; slice<4; slice=slice+1) begin : slices
        (* keep *) sg13cmos5l_buf_2 enable_i(.A(accept), .X(local_accept[slice]));
        for (sel=0; sel<4; sel=sel+1) begin : addr_i
          (* keep *) sg13cmos5l_buf_2 pc_i(.A(bank_pc[sel]), .X(slice_pc[slice][sel]));
        end
        for (group=0; group<4; group=group+1) begin : rows
          for (sel=0; sel<2; sel=sel+1) begin : addr_i
            (* keep *) sg13cmos5l_buf_2 pc_i(.A(slice_pc[slice][sel]), .X(group_pc[4*slice+group][sel]));
          end
        end
      end
      for (lane=0; lane<24; lane=lane+1) begin : lanes
        for (half=0; half<2; half=half+1) begin : halves
          (* keep *) sg13cmos5l_buf_2 drive_i(.A(payload[bank][lane]), .X(local_data[2*bank+half][lane]));
        end
        wire [3:0] tap;
        // Place the feedback path beside its bank register in the IHP array.
        wire next_bit;
        sg13cmos5l_mux2_1 load_i(.A0(payload[bank][lane]), .A1(write_col[bank%COLUMNS][lane]),
                                  .S(local_accept[lane/6]), .X(next_bit));
        sg13cmos5l_dfrbpq_1 data_i(.CLK(clk), .D(next_bit), .RESET_B(1'b1),
                                    .Q(payload[bank][lane]));
        // Keep each read tree with its four local groups of four rows.
        for (group=0; group<4; group=group+1) begin : groups
          localparam BASE = bank*16 + group*4;
          sg13cmos5l_mux4_1 pick_i(.A0(mem[BASE][lane]), .A1(mem[BASE+1][lane]),
                                   .A2(mem[BASE+2][lane]), .A3(mem[BASE+3][lane]),
                                   .S0(group_pc[4*(lane/6)+group][0]), .S1(group_pc[4*(lane/6)+group][1]), .X(tap[group]));
        end
        sg13cmos5l_mux4_1 read_i(.A0(tap[0]), .A1(tap[1]), .A2(tap[2]), .A3(tap[3]),
                                 .S0(slice_pc[lane/6][2]), .S1(slice_pc[lane/6][3]), .X(bank_read[bank][lane]));
      end
    end
    for (w=0; w<(1<<ADDR_BITS); w=w+1) begin : words
      wire write_phase;
      sg13cmos5l_lgcp_1 gate_i(.CLK(clk), .GATE(pending && row == w[ADDR_BITS-1:0]),
                               .GCLK(write_phase));
      for (b=0; b<24; b=b+1) begin : bits
        sg13cmos5l_dlhq_1 bit_i(.GATE(write_phase), .D(local_data[w >> 3][b]), .Q(mem[w][b]));
      end
    end
  endgenerate
`endif

  task halt;
    input [3:0] reason;
    begin
      busy <= 1'b0; pad_oe <= 0; pad_out <= 0;
      waiting <= 0; delay_left <= 0; status <= reason;
    end
  endtask

  always @(posedge clk) begin
    if (!rst_n) begin req_m<=0; req_s<=0; in_m<=0; in_s<=0; end
    else begin req_m<=h_req; req_s<=req_m; in_m<=pad_in; in_s<=in_m; end
  end

  always @(posedge clk) begin
    if (!rst_n) begin
      h_ack<=0; parser<=IDLE; parts<=0; shift<=0; length<=0; pc<=0;
      loading<=0; committed<=0; od<=0; loop_count<=0; samples<=0;
      budget<=0; wait_left<=0; halt(0);
    end else begin
      if (request) begin
        h_ack <= req_s;
        if (!busy) begin
          case (parser)
            LOAD_WORD: begin
              shift <= {shift[19:0], h_data};
              if (parts==5) begin
`ifndef EDGEWEAVE_IHP
                mem[length[ADDR_BITS-1:0]] <= {shift[19:0],h_data};
`endif
                length <= length + 1'b1; parser <= IDLE;
              end
              parts <= parts + 1'b1;
            end
            LOAD_OD: begin
              if (parts==1) begin od <= {shift[3:0],h_data}; parser <= IDLE; end
              else shift[3:0] <= h_data;
              parts <= parts + 1'b1;
            end
            default: case (h_data)
              0: begin length<=0; loading<=1; committed<=0; status<=0; end
              1: if (loading && length<(1<<ADDR_BITS)) begin parser<=LOAD_WORD; parts<=0; end
                 else status<=4'd6;
              2: if (loading && length!=0) begin committed<=1; loading<=0; status<=0; end
                 else status<=4'd6;
              3: if (committed) begin
                   busy<=1; status<=0; pc<=0; budget<=WATCHDOG; samples<=0;
                   loop_count<=0; waiting<=0; delay_left<=0; pad_oe<=0; pad_out<=0;
                 end else status<=4'd6;
              4: begin parser<=LOAD_OD; parts<=0; end
              5: halt(4'd7);
              default: status<=4'd6;
            endcase
          endcase
        end
      end
      if (busy) begin
        if (stop_now) halt(4'd7);
        else if (budget==0) halt(4'd4);
        else begin
          budget <= budget-1'b1;
          if (delay_left!=0) delay_left<=delay_left-1'b1;
          else if (pc>=length) halt(4'd5);
          else case (op[23:20])
            0: halt(op[0] ? 4'd8 : 4'd1);
            1: if (|(drive_oe & drive_data & od)) halt(4'd3);
               else begin pad_oe<=drive_oe; pad_out<=drive_data; pc<=pc+1'b1; end
            2: begin
                 delay_left <= (op[15:0]==0) ? 16'd0 : op[15:0]-1'b1;
                 pc<=pc+1'b1;
               end
            3: begin
                 // Exactly N observations; match wins on last eligible sample.
                 if (op[15:0]==0) halt(4'd5);
                 else if (in_s[op[19:17]]==op[16]) begin
                   pc<=pc+1'b1; waiting<=0;
                 end else if ((!waiting && op[15:0]==1) || (waiting && wait_left==1))
                   halt(4'd2);
                 else begin
                   waiting<=1;
                   wait_left<=waiting ? wait_left-1'b1 : op[15:0]-1'b1;
                 end
               end
            4: begin samples<={samples[6:0],in_s[op[19:17]]}; pc<=pc+1'b1; end
            5: begin loop_count<=op[7:0]; pc<=pc+1'b1; end
            6: if (loop_count>1) begin loop_count<=loop_count-1'b1; pc<=op[7:0]; end
               else begin loop_count<=0; pc<=pc+1'b1; end
            7: if ((op[8] ? samples[0] : in_s[op[19:17]])==op[16]) pc<=op[7:0];
               else pc<=pc+1'b1;
            8: pc<=op[7:0];
            default: halt(4'd5);
          endcase
        end
      end
    end
  end
endmodule
