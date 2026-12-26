"""Assemble the documented EdgeWeave v1 text format to 24-bit hex words."""
import argparse
from pathlib import Path

def assemble(text):
    labels, rows = {}, []
    for line_no, raw in enumerate(text.splitlines(),1):
        line = raw.split("#",1)[0].strip()
        if not line:
            continue
        if ":" in line:
            label, line = (x.strip() for x in line.split(":",1))
            if not label.isidentifier() or label in labels:
                raise ValueError(f"line {line_no}: invalid/duplicate label")
            labels[label] = len(rows)
        if line:
            rows.append((line_no,line.replace(","," ").split()))
    if not 1 <= len(rows) <= 256:
        raise ValueError("image must contain 1–256 words")

    def num(x, maximum, minimum=0):
        v = int(x,0)
        if not minimum <= v <= maximum:
            raise ValueError(f"{v} outside {minimum}..{maximum}")
        return v

    def address(target):
        addr = labels[target] if target in labels else num(target,255)
        if addr >= len(rows):
            raise ValueError("branch outside image")
        return addr

    words = []
    for ln, (op,*a) in rows:
        try:
            match op.lower(),a:
                case "halt", []: w = 0
                case "halt", [error]: w = num(error,1)
                case "drive", [oe,value]:
                    w = 0x100000 | num(oe,255)<<8 | num(value,255)
                case "delay", [n]:
                    w = 0x200000 | num(n,65535)
                case "wait", [pin,val,n]:
                    w = 0x300000 | num(pin,7)<<17 | num(val,1)<<16 | num(n,65535,1)
                case "sample", [pin]: w = 0x400000 | num(pin,7)<<17
                case "count", [n]: w = 0x500000 | num(n,255)
                case "loop", [target]: w = 0x600000 | address(target)
                case "jpin", [pin,val,target]:
                    w = 0x700000 | num(pin,7)<<17 | num(val,1)<<16 | address(target)
                case "jsample", [val,target]:
                    w = 0x700100 | num(val,1)<<16 | address(target)
                case "jmp", [target]: w = 0x800000 | address(target)
                case "shiftout", [pin]: w = 0x900000 | num(pin,7)<<17
                case "publish", []: w = 0xa00000
                case "toggle", [pin]: w = 0xb00000 | num(pin,7)<<17
                case _: raise ValueError(f"bad instruction or operand count: {op}")
        except ValueError as e:
            raise ValueError(f"line {ln}: {e}") from e
        words.append(w)
    return words

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("--host", metavar="OD_MASK", type=lambda value: int(value, 0),
                   help="print host load nibbles with this open-drain mask, omitting RUN")
    args = p.parse_args()
    try:
        words = assemble(args.source.read_text(encoding="utf-8-sig"))
        if args.host is None:
            for word in words:
                print(f"{word:06x}")
        else:
            from fpga.host_nibbles import load_commands
            print(load_commands(words, args.host))
    except ValueError as error:
        p.error(str(error))
