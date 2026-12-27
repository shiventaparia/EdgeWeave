"""Seed a 4 by 4 register file inside the 1724.16 by 710.64 um TT IHP tile."""
def locations():
    cells = {}

    def place(name, x, y):
        assert 3 < x < 1705 and 4 < y < 702 and "core." + name not in cells
        cells["core." + name] = {"location": [round(x, 3), round(y, 3)],
                                 "orientation": "N"}

    for bank in range(16):
        left = 12 + 428 * (bank % 4)
        bottom = 14 + 174 * (bank // 4)
        for row in range(16):
            name = f"words[{bank*16+row}]"
            y = bottom + (row//4 * 10 + 2*(row%4) + 1) * 3.78
            place(name + ".gate_i", left, y)
            for lane in range(24):
                place(f"{name}.bits[{lane}].bit_i", left + 20 + lane*16, y)
        for lane in range(24):
            name = f"banks[{bank}].lanes[{lane}]"
            x = left + 20 + lane*16
            # Leave the address and enable drivers in row 16 undisturbed.
            r = 16 if lane % 6 in (0, 4, 5) else 10
            place(name + ".feedback_i", x, bottom+r*3.78)
            # Offset the bank 14 lane 2 input mux by half a lane so its
            # A1 connection can use a different M2 access track (52073616844).
            dx = 8 if (bank, lane) == (14, 2) else 0
            place(name + ".load_i", x + dx, bottom + 18*3.78)
            place(name + ".data_i", x, bottom + 19*3.78)
            for group in range(4):
                place(f"{name}.groups[{group}].pick_i", x, bottom + (group*10+4)*3.78)
            place(name + ".read_i", x, bottom + 20*3.78)
            for half, r in enumerate((8,30)):
                place(f"{name}.halves[{half}].drive_i", x, bottom+r*3.78)
        for sel in range(4):
            place(f"banks[{bank}].roots[{sel}].pc_i", left+20+(10+sel)*16, bottom+28*3.78)
        for k in range(4):
            prefix = f"banks[{bank}].slices[{k}]"
            x = left + 20 + 96*k
            place(prefix+".enable_i", x+48, bottom+16*3.78)
            for sel in range(4):
                place(f"{prefix}.addr_i[{sel}].pc_i", x+(1+sel)*16, bottom+12*3.78)
            for g in range(4):
                for sel in range(2):
                    place(f"{prefix}.rows[{g}].addr_i[{sel}].pc_i", x+(1+sel)*16, bottom+(6+10*g)*3.78)
        if bank//4 == 1:
            for i in range(24):
                place(f"columns[{bank%4}].inputs_i[{i}].bus_i", left+20+i*16, bottom+42*3.78)
            for sel in range(4):
                place(f"columns[{bank%4}].addr_i[{sel}].pc_i", left+20+(10+sel)*16, bottom+43*3.78)
    # Half-width trunk segments meet near column boundaries.
    for i in range(28):
        y = 340 + 3.78*(i//7)
        x = 404 + 8*(i%7)
        place(f"trunks[{i}].root_i", x+428, y)
        for half in range(2):
            place(f"trunks[{i}].regions[{half}].branch_i", x+856*half, y)
    assert len(cells) == len({tuple(c["location"]) for c in cells.values()}) == 11332
    return cells


def place_reset_ties(cells):
    """Pair the post-GPL tie-high cells with the staging registers they serve."""
    # Repair precedes manual placement. This numbering is specific to the
    # pinned synthesis and repair flow. Verify against its DEF after changes.
    # See the V2 post-GPL audit in GitHub Actions run 51929380308.
    regs = sorted(n for n in cells if n.endswith(".data_i"))
    assert len(regs) == 384
    for index, reg in enumerate(regs, start=233):
        x, y = cells[reg]["location"]
        # Row 22 is free between the first two words of group two.
        name = f"{reg}_{index}"
        assert name not in cells
        cells[name] = {"location": [x, round(y + 3 * 3.78, 3)], "orientation": "N"}
    assert len(cells) == len({tuple(c["location"]) for c in cells.values()}) == 11716
    return cells


def place_controls(cells):
    """Place the control and buffer subset selected by remap_store.py."""
    import csv
    from collections import Counter
    from pathlib import Path

    # Grid includes tree rows. The search excludes occupied sites.
    free_rows = (0, 2, 6, 8, 9, 10, 12, 16, 26, 28, 29, 30, 32, 36, 38, 39, 40, 41, 42, 43)
    bins = Counter()
    assert len(cells) == 11716
    with Path(__file__).with_name("control_placement.csv").open(encoding="ascii", newline="") as f:
        for item in csv.DictReader(f):
            name = item["instance"]
            col, row = int(item["column"]), int(item["row"])
            assert name not in cells and 0 <= col < 96 and 0 <= row < 80
            bins[col // 4, row // 5] += 1
            x = 32 + 428 * (col // 24) + 16 * (col % 24)
            y = 14 + 174 * (row // 20) + 3.78 * free_rows[row % 20]
            assert 3 < x < 1705 and 4 < y < 702
            cells[name] = {"location": [x, round(y, 3)], "orientation": "N"}
    assert max(bins.values()) <= 8
    assert len(cells) == len({tuple(c["location"]) for c in cells.values()}) == 11893
    return cells
