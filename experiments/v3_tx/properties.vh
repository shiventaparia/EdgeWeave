  // Keep the V2 invariants and arbitrary-instruction abstraction in prove.py.
  always @(posedge clk) if (started) begin
    assert(tx_tail <= 2);
    if (parser == LOAD_TX) begin
      assert(tx_tail == 2 - parts);
      assert(request == (req_s != h_ack));
    end
    if (tx_tail != 0) begin
      assert(parser == IDLE || parser == LOAD_TX);
      assert(!tx_ready);
      if (parser == IDLE) assert(!request && !pop && !stop_now);
    end else begin
      assert(request == (req_s != h_ack));
      assert(tx_ready == (streaming && busy && !tx_valid && parser == IDLE));
    end

    if (!$past(rst_n)) assert(tx_tail == 0);
    else begin
      if ($past(req_s == h_ack)) assert(tx_tail == $past(tx_tail));
      else if ($past(tx_tail != 0)) assert(tx_tail == $past(tx_tail) - 1);
      else if ($past(parser == IDLE && h_data == 6)) assert(tx_tail == 2);
      else assert(tx_tail == 0);

      if ($past(tx_tail != 0 && parser == IDLE && req_s != h_ack)) begin
        assert(parser == IDLE);
        // A running engine may still retire instructions or halt. In idle,
        // even a payload that looks like RUN or BEGIN has no side effects.
        if (!$past(busy)) begin
          assert(!busy && committed == $past(committed) && loading == $past(loading));
          assert(status == $past(status) && length == $past(length) && od == $past(od));
          assert(pc == $past(pc) && read_part == $past(read_part));
          assert(history == $past(history) && streaming == $past(streaming));
          assert(rx_valid == $past(rx_valid) && rx_byte == $past(rx_byte));
          assert(tx_valid == $past(tx_valid) && tx_byte == $past(tx_byte));
        end
      end
      if (busy && $past(tx_ready && req_s != h_ack && h_data == 6))
        assert(parser == LOAD_TX && parts == 0);
      if (busy && $past(parser == LOAD_TX && req_s != h_ack && parts == 0)) begin
        assert(parser == LOAD_TX && parts == 1);
        assert(shift[3:0] == $past(h_data));
      end
      if ($past(parser == LOAD_TX && req_s != h_ack && parts == 1)) begin
        assert(tx_valid && tx_byte == $past({shift[3:0], h_data}));
      end
    end
  end
