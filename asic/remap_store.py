"""Derive physical seeds from this run's OpenROAD.RepairDesignPostGPL DEF.

Use the named memory grid and the bounded wire-length search from the V2
planner. Recompute tie connections, gate names and buffer groups per netlist.
"""
import argparse
import bisect
import json
from pathlib import Path
from collections import Counter, defaultdict
from decimal import Decimal as D
import re

from placement import locations


XS = [D(32 + 428 * b + 16 * i) for b in range(4) for i in range(24)]
YS = [14 + 174 * b + i * D("3.78") for b in range(4)
      for i in (0, 2, 6, 8, 9, 10, 12, 16, 26, 28, 29, 30, 32, 36, 38, 39, 40, 41, 42, 43)]


def region(x, y):
    return XS.index(x) // 4, YS.index(y) // 5


def compact(groups, plan, occupied, position):
    """Shorten long saturated byte-wide enable nets to limit antenna exposure."""
    counts = Counter(region(*point) for point in plan.values())
    for driver, sinks in sorted(groups):
        group = [*sinks[:4], driver, *sinks[4:]]
        points = [position[n] for n in group]
        if sum(max(a) - min(a) for a in zip(*points)) <= 300 or set(group) & plan.keys():
            continue
        x, y = [sum(a) / 9 for a in zip(*points)]
        centers = sorted((abs(u-x) + abs(v-y), i, j)
                         for i, u in enumerate(XS[1:-1], 1) if abs(u-x) < 96
                         for j, v in enumerate(YS[1:-1], 1) if abs(v-y) < 96)
        for _, i, j in centers:
            sites = [(XS[i-1+k % 3], YS[j-1+k // 3]) for k in range(9)]
            added = Counter(region(*p) for p in sites)
            if occupied.intersection(sites) or any(counts[r]+v > 8 for r, v in added.items()):
                continue
            counts.update(added)
            plan.update(zip(group, sites))
            occupied.update(sites)
            print("Localized eight-load buffer", driver, "at", XS[i], YS[j])
            break


def search(near, allowed, position, occupied):
    plan = {}
    bins = Counter()
    for iteration in range(6):
        for n in sorted(allowed, reverse=bool(iteration % 2)):
            boxes = [list(zip(*(position[q] for q in net if q != n))) for net in near[n]]
            ranges = [[(min(b[d]), max(b[d])) for b in boxes] for d in (0, 1)]

            def cost(axis, t):
                return sum(max(lo-t, 0, t-hi) for lo, hi in ranges[axis])

            def best(axis, grid):
                edges = sorted(k for pair in ranges[axis] for k in pair)
                center = (edges[len(boxes)-1] + edges[len(boxes)]) / 2
                mid = bisect.bisect_left(grid, center)
                return sorted((cost(axis, t), abs(t-center), t)
                              for t in grid[max(0, mid-6):mid+6])[:7]

            x, y = position[n]
            original = cost(0, x) + D("0.7") * cost(1, y)
            options = [(cx + D("0.7") * cy, dx+dy, u, v)
                       for cx, dx, u in best(0, XS) for cy, dy, v in best(1, YS)
                       if (u, v) not in occupied and bins[region(u, v)] < 8]
            if not options:
                continue
            score, _, u, v = min(options)
            if original-score < (12 if n in plan else 55):
                continue
            if n in plan:
                occupied.remove(plan[n])
                bins[region(*plan[n])] -= 1
            bins[region(u, v)] += 1
            plan[n] = position[n] = u, v
            occupied.add((u, v))
    return plan


def derive(snapshot):
    data = snapshot.read_text().replace(chr(92), "")
    units = D(re.search(r"UNITS DISTANCE MICRONS (\d+)", data)[1])
    section = data.split("COMPONENTS ")[1].split("END COMPONENTS")[0]
    records = re.findall(r"- (\S+) (\S+)[^;]*?\+ (?:PLACED|FIXED) \( (\d+) (\d+) \)", section)
    cells = {n: kind for n, kind, _, _ in records}
    position = {n: (D(x)/units, D(y)/units) for n, _, x, y in records}
    fixed = {n: tuple(D(str(a)) for a in spec["location"]) for n, spec in locations().items()}
    assert fixed.keys() <= cells.keys(), sorted(fixed.keys() - cells.keys())[:10]
    ties, delays, excluded = {}, set(), set()
    near = defaultdict(list)
    groups = []
    for net in data.split("\nNETS ")[-1].split("END NETS")[0].split("\n    - ")[1:]:
        pins = re.findall(r"\( (\S+) (\S+) \)", net.split("+")[0])
        for n, pin in pins:
            if pin == "RESET_B" and n.endswith(".data_i"):
                tie, = [t for t, _ in pins if t != n]
                assert cells[tie] == "sg13cmos5l_tiehi" and n not in ties
                ties[n] = tie
            if pin == "X" and n.endswith(".feedback_i"):
                assert cells[n] == "sg13cmos5l_dlygate4sd3_1"
                assert (n.removesuffix("feedback_i") + "load_i", "A0") in pins
                delays.add(n)
        nodes = sorted({n for n, _ in pins if n in cells})
        if any(pin in ("CLK", "GCLK") or (pin == "GATE" and ".bit_i" in n) or n == "PIN"
               for n, pin in pins):
            excluded.update(nodes)
        if len(nodes) >= 2:
            for n in nodes:
                near[n].append(nodes)
        if len(nodes) == len(pins) == 9:
            sources = [n for n, p in pins if p == "X" and cells[n] == "sg13cmos5l_buf_1"]
            sinks = sorted(n for n, p in pins if p == "B1" and cells[n] == "sg13cmos5l_a21oi_1")
            if len(sources) == 1 and len(sinks) == 8:
                groups.append((sources[0], sinks))

    assert delays == {n for n in fixed if n.endswith(".feedback_i")} and len(delays) == 384
    assert ties.keys() == {n for n in fixed if n.endswith(".data_i")}
    assert len(set(ties.values())) == 384
    for reg, tie in sorted(ties.items()):
        x, y = fixed[reg]
        fixed[tie] = (x, y + D("11.34"))
    assert len(set(fixed.values())) == len(fixed) == 11716
    position.update(fixed)
    occupied = set(fixed.values())
    valid = {n for n, kind in cells.items() if n not in excluded and n not in fixed
             and re.fullmatch("[A-Za-z0-9_]+", n) and len(near[n]) >= 2
             and re.search(r"_(buf|mux|and|or|nand|nor|a[0-9]|o[0-9]|inv|xor|xnor)", kind)
             and not re.search("hold|clk|delay", n, re.I)}
    roots = {n for n in valid if any(".lanes[" in q or ".gate_i" in q
                                    for net in near[n] for q in net)}
    allowed = roots | {q for n in roots for net in near[n] for q in net if q in valid}
    plan = search(near, allowed, position, occupied)
    compact([(d, s) for d, s in groups if d in valid and set(s) <= valid], plan, occupied, position)
    assert plan and plan.keys() <= valid
    assert max(Counter(region(*p) for p in plan.values()).values()) <= 8
    seeds = {**fixed, **plan}
    assert len(seeds) == len(set(seeds.values())) == len(occupied)
    assert all(3 < x < 1705 and 4 < y < 702 for x, y in seeds.values())
    print("Verified 384 feedback delays and 384 ties,", len(plan), "controls,", len(seeds), "sites")
    return {n: {"location": [float(x), float(y)], "orientation": "N"}
            for n, (x, y) in sorted(seeds.items())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="OpenROAD.RepairDesignPostGPL DEF")
    parser.add_argument("--check", action="store_true", help="compare with all checked-in positions")
    parser.add_argument("--src", type=Path, default=Path(__file__).resolve().parents[1] / "src")
    args = parser.parse_args()
    plan = derive(args.snapshot)
    if args.check:
        config = json.loads((args.src / "config.json").read_text())
        expected = config["MANUAL_GLOBAL_PLACEMENTS"]
        changed = sorted(n for n in plan.keys() | expected.keys() if plan.get(n) != expected.get(n))
        if changed:
            raise SystemExit(f"V3 placement drift at {len(changed)} sites, including {changed[:8]}")
        merged = args.src / "config_merged.json"
        if merged.exists():
            cfg = json.loads(merged.read_text())
            if (cfg["DESIGN_NAME"] != "tt_um_edgeweave" or
                    cfg["VERILOG_FILES"] != ["dir::edgeweave.v", "dir::tt_um_edgeweave.v"] or
                    cfg["CLOCK_PERIOD"] != 83.33 or cfg["MAX_FANOUT_CONSTRAINT"] != 8 or
                    cfg["MANUAL_GLOBAL_PLACEMENTS"] != expected):
                raise SystemExit("Tiny Tapeout configuration diverged from the verified design")
        print("PASS V3 placement regeneration", len(expected))
    else:
        for n, cell in plan.items():
            if not n.startswith("core."):
                x, y = (D(str(c)) for c in cell["location"])
                print("seed", n, XS.index(x), YS.index(y))


if __name__ == "__main__":
    main()
