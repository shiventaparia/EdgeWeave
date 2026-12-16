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
    assert len(cells) == len({tuple(c["location"]) for c in cells.values()}) == 10864
    return cells
