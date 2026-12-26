"""Transport-neutral host. io.command(n) toggles REQ and waits for matching ACK.
io.read(mode) returns uo_out after ui_in[6:5] settles with no REQ toggle.
All adapter calls must implement hardware timeouts.
"""
from time import monotonic
from fpga.host_nibbles import load_commands


def byte(io):
    return ((io.read(3)&15)<<4) | (io.read(2)&15)


def load_verified(io, words):
    for n in load_commands(words, 0).split():
        io.command(int(n,16))
    for i,expected in enumerate(words):
        actual=0
        for _ in range(3):
            io.command(8)
            if io.read(0)&15:
                raise IOError(f"readback failed at word {i}")
            actual=(actual<<8)|byte(io)
        if actual!=expected:
            raise IOError(f"word {i}: expected {expected:06x}, got {actual:06x}")


def exchange16(io, payload, timeout=1.0):
    """Use after load_verified with the 16-byte program. No reload between calls."""
    payload=bytes(payload)
    if len(payload)!=16:
        raise ValueError("expected a 16-byte exchange")
    sent=0
    result=bytearray()
    deadline=monotonic()+timeout
    io.command(9)
    while monotonic()<deadline:
        flags=io.read(0)
        if flags&64:
            result.append(byte(io))
            io.command(7)
        elif not flags&16:
            if (flags&15)!=1 or len(result)!=16 or sent!=16:
                raise IOError(f"status {flags&15}, TX {sent}, RX {len(result)}")
            return bytes(result)
        elif flags&128 and sent<16:
            io.command(6)
            io.command(payload[sent]>>4)
            io.command(payload[sent]&15)
            sent+=1
    io.command(5)
    raise TimeoutError("stream host timed out")
