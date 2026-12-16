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
            place(name + ".load_i", x, bottom + 18*3.78)
            place(name + ".data_i", x, bottom + 19*3.78)
            for group in range(4):
                place(f"{name}.groups[{group}].pick_i", x, bottom + (group*10+4)*3.78)
            place(name + ".read_i", x, bottom + 20*3.78)
    assert len(cells) == 9088
    return cells


def place_reset_ties(cells):
    """Pair the post-GPL tie-high cells with the staging registers they serve."""
    # Repair precedes manual placement. This numbering is specific to the
    # pinned synthesis and repair flow. Verify against its DEF after changes.
    # See the pre-seed audit in GitHub Actions run 49706268072.
    regs = sorted(n for n in cells if n.endswith(".data_i"))
    assert len(regs) == 384
    for index, reg in enumerate(regs, start=1131):
        x, y = cells[reg]["location"]
        # Row 22 is free between the first two words of group two.
        name = f"{reg}_{index}"
        assert name not in cells
        cells[name] = {"location": [x, round(y + 3 * 3.78, 3)], "orientation": "N"}
    assert len(cells) == len({tuple(c["location"]) for c in cells.values()}) == 9472
    return cells


def place_controls(cells):
    """Place the control and buffer subset selected by inspect-ihp.yml."""
    import csv
    from collections import Counter
    from pathlib import Path

    # These spaces are outside the seeded latch, staging and selector rows.
    free_rows = (0, 2, 6, 8, 9, 10, 12, 16, 26, 28, 29, 30, 32, 36, 38, 39, 40, 41, 42, 43)
    bins = Counter()
    assert len(cells) == 9472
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
    assert len(cells) == len({tuple(c["location"]) for c in cells.values()}) == 10349
    return cells
