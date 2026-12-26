"""Generate a full duplex mode 0 exchange, or replay the streaming bench."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from verify import simulate, write_hex


def spi_stream(count=16):
    if not 0 <= count <= 255:
        raise ValueError("0 means repeat, finite counts must fit one byte")
    seq = ["drive 13,8", "delay 11"]
    if count:
        seq.append(f"count {count}")
    seq += ["drive 13,0", "byte:"]
    for _ in range(8):
        seq += ["shiftout 0","delay 10","toggle 2","delay 8","sample 1","delay 2","toggle 2"]
    seq += ["publish", "loop byte" if count else "jmp byte"]
    if count:
        seq += ["delay 11","drive 13,8","delay 11","halt"]
    return "\n".join(seq)+"\n"


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--emit",type=int)
    p.add_argument("--netlist",type=Path)
    opts=p.parse_args()
    if opts.emit is not None:
        print(spi_stream(opts.emit),end="")
    else:
        with TemporaryDirectory() as d:
            n=write_hex(Path(d)/"stream.hex",spi_stream())
            simulate(Path(d),"tb_stream",f"-DN={n}",
                     netlist=opts.netlist.resolve() if opts.netlist else None)
