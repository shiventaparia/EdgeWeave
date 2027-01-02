"""Cycle-accurate reference model of EdgeWeave V3 from the documented ISA.

Derived from RTL_CHECKPOINT.md, STREAMING.md, docs/info.md, and
experiments/v3_tx/README.md (ADDR_BITS == 8, 256 x 24-bit store).
Unlike model.py (an early tuple-based sketch), this steps one clock edge
at a time including the 2-FF input/request synchronizers, command parser,
tx_tail frame guard, readback cursor, status codes, and watchdog budget.

Design/doc clarifications surfaced by differential testing are documented
explicitly in docs/isa_diff.md and never hidden.
"""
from dataclasses import dataclass, field


# Parser states (documented command framing)
IDLE = 0
LOAD_WORD = 1
LOAD_OD = 2
LOAD_TX = 3

# Documented status codes (RTL_CHECKPOINT.md)
ST_IDLE = 0
ST_HALT_OK = 1
ST_WAIT_TIMEOUT = 2
ST_OD_HIGH = 3
ST_WATCHDOG = 4
ST_BAD_OP_OR_ADDR = 5
ST_BAD_HOST = 6
ST_HOST_STOP = 7
ST_HALT_ERR = 8

# Default watchdog budget at 12 MHz (100 ms)
DEFAULT_WATCHDOG = 1_200_000


@dataclass(frozen=True)
class Outputs:
    h_ack: int
    busy: int
    status: int
    pad_out: int
    pad_oe: int
    samples: int  # {tx_ready, rx_valid, rx_valid ? rx_byte : history}

    def pack(self):
        return (
            (self.h_ack << 31)
            | (self.busy << 30)
            | (self.status << 26)
            | (self.pad_out << 18)
            | (self.pad_oe << 10)
            | self.samples
        )


