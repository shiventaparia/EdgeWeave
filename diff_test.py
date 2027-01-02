"""Seeded cycle-by-cycle differential test: isa_model.py vs rtl/edgeweave.v."""
import argparse
import os
from pathlib import Path
import random
import subprocess
from tempfile import TemporaryDirectory

from isa_model import EdgeWeaveModel, Outputs

ROOT = Path(__file__).resolve().parent
CORE = ROOT / "rtl/edgeweave.v"
BENCH = ROOT / "sim/tb_diff.v"


def unpack(val):
    return Outputs(
        h_ack=(val >> 31) & 1,
        busy=(val >> 30) & 1,
        status=(val >> 26) & 0xF,
        pad_out=(val >> 18) & 0xFF,
        pad_oe=(val >> 10) & 0xFF,
        samples=val & 0x3FF,
    )


def random_word(rng, depth):
    """Bias toward valid ISA instructions while covering undefined ops and nonzero unused bits."""
    op = rng.choices(
        range(16),
        weights=[6, 10, 8, 9, 8, 6, 6, 8, 6, 10, 8, 8, 2, 2, 2, 2],
    )[0]
    pin = rng.randrange(8)
    lvl = rng.randrange(2)
    unused_bits = rng.randrange(0x100000) if rng.random() < 0.1 else 0
    if op == 0:
        return (op << 20) | (unused_bits & ~1) | rng.randrange(2)
    if op == 1:
        oe = rng.randrange(256)
        data = rng.randrange(256)
        return (op << 20) | (unused_bits & 0xF0000) | (oe << 8) | data
    if op == 2:
        n = rng.choices([0, 1, 2, 3, 4, rng.randrange(5, 10)], weights=[3, 3, 2, 2, 1, 2])[0]
        return (op << 20) | (unused_bits & 0xF0000) | n
    if op == 3:
        n = rng.choices([0, 1, 2, 3, 4, 8, rng.randrange(9, 20)], weights=[2, 3, 3, 2, 2, 1, 1])[0]
        return (op << 20) | (pin << 17) | (lvl << 16) | n
    if op == 4:
        return (op << 20) | (pin << 17) | (unused_bits & 0x1FFFF)
    if op == 5:
        cnt = rng.choices([0, 1, 2, 3, 4, rng.randrange(5, 12)], weights=[2, 2, 3, 3, 2, 1])[0]
        return (op << 20) | (unused_bits & 0xFFF00) | cnt
    if op in (6, 8):
        target = rng.randrange(min(depth + 2, 256))
        return (op << 20) | (unused_bits & 0xFFF00) | target
    if op == 7:
        is_sample = rng.randrange(2)
        target = rng.randrange(min(depth + 2, 256))
        return (op << 20) | (pin << 17) | (lvl << 16) | (is_sample << 8) | target
    if op in (9, 11):
        return (op << 20) | (pin << 17) | (unused_bits & 0x1FFFF)
    if op == 10:
        return (op << 20) | unused_bits
    return (op << 20) | rng.randrange(0x100000)


class StimBuilder:
    def __init__(self, rng):
        self.rng = rng
        self.vecs = []
        self.req = 0

    def push(self, rst_n, h_data, pad_in=None, toggle=False):
        if pad_in is None:
            pad_in = self.rng.randrange(256)
        if toggle:
            self.req ^= 1
        self.vecs.append((rst_n, self.req, h_data & 0xF, pad_in & 0xFF))

    def wait_clks(self, n, h_data=0, pad_fn=None):
        for _ in range(n):
            p = pad_fn() if pad_fn else self.rng.randrange(256)
            self.push(1, h_data, p, toggle=False)

    def send(self, nib, pad_fn=None, gap=None):
        # Present nibble before toggling request, hold long enough for 2-FF sync + ACK.
        p = pad_fn() if pad_fn else self.rng.randrange(256)
        self.push(1, nib, p, toggle=False)
        self.push(1, nib, p, toggle=True)
        hold = self.rng.randint(3, 5) if gap is None else gap
        self.wait_clks(hold, h_data=nib, pad_fn=pad_fn)

    def reset(self, n=4):
        self.req = 0
        for _ in range(n):
            self.push(0, 0, self.rng.randrange(256), toggle=False)
        self.wait_clks(2, h_data=0)


