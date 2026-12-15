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
