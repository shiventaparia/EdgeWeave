"""MicroPython host adapter for the Tiny Tapeout Demo Board.

Status: simulated board interface with RTL pin replay (tt_replay.py).
NOT YET TESTED ON PHYSICAL HARDWARE.

Official SDK and pin mapping source:
  Repository: https://github.com/TinyTapeout/tt-micropython-firmware
  Release: v3.1.3 (main commit f2e54ebe45083b6f8ddb3192c042a450c2b8809e)
  Files:
    - src/ttboard/demoboard.py (DemoBoard, mode, reset_project, clock_project_PWM)
    - src/ttboard/mode.py (RPMode.ASIC_RP_CONTROL)
    - src/ttboard/pins/pins.py (ui_in, uo_out, uio_oe_pico port semantics)
    - src/ttboard/pins/gpio_map.py (maps GPIOMap = GPIOMapTTDBv3)
    - src/ttboard/pins/gpio_map_dbv3.py:
        GPIOMapTTDBv3 (default):
          UI_IN0..7  = GPIO 17..24  (ui_in[3:0]=nibble, [4]=req, [5]=hi, [6]=sample_sel, [7]=0)
          UO_OUT0..7 = GPIO 33..40  (uo_out[3:0]=status/sample, [4]=busy, [5]=ack, [6]=rx_valid, [7]=tx_ready)
          UIO0..7    = GPIO 25..32  (EdgeWeave lane0..lane7)
          PROJECT_nRST = GPIO 14, RP_PROJCLK = GPIO 16
        GPIOMapTTDBv3Alpha:
          UI_IN0..7  = GPIO 12..19, UO_OUT0..7 = GPIO 30..37, UIO0..7 = GPIO 22..29,
          PROJECT_nRST = GPIO 20, RP_PROJCLK = GPIO 21

Compatibility notes vs stream_host.py:
  - stream_host.py imports time.monotonic and fpga.host_nibbles (which imports
    argparse and pathlib). Standard MicroPython lacks argparse/pathlib and uses
    time.ticks_ms() / time.ticks_diff() instead of time.monotonic().
  - This module avoids argparse, pathlib, typing, dataclasses, and TimeoutError
    so it runs on both MicroPython and CPython.
"""
import time

STATUS_MASK = 0x0F
BUSY = 0x10
ACK_BIT = 0x20
RX_VALID = 0x40
TX_READY = 0x80
MODE_STATUS = 0
MODE_LO = 2
MODE_HI = 3


def _now_ms():
    if hasattr(time, "ticks_ms"):
        return time.ticks_ms()
    return int(time.monotonic() * 1000)


def _elapsed_ms(now, start):
    if hasattr(time, "ticks_diff"):
        return time.ticks_diff(now, start)
    return now - start


def _sleep_ms(ms):
    if hasattr(time, "sleep_ms"):
        time.sleep_ms(ms)
    else:
        time.sleep(ms / 1000.0)


def _check_timeout(start, timeout_ms):
    return _elapsed_ms(_now_ms(), start) >= timeout_ms


def encode_load_nibbles(words, od=0):
    """Return loader nibbles (list of ints 0..15) for a halted engine.

    Matches fpga/host_nibbles.py load_commands(). BEGIN (0) clears sticky
    status and invalidates the old image before LOAD_OD (4 hi lo).
    """
    if not (1 <= len(words) <= 256):
        raise ValueError("expected 1..256 instruction words")
    if od is not None and not (0 <= od <= 255):
        raise ValueError("open-drain mask must be in 0..255")
    nibbles = [0]  # BEGIN clears sticky status
    if od is not None:
        nibbles.append(4)
        nibbles.append((od >> 4) & 0xF)
        nibbles.append(od & 0xF)
    for word in words:
        if not (0 <= word < (1 << 24)):
            raise ValueError("instruction word outside 24 bits")
        nibbles.append(1)  # APPEND
        for shift in (20, 16, 12, 8, 4, 0):
            nibbles.append((word >> shift) & 0xF)
    nibbles.append(2)  # COMMIT
    return nibbles


