# EdgeWeave follow-up design questions

V3 implements [TX frame recovery](../experiments/v3_tx/). The other proposals below are future work. The [V2 design](../results/v2.md) is archived separately.

## 1. Make host failures recoverable

- Enforce `4 <= ADDR_BITS <= 8` for the existing bank organization or derive PC, length, bank and jump widths from the capacity. Exercise every allowed depth and out-of-image branch.
- **Implemented in V3.** Command 6 owns two following transfers even after rejection or HALT. Engine timeout preserves framing. Reset cancels an incomplete frame. A sticky host error flag remains an option.
- Lock the open-drain mask after COMMIT or invalidate the committed image when command 4 changes it. Check that a new mask cannot silently change a verified program's behavior.
- Reset `pending` and `row` explicitly in the IHP store. Check reset during the last APPEND and prove no stale write crosses reset.
- Consider an opt-in TX-only watchdog service event for continuous senders. Require actual forward progress so a stuck transmitter still releases its pins.
- Evaluate an XOR or CRC-8 command to speed up load checks. Retain command 8 for exact byte comparisons and fault localization.

## 2. Spend cycles and storage where they matter

Compare a second loop counter with a one- or two-entry CALL/RET stack. Measure image size and edge timing for [SPI](../examples/spi_stream16.ew), [I²C](../examples/i2c_reg_read.ew) and [PS/2](../examples/ps2_rx.ew). Account for every extra control cycle, stack overflow and underflow.

Prototype four- and eight-byte TX/RX FIFOs. At 500 kHz one byte takes 16 µs. Four queued bytes cover roughly 64 µs of host delay. To achieve continuous SCK also schedule publication and loop overhead inside the bit timing. Verify the worst service interval, full and empty transitions, frame boundaries and drain after HALT. Sustained throughput still depends on host bandwidth.

## 3. Revisit implementation and timing

- Specify `PNR_SDC_FILE` and `SIGNOFF_SDC_FILE` for the first synchronizer stages `req_m` and `in_m`. Document bundled `h_data` setup and hold relative to request and acknowledgment. Review exceptions and unconstrained endpoints explicitly.
- Compare standalone hardening of the 256 × 24 store with a shuttle-eligible IHP SRAM. Evaluate latency, area, power routing and a migration away from 11,900 manual sites and their dependence on synthesized cell names.
- Seek positive setup margin beyond V2's 0.000 ns with latch borrowing. Evaluate min/max RC extraction and SDF gate simulation alongside nominal-interconnect STA. Rerun functional proofs, layout, DRC, LVS, antenna, electrical checks, precheck and routed tests on one revision.
- Confirm the shuttle naming rules before replacing `tt_um_edgeweave` with `tt_um_shiventaparia_edgeweave`. Coordinate wrapper, metadata, testbench and artifact names.

## 4. Collect physical evidence

Follow the [PYNQ-Z2 lab](../fpga/LAB.md) for the expected `0111 → 1011 → 0111` sequence. Follow the [sensor lab](../PERIPHERALS.md) with a real BME280 and capture `D0 → 60` on a logic analyzer at 20 MS/s or faster. Preserve raw traces, board and sensor revisions, clock settings, bitstream, source revision and SHA-256 receipts. Mark the measurements pending until the experiment is performed.