def generate_stream(seed, trials=12, watchdog=48):
    rng = random.Random(seed)
    sb = StimBuilder(rng)
    sb.reset(5)

    # Directed edge-case preamble ensures every opcode, status, and race is covered.
    directed_programs = [
        # Status 1 (HALT 0), 3 (OD drive), 8 (HALT 1), 5 (bad op C/D/E/F), 5 (wait 0), 2 (wait timeout)
        (0x00, [0x100505, 0x200000, 0x200001, 0x200002, 0x500002, 0x400000, 0x600005, 0x800008, 0x000000], 3),
        (0x01, [0x100101, 0x000000], 3),
        (0x00, [0x000001], 3),
        (0x00, [0xC00000], 3),
        (0x00, [0xD00000], 3),
        (0x00, [0xE00000], 3),
        (0x00, [0xF00000], 3),
        (0x00, [0x300000], 3),
        (0x00, [0x310002, 0x000000], 3),
        # Streaming opcodes in legacy RUN -> status 5
        (0x00, [0x900000], 9),  # handled with run mode 3 below
        # Streaming: SHIFTOUT, PUBLISH, TOGGLE, OD rejection on SHIFTOUT and TOGGLE
        (0x02, [0x900000, 0xB00000, 0x400000, 0xA00000, 0x000000], 9),
        (0x01, [0xB00000], 9),
        (0x02, [0x920000], 9),
        # Watchdog expiry
        (0x00, [0x2000FF], 3),
        # Out-of-bounds jump -> status 5
        (0x00, [0x8000FE], 3),
        # Late command-6 frame on HALT (6 9 5)
        (0x00, [0x200002, 0x000000], 9),
    ]
    for idx, (od_mask, prog, mode) in enumerate(directed_programs):
        if idx == 9:
            mode = 3  # SHIFTOUT in legacy RUN -> status 5
        sb.send(0)
        sb.send(4)
        sb.send((od_mask >> 4) & 0xF)
        sb.send(od_mask & 0xF)
        for w in prog:
            sb.send(1)
            for s in (20, 16, 12, 8, 4, 0):
                sb.send((w >> s) & 0xF)
        sb.send(2)
        if idx == 0:
            # Exercise cmd 8 readback + overrun -> status 6
            for _ in range(len(prog) * 3 + 1):
                sb.send(8)
            sb.send(7)  # POP with empty RX while idle -> status 6
            sb.send(0xE)  # invalid command -> status 6
            sb.send(5)  # STOP while idle -> status 7
            sb.send(6); sb.send(3); sb.send(9)  # rejected cmd 6 discards 3 and 9
        if idx == 15:
            sb.send(9)
            # Send 6 9 5 right as DELAY 2, HALT terminates
            sb.send(6, gap=2)
            sb.send(9, gap=2)
            sb.send(5, gap=2)
            sb.wait_clks(10)
            continue
        sb.send(mode, pad_fn=lambda: 0 if idx == 8 else rng.randrange(256))
        if idx == 10:
            # Supply a TX byte (0x80 so bit 7 = 1), wait for PUBLISH, POP, drain
            sb.send(6); sb.send(0x8); sb.send(0x0)
            sb.wait_clks(16)
            sb.send(7)
            sb.wait_clks(10)
        elif idx == 12:
            sb.send(6); sb.send(0xF); sb.send(0x0)  # bit 7 = 1 on OD lane 1 -> status 3
            sb.wait_clks(12)
        elif idx == 13:
            sb.wait_clks(watchdog + 12)
        else:
            sb.wait_clks(18)

    # Seeded random trials covering every opcode, host corner case, and watchdog refresh.
    for _ in range(trials):
        if rng.random() < 0.15:
            sb.reset(rng.randint(1, 4))
        depth = rng.randint(1, 18)
        prog = [random_word(rng, depth) for _ in range(depth)]
        od_mask = rng.choices([0, rng.randrange(256)], weights=[2, 3])[0]
        sb.send(0)
        sb.send(4)
        sb.send((od_mask >> 4) & 0xF)
        sb.send(od_mask & 0xF)
        for w in prog:
            sb.send(1)
            for s in (20, 16, 12, 8, 4, 0):
                sb.send((w >> s) & 0xF)
        # Occasionally try illegal extra APPEND, empty/redundant cmd, or OD mutation after COMMIT.
        if rng.random() < 0.25:
            sb.send(0xA + rng.randrange(6))
        sb.send(2)
        if rng.random() < 0.35:
            for _ in range(rng.randint(1, depth * 3 + 2)):
                sb.send(8)
        if rng.random() < 0.2:
            new_od = rng.randrange(256)
            sb.send(4); sb.send((new_od >> 4) & 0xF); sb.send(new_od & 0xF)

        mode = rng.choices([3, 9], weights=[1, 2])[0]
        sb.send(mode)
        budget_steps = rng.randint(15, watchdog + 20)
        elapsed = 0
        while elapsed < budget_steps:
            action = rng.choices(
                ["idle", "tx", "pop", "stop", "bad_cmd", "short_tx"],
                weights=[5, 3, 3, 1, 2, 1],
            )[0]
            if action == "idle":
                k = rng.randint(1, 8)
                sb.wait_clks(k)
                elapsed += k
            elif action == "tx":
                b = rng.randrange(256)
                sb.send(6); sb.send((b >> 4) & 0xF); sb.send(b & 0xF)
                elapsed += 18
            elif action == "pop":
                sb.send(7)
                elapsed += 6
            elif action == "stop":
                sb.send(5)
                elapsed += 6
            elif action == "bad_cmd":
                cmd = rng.choice([0, 1, 2, 3, 4, 8, 9, 10, 11, 12, 13, 14, 15])
                sb.send(cmd)
                elapsed += 6
            elif action == "short_tx":
                # Emit complete 3-nibble frame with random early gap to stress tx_tail timing.
                sb.send(6, gap=rng.randint(1, 4))
                sb.send(rng.randrange(16), gap=rng.randint(1, 4))
                sb.send(rng.randrange(16), gap=rng.randint(1, 4))
                elapsed += 12

    return sb.vecs


