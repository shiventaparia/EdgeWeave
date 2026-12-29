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