class TTDemoBoardAdapter:
    """Implements command(n) and read(mode) over a Tiny Tapeout DemoBoard."""

    def __init__(self, tt, project_name=None, clock_hz=12000000, ack_timeout_ms=50, rp_mode=None):
        self.tt = tt
        self.clock_hz = clock_hz
        self.ack_timeout_ms = ack_timeout_ms
        self._req = 0
        self._mode = 0
        self._pending = False
        self._configure(project_name, rp_mode)

    def _configure(self, project_name, rp_mode):
        if rp_mode is None:
            try:
                from ttboard.mode import RPMode
                rp_mode = RPMode.ASIC_RP_CONTROL
            except ImportError:
                rp_mode = 1  # RPMode.ASIC_RP_CONTROL in mode.py
        if project_name is not None:
            getattr(self.tt.shuttle, project_name).enable()
        self.tt.mode = rp_mode
        # Keep all 8 bidirectional lanes as inputs on the Pico side to prevent contention.
        self.tt.uio_oe_pico.value = 0
        self.tt.ui_in.value = 0
        if self.clock_hz:
            self.tt.clock_project_PWM(self.clock_hz)

    def _write_ui(self, nibble, mode, req):
        self._mode = mode & 0x3
        self._req = req & 0x1
        # Keep ui_in[7] low per EdgeWeave datasheet.
        self.tt.ui_in.value = (self._mode << 5) | (self._req << 4) | (nibble & 0xF)

    def reset(self, hold_ms=1, settle_ms=1):
        """Assert reset before changing a possibly unacknowledged request."""
        self._pending = True
        self.tt.uio_oe_pico.value = 0
        self.tt.reset_project(True)
        self._write_ui(0, MODE_STATUS, 0)
        _sleep_ms(hold_ms)
        self.tt.reset_project(False)
        _sleep_ms(settle_ms)
        if self.tt.uo_out.value & 0xFF:
            raise OSError("reset did not clear host outputs")
        self._pending = False

    def _require_synced(self):
        if self._pending:
            raise OSError("unconfirmed host transfer, reset and reload required")

    def read(self, mode=MODE_STATUS):
        """Select status or sample nibble on ui_in[6:5] without toggling request."""
        self._require_synced()
        self._write_ui(0, mode, self._req)
        return self.tt.uo_out.value & 0xFF

    def command(self, nibble):
        """Present nibble on ui_in[3:0], toggle ui_in[4], and wait for matching uo_out[5]."""
        self._require_synced()
        if not isinstance(nibble, int) or not 0 <= nibble <= 15:
            raise ValueError("expected one host nibble in 0..15")
        # A timeout or port exception must leave data and request untouched.
        self._pending = True
        # Present data before toggling request so bundled data is stable across 2-FF sync.
        self._write_ui(nibble, self._mode, self._req)
        next_req = self._req ^ 1
        self._write_ui(nibble, self._mode, next_req)
        start = _now_ms()
        while True:
            uo = self.tt.uo_out.value & 0xFF
            if ((uo >> 5) & 1) == next_req:
                self._pending = False
                return uo
            if _check_timeout(start, self.ack_timeout_ms):
                raise OSError("ACK timeout waiting for host_ack=%d" % next_req)

    def reset_and_reload(self, words, od=0):
        """Recover from a partial command, timeout, or lost framing."""
        self.reset()
        load_verified_mp(self, words, od=od)


def read_byte(io):
    return ((io.read(MODE_HI) & 0xF) << 4) | (io.read(MODE_LO) & 0xF)


def load_verified_mp(io, words, od=0):
    """MicroPython-safe equivalent of stream_host.load_verified."""
    words = list(words)
    nibbles = encode_load_nibbles(words, od=od)
    if io.read(MODE_STATUS) & BUSY:
        raise OSError("engine busy before host command")
    for idx, nib in enumerate(nibbles):
        io.command(nib)
        flags = io.read(MODE_STATUS)
        if flags & (BUSY | STATUS_MASK):
            raise OSError("load step %d failed: status=%d busy=%d" % (idx, flags & STATUS_MASK, bool(flags & BUSY)))
    for i, expected in enumerate(words):
        actual = 0
        for j in range(3):
            io.command(8)
            flags = io.read(MODE_STATUS)
            if flags & (BUSY | STATUS_MASK):
                raise OSError("readback word %d byte %d failed: status=%d busy=%d" % (i, j, flags & STATUS_MASK, bool(flags & BUSY)))
            actual = (actual << 8) | read_byte(io)
        if actual != expected:
            raise OSError("word %d mismatch: expected %06x got %06x" % (i, expected, actual))


def exchange_mp(io, payload, timeout_ms=1000, poll_ms=0):
    """MicroPython-safe equivalent of stream_host.exchange (V3 TX-guard aware)."""
    payload = bytes(payload)
    if poll_ms < 0:
        raise ValueError("negative poll interval")
    if io.read(MODE_STATUS) & BUSY:
        raise OSError("engine busy before STREAM")
    sent = 0
    result = bytearray()
    start = _now_ms()
    # Only send STOP at a known command boundary with a confirmed ACK.
    safe_to_stop = False
    try:
        io.command(9)
        safe_to_stop = True
        while not _check_timeout(start, timeout_ms):
            flags = io.read(MODE_STATUS)
            if flags & RX_VALID:
                result.append(read_byte(io))
                safe_to_stop = False
                io.command(7)
                safe_to_stop = True
            elif not (flags & BUSY):
                status = flags & STATUS_MASK
                if status != 1 or len(result) != len(payload) or sent != len(payload):
                    raise OSError("stream ended: status=%d tx=%d rx=%d" % (status, sent, len(result)))
                return bytes(result)
            elif flags & STATUS_MASK:
                raise OSError("stream status=%d" % (flags & STATUS_MASK))
            elif (flags & TX_READY) and sent < len(payload):
                safe_to_stop = False
                io.command(6)
                for shift in (4, 0):
                    state = io.read(MODE_STATUS)
                    if (state & (BUSY | STATUS_MASK)) != BUSY:
                        raise OSError("LOAD_TX interrupted at byte %d status=%d" % (sent, state & STATUS_MASK))
                    io.command((payload[sent] >> shift) & 0xF)
                safe_to_stop = True
                sent += 1
            elif poll_ms > 0:
                remaining = timeout_ms - _elapsed_ms(_now_ms(), start)
                _sleep_ms(min(poll_ms, max(0, remaining)))
        raise OSError("stream host timed out")
    except Exception:
        # Never send STOP (5) inside LOAD_TX — it would be consumed as TX data.
        try:
            if safe_to_stop and (io.read(MODE_STATUS) & BUSY):
                io.command(5)
        except Exception:
            pass
        raise


def exchange16_mp(io, payload, timeout_ms=1000, poll_ms=0):
    payload = bytes(payload)
    if len(payload) != 16:
        raise ValueError("expected a 16-byte exchange")
    return exchange_mp(io, payload, timeout_ms=timeout_ms, poll_ms=poll_ms)
