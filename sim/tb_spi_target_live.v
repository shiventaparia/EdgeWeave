`timescale 1ns/1ps
// Sweeps external SCK half-period (in 12 MHz engine ticks) for examples/spi_target_live.ew.
// Tests all 256 reply bytes (pre-queued TX and live host-computed TX), late host, and stopped clock.
module tb_spi_target_live;
  parameter integer WORDS = 19;
  parameter integer HALF = 12;
  parameter integer MODE = 0; // 0 = pre-queued TX (256 replies), 1 = live TX after publish (256), 2 = faults

  reg clk = 0, rst_n = 0, req = 0, read_sel = 0, upper = 0;
  reg [3:0] hdata = 0;
  reg [7:0] pins = 8'h08; // CSn high, SCK low, MOSI low
  wire [7:0] uo, val, oe;
  reg [23:0] rom [0:WORDS-1];

  // 10 ns models one 12 MHz engine tick.
  always #5 clk = ~clk;

  tt_um_edgeweave dut(
    .ui_in({1'b0, read_sel, upper, req, hdata}),
    .uo_out(uo),
    .uio_in(pins),
    .uio_out(val),
    .uio_oe(oe),
    .ena(1'b1),
    .clk(clk),
    .rst_n(rst_n)
  );

  task tick;
    begin @(negedge clk); end
  endtask

  task nib(input [3:0] d);
    begin
      tick; hdata = d; #2; req = ~req;
      do tick; while (uo[5] !== req);
    end
  endtask

  task send_tx(input [7:0] b);
    begin
      nib(6); nib(b[7:4]); nib(b[3:0]);
    end
  endtask

  task read_rx(output [7:0] b);
    begin
      read_sel = 1; upper = 0; tick; b[3:0] = uo[3:0];
      upper = 1; tick; b[7:4] = uo[3:0];
      read_sel = 0; upper = 0; tick;
    end
  endtask

  task load_fw;
    integer a, b;
    begin
      nib(0); nib(4); nib(0); nib(0);
      for (a = 0; a < WORDS; a = a + 1) begin
        nib(1);
        for (b = 5; b >= 0; b = b - 1) nib(rom[a][4*b+:4]);
      end
      nib(2);
    end
  endtask

  // Run one 16-bit mode-0 transaction; return 0 on PASS, nonzero code on FAIL.
  // fail_code: 1=MISO driven early, 2=wrong reply bit/oe on rise, 3=hold violation,
  //            4=bad cmd publish, 5=bad exit status/oe, 6=host did not finish TX in time
  task run_frame(
    input [7:0] cmd,
    input [7:0] reply,
    input integer live_tx,
    input integer inter_byte_pause,
    input integer host_delay_ticks,
    output integer fail_code,
    output integer fail_bit
  );
    integer i, t;
    reg [7:0] got_cmd;
    reg tx_sent, rx_popped;
    begin
      fail_code = 0;
      fail_bit = -1;
      tx_sent = 0;
      rx_popped = 0;
      got_cmd = 0;
      pins = 8'h08;
      nib(9); // STREAM
      if (!live_tx) begin
        send_tx(reply);
        tx_sent = 1;
      end
      repeat(4) tick;
      pins[3] = 0; // assert CSn
      // Run command byte and reply byte. In live_tx mode, host reacts concurrently
      // while SCK keeps toggling (unless inter_byte_pause > 0 pauses SCK low).
      fork
        begin : bus_thread
          // Byte 0: command bits (MSB first).
          for (i = 7; i >= 0; i = i - 1) begin
            pins[0] = cmd[i];
            repeat(HALF) begin
              tick;
              if (oe[1] !== 0 && fail_code == 0) begin fail_code = 1; fail_bit = 15 - i; end
            end
            pins[2] = 1;
            repeat(HALF) begin
              tick;
              if (oe[1] !== 0 && fail_code == 0) begin fail_code = 1; fail_bit = 15 - i; end
            end
            pins[2] = 0;
          end
          if (inter_byte_pause > 0) begin
            repeat(inter_byte_pause) tick;
          end
          // Byte 1: reply bits (MSB first). Require MISO driven & exact >=1 tick before rise and held across high.
          for (i = 7; i >= 0; i = i - 1) begin
            pins[0] = 0;
            repeat(HALF) tick;
            if ((oe[1] !== 1 || val[1] !== reply[i]) && fail_code == 0) begin
              fail_code = 2; fail_bit = 7 - i;
            end
            pins[2] = 1;
            repeat(HALF) begin
              tick;
              if ((oe[1] !== 1 || val[1] !== reply[i]) && fail_code == 0) begin
                fail_code = 3; fail_bit = 7 - i;
              end
            end
            pins[2] = 0;
          end
          repeat(HALF) tick;
          pins[3] = 1; // deassert CSn
        end
        begin : host_thread
          if (live_tx) begin
            while (!uo[6] && uo[4]) tick;
            if (host_delay_ticks > 0) repeat(host_delay_ticks) tick;
            if (uo[6]) begin
              read_rx(got_cmd);
              if (got_cmd !== cmd && fail_code == 0) begin fail_code = 4; fail_bit = got_cmd; end
              nib(7); // POP
              rx_popped = 1;
            end
            if (uo[7]) begin
              send_tx(reply);
              tx_sent = 1;
            end else if (fail_code == 0) begin
              fail_code = 6; fail_bit = 0;
            end
          end
        end
      join
      for (t = 0; t < 40 && uo[4]; t = t + 1) tick;
      if (!live_tx && uo[6]) begin
        read_rx(got_cmd);
        if (got_cmd !== cmd && fail_code == 0) begin fail_code = 4; fail_bit = got_cmd; end
        nib(7);
      end
      if ((uo[4] !== 0 || uo[3:0] !== 4'd1 || oe !== 0) && fail_code == 0) begin
        fail_code = 5; fail_bit = uo[3:0];
      end
      // Clean up any leftover stream state on failure before next frame.
      if (uo[4]) nib(5);
      if (uo[6]) nib(7);
    end
  endtask

  integer r, fc, fb, passes, first_fail_r, first_fc, first_fb;
  reg [7:0] exp_cmd;
  initial begin
    $readmemh("spi_target_live.hex", rom);
    repeat(6) tick; rst_n = 1; repeat(4) tick;
    load_fw();

    if (MODE == 0 || MODE == 1) begin
      passes = 0; first_fail_r = -1; first_fc = 0; first_fb = -1;
      for (r = 0; r < 256; r = r + 1) begin
        exp_cmd = (MODE == 1) ? (r[7:0] ^ 8'hA5) : 8'hD0;
        run_frame(exp_cmd, r[7:0], MODE, 0, 0, fc, fb);
        if (fc == 0) passes = passes + 1;
        else if (first_fail_r < 0) begin first_fail_r = r; first_fc = fc; first_fb = fb; end
      end
      $display("MODE=%0d HALF=%0d PASS=%0d/256 FIRST_FAIL_R=%0d CODE=%0d BIT=%0d",
               MODE, HALF, passes, first_fail_r, first_fc, first_fb);
    end else begin
      // 1) Late host WITHOUT inter-byte pause: SPI has no clock stretching -> expect failure.
      run_frame(8'hD0, 8'hD0 ^ 8'hA5, 1, 0, 40, fc, fb);
      if (fc == 0) $fatal(1, "expected late host without SCK pause to miss reply edge");
      $display("PASS late host without SCK pause fails as expected (code=%0d bit=%0d)", fc, fb);

      // 2) Clean retry immediately after fault, with inter-byte pause allowing live host reply (all 256 values).
      passes = 0;
      for (r = 0; r < 256; r = r + 1) begin
        run_frame(r[7:0] ^ 8'hA5, r[7:0], 1, 12, 0, fc, fb);
        if (fc != 0) $fatal(1, "live paused-gap reply failed r=%0d code=%0d bit=%0d", r, fc, fb);
        passes = passes + 1;
      end
      $display("PASS live reply with inter-byte SCK pause: %0d/256 (HALF=%0d)", passes, HALF);

      // 3) Stopped clock with CSn low -> wait 2,1,240 times out with status 2 and MISO released.
      pins = 8'h08;
      nib(9);
      send_tx(8'h60);
      repeat(4) tick;
      pins[3] = 0; // assert CSn, leave SCK stuck low
      repeat(300) tick;
      if (uo[4] !== 0 || uo[3:0] !== 4'd2 || oe !== 0)
        $fatal(1, "stopped clock did not timeout cleanly: uo=%h oe=%h", uo, oe);
      pins[3] = 1;
      $display("PASS stopped clock releases MISO with status 2");

      // 4) Recovery without reset or reload.
      run_frame(8'hD0, 8'hD0 ^ 8'hA5, 1, 12, 0, fc, fb);
      if (fc != 0) $fatal(1, "recovery after stopped clock failed code=%0d bit=%0d", fc, fb);
      $display("PASS recovery after stopped clock without reset or reload");
    end
    $finish;
  end
  initial begin #200000000; $fatal(1, "spi_target_live timeout"); end
endmodule
