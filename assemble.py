"""Assemble EdgeWeave source into 24-bit words without changing valid encodings."""
import argparse
import sys
from pathlib import Path

def assemble(text, *, warnings=None):
    labels, rows, label_lines = {}, [], {}
    for line_no, raw in enumerate(text.splitlines(),1):
        line = raw.split("#",1)[0].strip()
        if not line:
            continue
        if ":" in line:
            label, line = (x.strip() for x in line.split(":",1))
            if not label.isidentifier() or label in labels:
                raise ValueError(f"line {line_no}: invalid/duplicate label")
            labels[label] = len(rows)
            label_lines[label] = line_no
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
    if warnings is not None:
        def warn(line, message):
            warnings.append(f"line {line}: {message}")

        for name, addr in labels.items():
            if addr == len(words):
                warn(label_lines[name], f"trailing label {name!r} has no instruction")
        # Include numeric branches so an unlabeled jump target is never
        # mistaken for dead code. Treat conditional branches as two edges.
        reachable = set()
        todo = [0]
        while todo:
            pc = todo.pop()
            if pc >= len(words) or pc in reachable:
                continue
            reachable.add(pc)
            opcode = words[pc] >> 20
            if opcode in (6, 7, 8):
                todo.append(words[pc] & 255)
            if opcode not in (0, 8):
                todo.append(pc + 1)
        counted = False
        streaming = False
        for i, (line, tokens) in enumerate(rows):
            op = tokens[0].lower()
            if op in ("shiftout", "publish", "toggle") and not streaming:
                warn(line, "shiftout, publish and toggle require STREAM (cmd 9)")
                streaming = True
            if op == "count":
                counted = True
            if op == "loop" and not counted:
                warn(line, "loop without a preceding count")
            if i not in reachable and i not in labels.values():
                warn(line, f"unreachable instruction: {op}")
    return words

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("--host", metavar="OD_MASK", type=lambda value: int(value, 0),
                   help="print host load nibbles with this open-drain mask, omitting RUN")
    p.add_argument("--strict", action="store_true", help="treat assembly warnings as errors")
    args = p.parse_args()
    try:
        warnings = []
        words = assemble(args.source.read_text(encoding="utf-8-sig"), warnings=warnings)
        if args.strict and warnings:
            p.error("\n".join(warnings))
        for warning in warnings:
            print(f"warning: {warning}", file=sys.stderr)
        if args.host is None:
            for word in words:
                print(f"{word:06x}")
        else:
            from fpga.host_nibbles import load_commands
            print(load_commands(words, args.host))
    except ValueError as error:
        p.error(str(error))