@dataclass
class EdgeWeaveModel:
    """Cycle-accurate behavioral model of the EdgeWeave V3 core."""

    watchdog: int = DEFAULT_WATCHDOG
    addr_bits: int = 8
    # Optional fault injection hook for negative controls only.
    fault: str | None = None

    # Synchronizers (two-stage)
    req_m: int = 0
    req_s: int = 0
    in_m: int = 0
    in_s: int = 0

    # Host interface & parser
    h_ack: int = 0
    parser: int = IDLE
    parts: int = 0
    shift: int = 0
    tx_tail: int = 0
    read_part: int = 0

    # Program store & loader state (not cleared by rst_n)
    mem: list = field(default_factory=list)
    length: int = 0
    pc: int = 0
    loading: int = 0
    committed: int = 0
    od: int = 0

    # Execution state
    busy: int = 0
    status: int = 0
    streaming: int = 0
    pad_out: int = 0
    pad_oe: int = 0
    loop_count: int = 0
    delay_left: int = 0
    waiting: int = 0
    wait_left: int = 0
    budget: int = 0

    # Data / streaming registers
    history: int = 0
    rx_byte: int = 0
    rx_valid: int = 0
    tx_byte: int = 0
    tx_shift: int = 0
    tx_valid: int = 0
    bits_left: int = 0

    # Coverage counters (observed during execution)
    opcode_counts: dict = field(default_factory=dict)
    status_counts: dict = field(default_factory=dict)
    cmd_counts: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.mem:
            self.mem = [0] * (1 << self.addr_bits)

    @property
    def depth(self):
        return 1 << self.addr_bits

    def outputs(self):
        tx_ready = int(
            self.streaming
            and self.busy
            and not self.tx_valid
            and self.parser == IDLE
            and self.tx_tail == 0
        )
        data = self.rx_byte if self.rx_valid else self.history
        samples = (tx_ready << 9) | (self.rx_valid << 8) | (data & 0xFF)
        return Outputs(
            h_ack=self.h_ack & 1,
            busy=self.busy & 1,
            status=self.status & 0xF,
            pad_out=self.pad_out & 0xFF,
            pad_oe=self.pad_oe & 0xFF,
            samples=samples,
        )

    def _record_status(self, reason):
        self.status_counts[reason] = self.status_counts.get(reason, 0) + 1

    def _halt(self, reason):
        self.parser = IDLE
        self.busy = 0
        self.pad_oe = 0
        self.pad_out = 0
        self.waiting = 0
        self.delay_left = 0
        self.status = reason
        self._record_status(reason)

    def step(self, rst_n, h_data, h_req, pad_in):
        """Advance one rising edge of clk and return post-edge Outputs."""
        rst_n = 1 if rst_n else 0
        h_data &= 0xF
        h_req = 1 if h_req else 0
        pad_in &= 0xFF

        # Sample pre-edge state for synchronous update semantics.
        req_m, req_s = self.req_m, self.req_s
        in_m, in_s = self.in_m, self.in_s
        h_ack = self.h_ack
        parser = self.parser
        parts = self.parts
        shift = self.shift
        tx_tail = self.tx_tail
        read_part = self.read_part
        length = self.length
        pc = self.pc
        loading = self.loading
        committed = self.committed
        od = self.od
        busy = self.busy
        streaming = self.streaming
        pad_out = self.pad_out
        pad_oe = self.pad_oe
        loop_count = self.loop_count
        delay_left = self.delay_left
        waiting = self.waiting
        wait_left = self.wait_left
        budget = self.budget
        history = self.history
        rx_byte = self.rx_byte
        rx_valid = self.rx_valid
        tx_byte = self.tx_byte
        tx_shift = self.tx_shift
        tx_valid = self.tx_valid
        bits_left = self.bits_left

        # Two-stage synchronizers
        if not rst_n:
            self.req_m = self.req_s = 0
            self.in_m = self.in_s = 0
            self.h_ack = 0
            self.parser = IDLE
            self.parts = 0
            self.shift = 0
            self.tx_tail = 0
            self.length = 0
            self.pc = 0
            self.loading = 0
            self.committed = 0
            self.od = 0
            self.loop_count = 0
            self.history = 0
            self.read_part = 0
            self.streaming = 0
            self.rx_valid = 0
            self.tx_valid = 0
            self.bits_left = 0
            self.tx_byte = 0
            self.tx_shift = 0
            self.rx_byte = 0
            self.budget = 0
            self.wait_left = 0
            self._halt(ST_IDLE)
            return self.outputs()

        self.req_m = h_req
        self.req_s = req_m
        self.in_m = pad_in
        self.in_s = in_m

        host_strobe = req_s != h_ack
        discard_tx = (tx_tail != 0 and parser != LOAD_TX)
        if self.fault == "drop_tx_guard":
            discard_tx = False
        request = host_strobe and not discard_tx
        tx_ready = bool(streaming and busy and not tx_valid and parser == IDLE and tx_tail == 0)
        pop = bool(request and parser == IDLE and h_data == 7 and rx_valid)
        stop_now = bool(request and parser == IDLE and h_data == 5)
        op = self.mem[pc & (self.depth - 1)]

        # V3 2-nibble TX frame guard (experiments/v3_tx/README.md)
        if host_strobe:
            if tx_tail != 0:
                self.tx_tail = tx_tail - 1
            elif parser == IDLE and h_data == 6:
                self.tx_tail = 2

        self.h_ack = req_s

        # Host request handler
        if request:
            if parser == IDLE:
                self.cmd_counts[h_data] = self.cmd_counts.get(h_data, 0) + 1
            if pop:
                self.rx_valid = 0
            if busy and streaming:
                if parser == LOAD_TX:
                    if parts == 0:
                        self.shift = (shift & ~0xF) | h_data
                        self.parts = 1
                    else:
                        self.tx_byte = ((shift & 0xF) << 4) | h_data
                        self.tx_valid = 1
                        self.parser = IDLE
                elif h_data == 6 and tx_ready:
                    self.parser = LOAD_TX
                    self.parts = 0
            elif not busy:
                if parser == LOAD_WORD:
                    new_shift = ((shift & 0xFFFFF) << 4) | h_data
                    self.shift = new_shift
                    if parts == 5:
                        self.mem[length & (self.depth - 1)] = new_shift
                        self.length = (length + 1) & 0x1FF
                        self.parser = IDLE
                    self.parts = (parts + 1) & 0x7
                elif parser == LOAD_OD:
                    if parts == 1:
                        self.od = ((shift & 0xF) << 4) | h_data
                        self.parser = IDLE
                    else:
                        self.shift = (shift & ~0xF) | h_data
                    self.parts = (parts + 1) & 0x7
                else:
                    if h_data == 0:  # BEGIN
                        self.rx_valid = 0
                        self.streaming = 0
                        self.length = 0
                        self.loading = 1
                        self.committed = 0
                        self.status = ST_IDLE
                    elif h_data == 1:  # APPEND
                        if loading and length < self.depth:
                            self.parser = LOAD_WORD
                            self.parts = 0
                        else:
                            self.status = ST_BAD_HOST
                            self._record_status(ST_BAD_HOST)
                    elif h_data == 2:  # COMMIT
                        if loading and length != 0:
                            self.pc = 0
                            self.read_part = 0
                            self.committed = 1
                            self.loading = 0
                            self.status = ST_IDLE
                        else:
                            self.status = ST_BAD_HOST
                            self._record_status(ST_BAD_HOST)
                    elif h_data in (3, 9):  # RUN / STREAM
                        if committed:
                            self.read_part = 3
                            self.streaming = int(h_data == 9)
                            self.rx_valid = 0
                            self.tx_valid = 0
                            self.bits_left = 0
                            self.busy = 1
                            self.status = ST_IDLE
                            self.pc = 0
                            self.budget = self.watchdog
                            self.history = 0
                            self.loop_count = 0
                            self.waiting = 0
                            self.delay_left = 0
                            self.pad_oe = 0
                            self.pad_out = 0
                        else:
                            self.status = ST_BAD_HOST
                            self._record_status(ST_BAD_HOST)
                    elif h_data == 4:  # LOAD_OD
                        self.parser = LOAD_OD
                        self.parts = 0
                    elif h_data == 5:  # STOP
                        self._halt(ST_HOST_STOP)
                    elif h_data == 7:  # POP
                        if not rx_valid:
                            self.status = ST_BAD_HOST
                            self._record_status(ST_BAD_HOST)
                    elif h_data == 8:  # READBACK
                        if committed and read_part != 3 and pc < length:
                            if read_part == 0:
                                self.history = (op >> 16) & 0xFF
                                self.read_part = 1
                            elif read_part == 1:
                                self.history = (op >> 8) & 0xFF
                                self.read_part = 2
                            else:
                                self.history = op & 0xFF
                                self.read_part = 0
                                self.pc = (pc + 1) & 0x1FF
                            self.status = ST_IDLE
                        else:
                            self.status = ST_BAD_HOST
                            self._record_status(ST_BAD_HOST)
                    else:  # 6 (rejected TX header) and 10..15
                        self.status = ST_BAD_HOST
                        self._record_status(ST_BAD_HOST)

        # Execution engine (priority: STOP > watchdog > delay > bounds > opcode)
        if busy:
            if stop_now:
                self._halt(ST_HOST_STOP)
            elif budget == 0:
                self._halt(ST_WATCHDOG)
            else:
                if streaming and pop:
                    self.budget = self.watchdog
                else:
                    self.budget = (budget - 1) & 0xFFFFFF
                if delay_left != 0:
                    self.delay_left = delay_left - 1
                elif pc >= length:
                    self._halt(ST_BAD_OP_OR_ADDR)
                else:
                    opcode = (op >> 20) & 0xF
                    pin = (op >> 17) & 0x7
                    level = (op >> 16) & 0x1
                    imm16 = op & 0xFFFF
                    imm8 = op & 0xFF
                    lane_mask = 1 << pin
                    self.opcode_counts[opcode] = self.opcode_counts.get(opcode, 0) + 1

                    if opcode == 0:  # HALT
                        self._halt(ST_HALT_ERR if (op & 1) else ST_HALT_OK)
                    elif opcode == 1:  # DRIVE
                        drive_oe = (op >> 8) & 0xFF
                        drive_data = op & 0xFF
                        bad_od = drive_oe & drive_data & od
                        if self.fault == "drop_od_guard":
                            bad_od = 0
                        if bad_od:
                            self._halt(ST_OD_HIGH)
                        else:
                            self.pad_oe = drive_oe
                            self.pad_out = drive_data
                            self.pc = (pc + 1) & 0x1FF
                    elif opcode == 2:  # DELAY
                        self.delay_left = 0 if imm16 == 0 else imm16 - 1
                        self.pc = (pc + 1) & 0x1FF
                    elif opcode == 3:  # WAIT
                        if imm16 == 0:
                            self._halt(ST_BAD_OP_OR_ADDR)
                        elif ((in_s >> pin) & 1) == level:
                            self.pc = (pc + 1) & 0x1FF
                            self.waiting = 0
                        elif (not waiting and imm16 == 1) or (waiting and wait_left == 1):
                            self._halt(ST_WAIT_TIMEOUT)
                        else:
                            self.waiting = 1
                            self.wait_left = (wait_left - 1) if waiting else (imm16 - 1)
                    elif opcode == 4:  # SAMPLE
                        self.history = ((history << 1) | ((in_s >> pin) & 1)) & 0xFF
                        self.pc = (pc + 1) & 0x1FF
                    elif opcode == 5:  # COUNT
                        self.loop_count = imm8
                        self.pc = (pc + 1) & 0x1FF
                    elif opcode == 6:  # LOOP
                        if loop_count > 1:
                            self.loop_count = loop_count - 1
                            self.pc = imm8
                        else:
                            self.loop_count = 0
                            self.pc = (pc + 1) & 0x1FF
                    elif opcode == 7:  # JPIN / JSAMPLE
                        bit = (history & 1) if (op & 0x100) else ((in_s >> pin) & 1)
                        if bit == level:
                            self.pc = imm8
                        else:
                            self.pc = (pc + 1) & 0x1FF
                    elif opcode == 8:  # JMP
                        self.pc = imm8
                    elif opcode == 9:  # SHIFTOUT
                        tx_bit = ((tx_byte >> 7) & 1) if bits_left == 0 else ((tx_shift >> 7) & 1)
                        shifting = (bits_left != 0) or bool(tx_valid)
                        if not streaming:
                            self._halt(ST_BAD_OP_OR_ADDR)
                        elif shifting:
                            if ((od >> pin) & 1) and tx_bit:
                                self._halt(ST_OD_HIGH)
                            else:
                                self.pad_oe = pad_oe | lane_mask
                                self.pad_out = (pad_out & ~lane_mask) | (lane_mask if tx_bit else 0)
                                if bits_left == 0:
                                    self.tx_valid = 0
                                    self.bits_left = 7
                                    self.tx_shift = (tx_byte << 1) & 0xFF
                                else:
                                    self.bits_left = bits_left - 1
                                    self.tx_shift = (tx_shift << 1) & 0xFF
                                self.pc = (pc + 1) & 0x1FF
                    elif opcode == 10:  # PUBLISH
                        if not streaming:
                            self._halt(ST_BAD_OP_OR_ADDR)
                        elif not rx_valid:
                            self.rx_byte = history
                            self.rx_valid = 1
                            self.pc = (pc + 1) & 0x1FF
                    elif opcode == 11:  # TOGGLE
                        if not streaming:
                            self._halt(ST_BAD_OP_OR_ADDR)
                        elif (od >> pin) & 1:
                            self._halt(ST_OD_HIGH)
                        else:
                            self.pad_oe = pad_oe | lane_mask
                            self.pad_out = pad_out ^ lane_mask
                            self.pc = (pc + 1) & 0x1FF
                    else:  # Undefined opcodes 12..15
                        self._halt(ST_BAD_OP_OR_ADDR)

        return self.outputs()