def run_rtl(directory, vecs, watchdog):
    (directory / "stim.hex").write_text(
        "".join(f"{(rst_n << 13) | (req << 12) | (hd << 8) | p:04x}\n" for rst_n, req, hd, p in vecs),
        encoding="ascii",
    )
    iv = [os.environ.get("IVERILOG", "iverilog")]
    vv = [os.environ.get("VVP", "vvp")]
    if base := os.environ.get("IVL_BASE"):
        iv.extend(["-B", base])
        vv.extend(["-M", base])
    subprocess.run(
        [*iv, "-g2012", "-s", "tb_diff", f"-Ptb_diff.CYCLES={len(vecs)}",
         f"-Ptb_diff.WATCHDOG={watchdog}", "-o", "diff.vvp", str(BENCH), str(CORE)],
        cwd=directory, check=True,
    )
    subprocess.run([*vv, "diff.vvp"], cwd=directory, check=True, timeout=120)
    return [int(line, 16) for line in (directory / "rtl_out.hex").read_text().splitlines()]


def diff_seed(seed, trials=12, watchdog=48, fault=None, directory=None):
    vecs = generate_stream(seed, trials=trials, watchdog=watchdog)
    model = EdgeWeaveModel(watchdog=watchdog, fault=fault)
    if directory is None:
        with TemporaryDirectory(prefix="ew-diff-") as tmp:
            rtl = run_rtl(Path(tmp), vecs, watchdog)
    else:
        rtl = run_rtl(directory, vecs, watchdog)

    for cycle, (inp, rtl_val) in enumerate(zip(vecs, rtl)):
        rst_n, h_req, h_data, pad_in = inp
        exp = model.step(rst_n=rst_n, h_data=h_data, h_req=h_req, pad_in=pad_in)
        got = unpack(rtl_val)
        if exp != got:
            diffs = [
                f"{name}: model={getattr(exp, name)} rtl={getattr(got, name)}"
                for name in ("h_ack", "busy", "status", "pad_out", "pad_oe", "samples")
                if getattr(exp, name) != getattr(got, name)
            ]
            raise AssertionError(
                f"MISMATCH seed={seed} cycle={cycle} input={inp} "
                + ", ".join(diffs)
                + f"\nReproduce: python3 -B diff_test.py --seed {seed} --trials {trials} --watchdog {watchdog}"
                + (f" --fault {fault}" if fault else "")
            )
    return len(vecs), model


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--seeds", type=int, default=5, help="number of consecutive seeds starting at --seed")
    p.add_argument("--trials", type=int, default=15)
    p.add_argument("--watchdog", type=int, default=48)
    p.add_argument("--fault", choices=["drop_tx_guard", "drop_od_guard"])
    p.add_argument("--inject-fault", action="store_true",
                   help="negative control: require injected model bugs to be caught")
    args = p.parse_args()

    total_cycles = 0
    ops = {}
    statuses = {}
    with TemporaryDirectory(prefix="ew-diff-") as tmp:
        d = Path(tmp)
        for s in range(args.seed, args.seed + args.seeds):
            cycles, model = diff_seed(s, trials=args.trials, watchdog=args.watchdog,
                                      fault=args.fault, directory=d)
            total_cycles += cycles
            for k, v in model.opcode_counts.items():
                ops[k] = ops.get(k, 0) + v
            for k, v in model.status_counts.items():
                statuses[k] = statuses.get(k, 0) + v

    print(f"PASS {args.seeds} seed(s) ({args.seed}..{args.seed + args.seeds - 1}), {total_cycles} cycles matched RTL exactly")
    print("Opcodes covered:", {f"0x{k:x}": ops.get(k, 0) for k in range(16)})
    print("Statuses covered:", {k: statuses.get(k, 0) for k in range(9)})
    missing_ops = [f"0x{k:x}" for k in range(16) if ops.get(k, 0) == 0]
    missing_st = [k for k in range(9) if statuses.get(k, 0) == 0]
    if missing_ops or missing_st:
        raise SystemExit(f"Incomplete coverage: ops={missing_ops} statuses={missing_st}")

    if args.inject_fault:
        for fault_name in ("drop_od_guard", "drop_tx_guard"):
            try:
                diff_seed(args.seed, trials=args.trials, watchdog=args.watchdog, fault=fault_name)
            except AssertionError as exc:
                print(f"PASS negative control caught {fault_name}: {str(exc).splitlines()[0]}")
            else:
                raise SystemExit(f"Injected fault {fault_name} escaped detection")


if __name__ == "__main__":
    main()
