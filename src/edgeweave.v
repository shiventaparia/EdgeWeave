`define EDGEWEAVE_IHP
`timescale 1ns/1ps
// Prototype. h_req toggles after h_data settles, held until matching h_ack.
module edgeweave #(parameter [23:0] WATCHDOG = 24'd1200000, parameter integer ADDR_BITS = 8)
(input wire clk, rst_n, input wire [3:0] h_data, input wire h_req,
 output reg h_ack, output reg busy, output reg [3:0] status,
 input wire [7:0] pad_in, output reg [7:0] pad_out, pad_oe,
 output wire [9:0] samples);
  reg [7:0] history, rx_byte, tx_byte, tx_shift;
  reg [2:0] bits_left;
  (* fsm_encoding="none" *) reg [1:0] read_part;
  reg streaming, rx_valid, tx_valid;
  localparam IDLE=0, LOAD_WORD=1, LOAD_OD=2, LOAD_TX=3;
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
  // A command-6 frame owns two further host transfers even if it is
  // rejected, or halt() returns the engine parser to IDLE mid-byte.
  reg [1:0] tx_tail;
  wire host_strobe = req_s != h_ack;
  wire discard_tx = tx_tail != 0 && parser != LOAD_TX;
  wire request = host_strobe && !discard_tx;
  wire tx_ready = streaming && busy && !tx_valid && parser==IDLE && tx_tail==0;

  always @(posedge clk) begin
    if (!rst_n) tx_tail <= 0;
    else if (host_strobe) begin
      if (tx_tail != 0) tx_tail <= tx_tail - 1'b1;
      else if (parser == IDLE && h_data == 4'h6) tx_tail <= 2;
    end
  end
  assign samples = {tx_ready,rx_valid,rx_valid ? rx_byte : history};
  wire pop = request && parser==IDLE && h_data==7 && rx_valid;
  wire tx_bit = bits_left==0 ? tx_byte[7] : tx_shift[7];
  wire [7:0] lane_mask = 8'b1 << op[19:17];
  wire shifting = bits_left!=0 || tx_valid;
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
  // One trunk per signal drives two regional branches, then adjacent columns.
  wire [27:0] trunk;
  wire [27:0] region [0:1];
  wire [27:0] source_bus = {pc[3:0],incoming};
  genvar bank, w, b, lane, group, col, bitno, slice, sel, half;
  generate
    for (bitno=0; bitno<28; bitno=bitno+1) begin : trunks
      (* keep *) sg13cmos5l_buf_8 root_i(.A(source_bus[bitno]), .X(trunk[bitno]));
      for (half=0; half<2; half=half+1) begin : regions
        (* keep *) sg13cmos5l_buf_8 branch_i(.A(trunk[bitno]), .X(region[half][bitno]));
      end
    end
    for (col=0; col<COLUMNS; col=col+1) begin : columns
      for (bitno=0; bitno<24; bitno=bitno+1) begin : inputs_i
        (* keep *) sg13cmos5l_buf_4 bus_i(.A(region[col/2][bitno]), .X(write_col[col][bitno]));
      end
      for (sel=0; sel<4; sel=sel+1) begin : addr_i
        (* keep *) sg13cmos5l_buf_4 pc_i(.A(region[col/2][24+sel]), .X(addr_col[col][sel]));
      end
    end
    for (bank=0; bank<BANKS; bank=bank+1) begin : banks
      wire accept = append && (length >> BANK_BITS) == bank;
      wire accept_tree;
      (* keep *) sg13cmos5l_buf_4 accept_i(.A(accept), .X(accept_tree));
      wire [3:0] local_accept;
      wire [3:0] bank_pc;
      wire [3:0] slice_pc [0:3];
      wire [1:0] group_pc [0:15];
      for (sel=0; sel<4; sel=sel+1) begin : roots
        (* keep *) sg13cmos5l_buf_2 pc_i(.A(addr_col[bank%COLUMNS][sel]), .X(bank_pc[sel]));
      end
      for (slice=0; slice<4; slice=slice+1) begin : slices
        (* keep *) sg13cmos5l_buf_2 enable_i(.A(accept_tree), .X(local_accept[slice]));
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
        // OpenROAD inserted this same delay on all 384 A0 paths in build 12.
        // Model it before CTS. D, latch data and clock paths are unchanged.
        wire next_bit, feedback;
        (* keep *) sg13cmos5l_dlygate4sd3_1 feedback_i(.A(payload[bank][lane]), .X(feedback));
        sg13cmos5l_mux2_1 load_i(.A0(feedback), .A1(write_col[bank%COLUMNS][lane]),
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

  // The ASIC PC has an explicit synchronous reset at its D inputs.
  // Preserve the original sequential assignments for the FPGA.
`ifdef EDGEWEAVE_IHP
  `define EW_PC(value) begin end
  reg [8:0] pc_next;
  wire [8:0] pc_d;
  always @* begin
    pc_next = pc;
    if (!busy) begin
      if (request && parser==IDLE) begin
        if (h_data==2 && loading && length!=0) pc_next = 0;
        if ((h_data==3 || h_data==9) && committed) pc_next = 0;
        if (h_data==8 && committed && pc<length && read_part==2) pc_next = pc+1'b1;
      end
    end else if (!stop_now && budget != 0 && delay_left == 0 && pc < length) begin
      case (op[23:20])
        1: if (!(|(drive_oe & drive_data & od))) pc_next = pc + 1'b1;
        2,4,5: pc_next = pc + 1'b1;
        3: if (op[15:0]!=0 && in_s[op[19:17]]==op[16]) pc_next = pc + 1'b1;
        6: pc_next = loop_count>1 ? {1'b0,op[7:0]} : pc + 1'b1;
        7: pc_next = ((op[8] ? history[0] : in_s[op[19:17]]) == op[16]) ?
                     {1'b0,op[7:0]} : pc + 1'b1;
        8: pc_next = {1'b0,op[7:0]};
        9: if (streaming && shifting && !(od[op[19:17]] && tx_bit)) pc_next = pc+1'b1;
        10: if (streaming && !rx_valid) pc_next = pc+1'b1;
        11: if (streaming && !od[op[19:17]]) pc_next = pc+1'b1;
        default: pc_next = pc;
      endcase
    end
  end
  genvar pc_bit;
  generate
    for (pc_bit=0; pc_bit<9; pc_bit=pc_bit+1) begin : fetch_address
      (* keep *) sg13cmos5l_mux2_1 clear_i(.A0(1'b0), .A1(pc_next[pc_bit]),
                                           .S(rst_n), .X(pc_d[pc_bit]));
    end
  endgenerate
  always @(posedge clk) pc <= pc_d;
`else
  `define EW_PC(value) pc <= value;
`endif

  task halt;
    input [3:0] reason;
    begin
      parser <= IDLE;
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
      h_ack<=0; parser<=IDLE; parts<=0; shift<=0; length<=0; `EW_PC(0)
      loading<=0; committed<=0; od<=0; loop_count<=0; history<=0;
      read_part<=0; streaming<=0; rx_valid<=0; tx_valid<=0; bits_left<=0;
      tx_byte<=0; tx_shift<=0; rx_byte<=0;
      budget<=0; wait_left<=0; halt(0);
    end else begin
      h_ack <= req_s;
      if (request) begin
        if (pop) rx_valid<=0;
        if (busy && streaming) begin
          if (parser==LOAD_TX) begin
            if (parts==0) begin shift[3:0]<=h_data; parts<=1; end
            else begin tx_byte<={shift[3:0],h_data}; tx_valid<=1; parser<=IDLE; end
          end else if (h_data==6 && tx_ready) begin parser<=LOAD_TX; parts<=0; end
        end else if (!busy) begin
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
              0: begin rx_valid<=0; streaming<=0; length<=0; loading<=1; committed<=0; status<=0; end
              1: if (loading && length<(1<<ADDR_BITS)) begin parser<=LOAD_WORD; parts<=0; end
                 else status<=4'd6;
              2: if (loading && length!=0) begin
                   `EW_PC(0) read_part<=0; committed<=1; loading<=0; status<=0; end
                 else status<=4'd6;
              3,9: if (committed) begin
                   read_part<=3; streaming<=h_data==9; rx_valid<=0; tx_valid<=0; bits_left<=0;
                   busy<=1; status<=0; `EW_PC(0) budget<=WATCHDOG; history<=0;
                   loop_count<=0; waiting<=0; delay_left<=0; pad_oe<=0; pad_out<=0;
                 end else status<=4'd6;
              4: begin parser<=LOAD_OD; parts<=0; end
              5: halt(4'd7);
              7: if (!rx_valid) status<=6;
              8: if (committed && read_part!=3 && pc<length) begin
                   case (read_part)
                     0: begin history<=op[23:16]; read_part<=1; end
                     1: begin history<=op[15:8]; read_part<=2; end
                     default: begin history<=op[7:0]; read_part<=0; `EW_PC(pc+1'b1) end
                   endcase
                   status<=0;
                 end else status<=6;
              default: status<=4'd6;
            endcase
          endcase
        end
      end
      if (busy) begin
        if (stop_now) halt(4'd7);
        else if (budget==0) halt(4'd4);
        else begin
          budget <= (streaming && pop) ? WATCHDOG : budget-1'b1;
          if (delay_left!=0) delay_left<=delay_left-1'b1;
          else if (pc>=length) halt(4'd5);
          else case (op[23:20])
            0: halt(op[0] ? 4'd8 : 4'd1);
            1: if (|(drive_oe & drive_data & od)) halt(4'd3);
               else begin pad_oe<=drive_oe; pad_out<=drive_data; `EW_PC(pc+1'b1) end
            2: begin
                 delay_left <= (op[15:0]==0) ? 16'd0 : op[15:0]-1'b1;
                 `EW_PC(pc+1'b1)
               end
            3: begin
                 // Exactly N observations; match wins on last eligible sample.
                 if (op[15:0]==0) halt(4'd5);
                 else if (in_s[op[19:17]]==op[16]) begin
                   `EW_PC(pc+1'b1) waiting<=0;
                 end else if ((!waiting && op[15:0]==1) || (waiting && wait_left==1))
                   halt(4'd2);
                 else begin
                   waiting<=1;
                   wait_left<=waiting ? wait_left-1'b1 : op[15:0]-1'b1;
                 end
               end
            4: begin history<={history[6:0],in_s[op[19:17]]}; `EW_PC(pc+1'b1) end
            5: begin loop_count<=op[7:0]; `EW_PC(pc+1'b1) end
            6: if (loop_count>1) begin loop_count<=loop_count-1'b1; `EW_PC(op[7:0]) end
               else begin loop_count<=0; `EW_PC(pc+1'b1) end
            7: if ((op[8] ? history[0] : in_s[op[19:17]])==op[16]) `EW_PC(op[7:0])
               else `EW_PC(pc+1'b1)
            8: `EW_PC(op[7:0])
            // SHIFTOUT stalls on byte boundaries only. All other lanes retain state.
            9: if (!streaming) halt(4'd5);
               else if (shifting) begin
                 if (od[op[19:17]] && tx_bit) halt(4'd3);
                 else begin
                   pad_oe<=pad_oe | lane_mask;
                   pad_out<=(pad_out & ~lane_mask) | (tx_bit ? lane_mask : 8'b0);
                   if (bits_left==0) begin
                     tx_valid<=0; bits_left<=7; tx_shift<={tx_byte[6:0],1'b0};
                   end else begin
                     bits_left<=bits_left-1'b1; tx_shift<={tx_shift[6:0],1'b0};
                   end
                   `EW_PC(pc+1'b1)
                 end
               end
            10: if (!streaming) halt(4'd5);
                else if (!rx_valid) begin
                  rx_byte<=history; rx_valid<=1; `EW_PC(pc+1'b1)
                end
            11: if (!streaming) halt(4'd5);
                else if (od[op[19:17]]) halt(4'd3);
                else begin
                  pad_oe<=pad_oe | lane_mask; pad_out<=pad_out ^ lane_mask;
                  `EW_PC(pc+1'b1)
                end
            default: halt(4'd5);
          endcase
        end
      end
    end
  end
`undef EW_PC
endmodule
