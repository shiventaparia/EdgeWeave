"""Host helpers for the V3 toggle handshake.

io.command(n) presents one nibble, toggles REQ and waits for matching ACK.
io.read(mode) samples uo_out with ui_in[6:5] set to mode, without a toggle.
Use one host, bound adapter calls and reset after any partial transfer.
"""
from time import monotonic

from fpga.host_nibbles import load_commands

STATUS_MASK = 0x0F
BUSY = 0x10
RX_VALID = 0x40
TX_READY = 0x80
MODE_STATUS = 0
MODE_LO = 2
MODE_HI = 3


def byte(io):
    return ((io.read(MODE_HI) & 15) << 4) | (io.read(MODE_LO) & 15)


def _require_idle(io):
    if io.read(MODE_STATUS) & BUSY:
        raise IOError("engine busy before host command")


def load_verified(io, words, od=0):
    """Check every load handshake, then compare all three bytes of each word."""
    words = list(words)
    # Validate the entire image and mask before issuing even BEGIN.
    frame = (int(n, 16) for n in load_commands(words, od).split())
    _require_idle(io)

    def send(nibble, phase):
        io.command(nibble)
        flags = io.read(MODE_STATUS)
        if flags & (BUSY | STATUS_MASK):
            raise IOError(f"{phase}: status {flags & STATUS_MASK}, busy {bool(flags & BUSY)}")

    # BEGIN clears sticky status from the previous run. LOAD_OD alone does not.
    send(next(frame), "BEGIN")
    if od is not None:
        for _ in range(3):
            send(next(frame), "LOAD_OD")
    for i in range(len(words)):
        send(next(frame), f"APPEND word {i}")
        for _ in range(6):
            send(next(frame), f"payload word {i}")
    send(next(frame), "COMMIT")
    for i, expected in enumerate(words):
        actual = 0
        for j in range(3):
            send(8, f"readback word {i} byte {j}")
            actual = (actual << 8) | byte(io)
        if actual != expected:
            raise IOError(f"word {i}: expected {expected:06x}, got {actual:06x}")


def exchange(io, payload, timeout=1.0, *, sleep=None, poll_interval=0.001):
    """Exchange one frame with matching firmware. Pass sleep=time.sleep to pace idle polls."""
    payload = bytes(payload)
    if poll_interval < 0:
        raise ValueError("negative poll interval")
    _require_idle(io)
    sent = 0
    result = bytearray()
    deadline = monotonic() + timeout
    # Only send STOP at a known command boundary with a confirmed ACK.
    safe_to_stop = False
    try:
        io.command(9)
        safe_to_stop = True
        while monotonic() < deadline:
            flags = io.read(MODE_STATUS)
            if flags & RX_VALID:
                # The last published byte can outlive busy.
                result.append(byte(io))
                safe_to_stop = False
                io.command(7)
                safe_to_stop = True
            elif not flags & BUSY:
                status = flags & STATUS_MASK
                if status != 1 or len(result) != len(payload) or sent != len(payload):
                    raise IOError(f"status {status}, TX {sent}, RX {len(result)}")
                return bytes(result)
            elif flags & STATUS_MASK:
                raise IOError(f"stream status {flags & STATUS_MASK}")
            elif flags & TX_READY and sent < len(payload):
                # A halt can occur between observing ready and the command ACK.
                safe_to_stop = False
                io.command(6)
                for shift in (4, 0):
                    state = io.read(MODE_STATUS)
                    if (state & (BUSY | STATUS_MASK)) != BUSY:
                        raise IOError(f"LOAD_TX interrupted at byte {sent}, status {state & STATUS_MASK}")
                    io.command((payload[sent] >> shift) & 15)
                safe_to_stop = True
                sent += 1
            elif sleep is not None:
                sleep(min(poll_interval, max(0, deadline - monotonic())))
        raise TimeoutError("stream host timed out")
    except Exception:
        # A 5 inside LOAD_TX is data. If an adapter fails mid-frame the
        # caller must reset. A failed cleanup must not mask the cause.
        try:
            if safe_to_stop and io.read(MODE_STATUS) & BUSY:
                io.command(5)
        except Exception:
            pass
        raise


def exchange16(io, payload, timeout=1.0, **options):
    """Backward-compatible fixed-length entry point."""
    payload = bytes(payload)
    if len(payload) != 16:
        raise ValueError("expected a 16-byte exchange")
    return exchange(io, payload, timeout, **options)
