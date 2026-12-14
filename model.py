"""Executable architecture sketch, not cycle-accurate pad/CDC RTL."""
from dataclasses import dataclass, field

@dataclass
class Engine:
    program: tuple
    od: int = 0
    pc: int = 0
    oe: int = 0
    out: int = 0
    tick: int = 0
    release_reason: str = ""
    samples: list = field(default_factory=list)
    trace: list = field(default_factory=list)

    def pads(self, external_low):
        drive_low = self.oe & ~self.out
        return 255 & ~(drive_low | external_low)  # abstract pull-ups
    def log(self):
        self.trace.append((self.tick, self.pc, self.oe, self.out))
    def stop(self, reason):
        self.oe = self.out = 0
        self.release_reason = reason
        self.log()

    def run(self, external=lambda cycle: 0, limit=10000):
        while not self.release_reason:
            if self.tick >= limit:
                self.stop("watchdog"); break
            if not 0 <= self.pc < len(self.program):
                self.stop("bad_pc"); break
            op, *args = self.program[self.pc]
            match op:
                case "drive":
                    mask, out, oe = args
                    if (mask & out & oe & self.od):
                        self.stop("illegal_open_drain_high"); break
                    self.out = (self.out & ~mask) | (out & mask)
                    self.oe = (self.oe & ~mask) | (oe & mask)
                    self.log()
                case "delay":
                    assert args[0] > 0
                    self.tick = min(limit, self.tick + args[0] - 1)
                case "wait":
                    mask, val, n = args
                    assert n > 0
                    end = min(self.tick + n, limit)
                    while self.tick < end and self.pads(external(self.tick)) & mask != val:
                        self.tick += 1
                    if self.tick == end:
                        self.stop("watchdog" if end == limit else "pin_timeout"); break
                case "sample":
                    self.samples.append(self.pads(external(self.tick)) & args[0])
                case "halt":
                    self.stop("halt"); break
                case _:
                    self.stop("illegal_opcode"); break
            self.pc += 1
            self.tick += 1
        return self

def uart_tx(byte, bit_ticks):
    code = []
    for bit in [0, *((byte >> i) & 1 for i in range(8)), 1]:
        code.extend((("drive", 1, bit, 1), ("delay", bit_ticks - 1)))
    return (*code, ("halt",))

def spi_mode0(byte):
    code = [("drive", 7, 4, 7), ("drive", 7, 0, 7)]  # MOSI=1 pin, SCK=2, CSn=4
    for i in reversed(range(8)):
        bit = byte >> i & 1
        code.extend((("drive", 3, bit, 3), ("drive", 2, 2, 2), ("drive", 2, 0, 2)))
    return (*code, ("drive", 4, 4, 4), ("halt",))

def i2c_ack_probe():
    # SDA=1, SCL=2. Model an ACK clock only, not an I2C transaction.
    return (("drive", 3, 0, 2), ("drive", 3, 0, 0), ("wait", 2, 2, 12),
            ("sample", 1), ("drive", 2, 0, 2), ("halt",))

def pulse_message(widths):
    code = []
    for width in widths:
        code.extend((("drive", 1, 1, 1), ("delay", width - 1),
                     ("drive", 1, 0, 1), ("delay", 2)))
    return (*code, ("halt",))
