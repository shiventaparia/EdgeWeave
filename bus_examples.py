"""Generate bus programs for the generic EdgeWeave ISA."""
from assemble import assemble
from pathlib import Path

def spi(tx):
    # CS=3, SCK=2, MISO=1, MOSI=0. 12 clocks low + high.
    seq = ["drive 13,8", "delay 5"]
    for n in range(7,-1,-1):
        b = tx >> n & 1
        seq += [f"drive 13,{b}", "delay 11", f"drive 13,{b|4}",
                "delay 9", "sample 1", "delay 0"]
    seq += ["drive 13,0", "delay 11", "drive 13,8", "delay 5", "halt"]
    return "\n".join(seq)+"\n"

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

def i2c_write_read(dev, register):
    """Write a register index, then read one byte with a repeated START."""
    if not (0 <= dev <= 127 and 0 <= register <= 255):
        raise ValueError("expected 7-bit address and 8-bit register")
    # SCL=1, SDA=0. OE is the complete output-enable state.
    seq = ["wait 1,1,256", "wait 0,1,256", "delay 60", "drive 1,0",
           "delay 60", "drive 3,0"]
    low_oe = 3
    def pulse(sda, sample=False):
        nonlocal low_oe
        if low_oe != 2|sda:
            seq.append(f"drive {2|sda},0")
        seq.extend(["delay 64", f"drive {sda},0",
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
    for _ in range(8):
        pulse(0, True)
    pulse(0)  # released SDA is master NACK for the final byte
    seq.extend(stop() + ["halt", "nack:"] + stop() + ["halt 1"])
    return "\n".join(seq)+"\n"


if __name__=="__main__":
    for name,src in {"spi_d6":spi(0xd6), "i2c_a4":i2c_address(0x52), "i2c_reg_read":i2c_write_read(0x52,0x19)}.items():
        words=assemble(src)
        Path(f"examples/{name}.ew").write_text(src)
        Path(f"sim/{name}.hex").write_text("".join(f"{w:06x}\n" for w in words))
        print(name,len(words))
