"""Generate bus programs for the generic EdgeWeave ISA."""
import argparse
from pathlib import Path

from assemble import assemble

ROOT = Path(__file__).resolve().parent


def spi(tx, mode=0):
    """One full-duplex MSB-first byte, 12 cycles per half-period."""
    if not 0 <= tx <= 255 or mode not in range(4):
        raise ValueError("expected byte and SPI mode 0..3")
    # CSn=3, SCK=2, MISO=1, MOSI=0. Bit 1 of mode is CPOL.
    idle = (mode >> 1) << 2
    phase = mode & 1
    launch = idle ^ (phase << 2)
    capture = launch ^ 4
    seq = [f"drive 13,{8 | idle}", "delay 5"]
    if phase:
        seq += [f"drive 13,{idle}", "delay 11"]
    for n in range(7, -1, -1):
        bit = (tx >> n) & 1
        seq += [f"drive 13,{launch | bit}", "delay 11", f"drive 13,{capture | bit}",
                "delay 9", "sample 1", "delay 0"]
    if not phase:
        seq += [f"drive 13,{idle}", "delay 11"]
    seq += [f"drive 13,{8 | idle}", "delay 5", "halt"]
    return "\n".join(seq) + "\n"

def i2c_address(dev):
    # SCL=1, SDA=0, both open-drain. Fixed 7-bit address + write bit.
    seq = ["drive 1,0", "delay 60", "drive 3,0"]
    prev = 1
    for i in range(8):
        sda = 0 if (dev<<1) & (128>>i) else 1
        if sda != prev: seq += [f"drive {2|sda},0"]
        prev = sda
        seq += ["delay 64",f"drive {sda},0",
                "wait 1,1,256","delay 54",f"drive {2|sda},0"]
    seq += ["drive 2,0","delay 64","drive 0,0","wait 1,1,256",
            "delay 54","sample 0","drive 2,0", "drive 3,0","delay 64",
            "drive 1,0","wait 1,1,256","delay 54","drive 0,0","delay 60","halt"]
    return "\n".join(seq)+"\n"

def i2c_write_read(dev, register, *, unrolled=False):
    """Write a register index, then read one byte with a repeated START."""
    if not (0 <= dev <= 127 and 0 <= register <= 255):
        raise ValueError("expected 7-bit address and 8-bit register")
    # SCL=1, SDA=0. OE is the complete output-enable state.
    seq = ["wait 1,1,256", "wait 0,1,256", "delay 60", "drive 1,0",
           "delay 60", "drive 3,0"]
    low_oe = 3
    def pulse(sda, sample=False, low_delay=64):
        nonlocal low_oe
        if low_oe != 2|sda:
            seq.append(f"drive {2|sda},0")
        seq.extend([f"delay {low_delay}", f"drive {sda},0",
                    "wait 1,1,256", "delay 54"])
        if sample: seq.append("sample 0")
        seq.append(f"drive {2|sda},0")
        low_oe = 2|sda
    def write(byte):
        for i in range(7,-1,-1):
            pulse(0 if byte >> i & 1 else 1)
        pulse(0, True)
        seq.append("jsample 1,nack")
    def stop():
        return ["drive 3,0","delay 64","drive 1,0","wait 1,1,256",
                "delay 54","drive 0,0","delay 60"]
    write(dev<<1)
    write(register)
    seq.extend(["drive 2,0","delay 64","drive 0,0","wait 1,1,256",
                "delay 54","drive 1,0","delay 60","drive 3,0"])
    low_oe = 3
    write(dev<<1|1)
    if unrolled:
        # Checkpoint 05 baseline for the cycle-by-cycle comparison.
        for _ in range(8):
            pulse(0, True)
        pulse(0)
    else:
        # COUNT and each LOOP take one clock from the next SCL-low delay.
        # The last LOOP falls through to the released-SDA master NACK.
        seq.extend(["count 8", "read_bit:"])
        pulse(0, True, low_delay=63)
        seq.append("loop read_bit")
        pulse(0, low_delay=63)
    seq.extend(stop() + ["halt", "nack:"] + stop() + ["halt 1"])
    return "\n".join(seq)+"\n"


def main():
    parser = argparse.ArgumentParser(
        description="Print one EdgeWeave assembly program. With no arguments regenerate bus fixtures.")
    sub = parser.add_subparsers(dest="protocol")
    spi_args = sub.add_parser("spi", help="send one byte and sample a reply")
    spi_args.add_argument("mode", type=int, choices=range(4))
    spi_args.add_argument("byte", type=lambda x: int(x, 0))
    read_args = sub.add_parser("i2c", help="write a register index and read one byte")
    read_args.add_argument("device", type=lambda x: int(x, 0))
    read_args.add_argument("register", type=lambda x: int(x, 0))
    args = parser.parse_args()
    try:
        if args.protocol == "spi":
            print(spi(args.byte, args.mode), end="")
            return
        if args.protocol == "i2c":
            print(i2c_write_read(args.device, args.register), end="")
            return
    except ValueError as error:
        parser.error(str(error))

    examples = {"spi_d6": spi(0xd6), "i2c_a4": i2c_address(0x52),
                "i2c_reg_read": i2c_write_read(0x52, 0x19)}
    for name, source in examples.items():
        (ROOT / f"examples/{name}.ew").write_text(source, encoding="ascii", newline="\n")
    for mode in (1, 2, 3):
        examples[f"spi_{mode}"] = spi(0xd6, mode)
    for name, source in examples.items():
        words = assemble(source)
        (ROOT / f"sim/{name}.hex").write_text("".join(f"{w:06x}\n" for w in words))
        print(name, len(words))


if __name__ == "__main__":
    main()
