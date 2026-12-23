"""Schedule simultaneous 8N1 UART TX and mode-0 SPI on one EdgeWeave core."""
from argparse import ArgumentParser
from assemble import assemble

UART = 104
HALF = 12
START = UART
END = 12 * UART


def parallel(uart_byte=0x55, spi_tx=0xD69A0071C3, expect=0xA53C00FF):
    """Send a UART byte and a 40-bit SPI request. Validate a 32-bit SPI prefix."""
    for name, value, width in (("UART", uart_byte, 8), ("SPI", spi_tx, 40),
                               ("expected prefix", expect, 32)):
        if not isinstance(value, int) or not 0 <= value < 1 << width:
            raise ValueError(f"{name} requires an unsigned {width}-bit integer")
    edges = {}
    operations = {}

    def drive(tick, mask, bits):
        used, value = edges.get(tick, (0, 0))
        if mask & used or bits & ~mask:
            raise ValueError(f"conflicting lane assignment at {tick}")
        edges[tick] = (used | mask, value | bits)

    # Lanes 0..4 are MOSI, MISO, SCK, CSn and UART TX.
    drive(0, 0x1D, 0x18)
    frame = (1 << 9) | (uart_byte << 1)
    for i in range(10):
        drive(START + i*UART, 0x10, ((frame >> i) & 1) << 4)

    for i in range(40):
        low = START + 2*HALF*i
        drive(low, 0x0D, (spi_tx >> (39-i)) & 1)
        drive(low + HALF, 0x04, 0x04)
        # The two-flop input path sees a bit driven during the prior low.
        # A mismatch takes the error path without shifting out the result.
        if i < 32:
            wrong = 1 ^ ((expect >> (31-i)) & 1)
            operations[low + HALF + 1] = f"jpin 1,{wrong},bad"
        else:
            operations[low + HALF + 1] = "sample 1"
    drive(START + 80*HALF, 0x04, 0)
    drive(START + 81*HALF, 0x0D, 0x08)
    operations[END] = "halt"
    state = 0
    for tick, (mask, value) in sorted(edges.items()):
        if tick in operations:
            raise ValueError(f"two instructions at tick {tick}")
        state = (state & ~mask) | value
        operations[tick] = f"drive 0x1d,0x{state:02x}"

    lines = ["# 12 MHz, push-pull outputs, mask 0. One stream drives both buses.",
             f"# TX {uart_byte:02X}, SPI {spi_tx:010X}, expect {expect:08X} then a reply byte."]
    free = 0
    for tick, operation in sorted(operations.items()):
        if tick > free:
            lines.append(f"delay {tick-free}")
        lines.append(f"{operation}  # t={tick}")
        free = tick + 1
    lines += ["bad:", "drive 0x1d,0x18", "delay 24", "halt 1"]
    source = "\n".join(lines) + "\n"
    assemble(source)  # Also enforce the 256-word store limit.
    return source


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--uart", type=lambda v:int(v,0), default=0x55)
    p.add_argument("--tx", type=lambda v:int(v,0), default=0xD69A0071C3)
    p.add_argument("--expect", type=lambda v:int(v,0), default=0xA53C00FF)
    args = p.parse_args()
    try:
        print(parallel(args.uart, args.tx, args.expect), end="")
    except ValueError as e:
        p.error(str(e))
