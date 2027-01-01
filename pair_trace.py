"""Audit and plot the delayed 0x19 read using only externally observed pins."""
from itertools import groupby

HEADER = "cycles,scl,sda,controller_scl_oe,controller_sda_oe,target_scl_oe,target_sda_oe,tx_ready,rx_valid"
LENGTH = 5114


def compress(rows):
    lines = [HEADER]
    for value, group in groupby(rows):
        lines.append(f"{sum(1 for _ in group)}," + ",".join(value))
    return "\n".join(lines) + "\n"


def expand(text):
    lines = text.splitlines()
    if not lines or lines[0] != HEADER:
        raise ValueError("expected the EdgeWeave I2C pin trace header")
    rows = []
    for line in lines[1:]:
        count, *signals = line.split(",")
        if len(signals) != 8 or not all(s in ("0", "1") for s in signals):
            raise ValueError("invalid signal")
        if not 0 < int(count) <= LENGTH - len(rows):
            raise ValueError("invalid run length")
        rows.extend(["".join(signals)] * int(count))
    return rows


def audit(rows):
    """Check the complete capture, including who drives each data and ACK bit."""
    if len(rows) != LENGTH or rows[0] != "11000000" or rows[-1] != "11000000":
        raise ValueError("unexpected length or idle state")
    starts, stops, rises, stretch = [], [], [], []
    for i, row in enumerate(rows):
        if len(row) != 8 or set(row) - {"0", "1"}:
            raise ValueError(f"unknown signal at sample {i}")
        scl, sda, cclk, cdata, tclk, tdata, _, _ = map(int, row)
        if scl != 1 - (cclk | tclk) or sda != 1 - (cdata | tdata):
            raise ValueError(f"open-drain mismatch at sample {i}")
        if tclk and not cclk:
            stretch.append(i)
        if i and rows[i-1][0] == "0" and scl:
            rises.append(i)
        if i and rows[i-1][0] == "1" and scl and row[1] != rows[i-1][1]:
            if tdata or rows[i-1][5] == "1":
                raise ValueError("target changed SDA during SCL high")
            (stops if sda else starts).append(i)
    if len(starts) != 2 or len(stops) != 1 or not starts[1] < stops[0]:
        raise ValueError("expected START, repeated START and STOP")
    for phase, (start, end) in enumerate(zip(starts, [starts[1], stops[0]])):
        # Two groups of nine pulses, then SCL rises to prepare Sr or STOP.
        pulses = [i for i in rises if start < i < end]
        if len(pulses) != 19 or len(rises) != 38:
            raise ValueError("incorrect clock count")
        for group in range(2):
            slot = 2 * phase + group
            indices = pulses[group*9:group*9+9]
            byte = int("".join(rows[i][1] for i in indices[:8]), 2)
            if byte != (0xa4, 0x19, 0xa5, 0x4c)[slot] or int(rows[indices[8]][1]) != (slot == 3):
                raise ValueError(f"unexpected byte or ACK in slot {slot}")
            # Neither endpoint may hide an incorrect drive behind the other.
            for bit, i in enumerate(indices):
                target_turn = (slot == 3) != (bit == 8)
                if rows[i][3 if target_turn else 5] != "0":
                    raise ValueError(f"wrong SDA owner at sample {i}")
    if not stretch or stretch != list(range(stretch[0], stretch[-1]+1)) \
            or stretch[-1]+1 != rises[28] or len(stretch) != 146:
        raise ValueError("expected 146 clocks of stretching before the first data bit")
    if [k for k, _ in groupby(r[6:] for r in rows)] != ["00", "10", "11", "10", "00", "10", "00"]:
        raise ValueError("unexpected host mailbox flags")
    return stretch[0], stretch[-1]+1


def waveform(rows):
    """SVG plot of the same samples that passed the bus ownership checks."""
    left, right = audit(rows)
    start, end = left-160, right+160

    def x(i):
        return round(235 + 780*(i-start)/(end-start), 2)

    def label(xpos, y, text, size=17, color="#c2d3e3", align="start", weight=400):
        svg.append(f'<text x="{xpos}" y="{y}" font-size="{size}" fill="{color}" '
                   f'text-anchor="{align}" font-weight="{weight}">{text}</text>')

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="426" viewBox="0 0 1060 426">',
           '<title>EdgeWeave V3 I2C clock stretch, simulated at the pins</title>',
           '<desc>The target holds SCL low for 146 clocks after the controller releases it.</desc>',
           '<rect width="1060" height="426" rx="14" fill="#0c1b2a"/>',
           '<g font-family="DejaVu Sans, sans-serif">']
    label(30, 44, "Who holds the clock low?", 26, "#f4f8fa", weight=700)
    label(1020, 43, "I²C   /   SIMULATED PINS", 16, "#91a9c1", "end", 700)
    svg.append(f'<rect x="{x(left)}" y="96" width="{x(right)-x(left):.2f}" height="246" fill="#3b3326"/>')
    label(x((left+right)//2), 81, f"{right-left} clocks  ·  {(right-left)/12:.2f} µs", 18,
          "#ffcc76", "middle", 700)
    for i in (left, right):
        svg.append(f'<path d="M{x(i)} 90V350" stroke="#edb45e" stroke-dasharray="4 4"/>')
        label(x(i), 371, str(i), 16, "#ffcc76", "middle")
    for lane, (name, column, color) in enumerate([
            ("Controller SCL", 2, "#76bcff"), ("Target SCL", 4, "#ffcc76"),
            ("Bus SCL", 0, "#50dec3"), ("Bus SDA", 1, "#c5adff")]):
        y = 110 + 62*lane
        label(30, y+20, name, 18, color, weight=700)
        svg.append(f'<path d="M235 {y}H1015M235 {y+30}H1015" stroke="#354355"/>')
        path = []
        for i in range(start, end):
            if i > start and rows[i][column] == rows[i-1][column]:
                continue
            low = rows[i][column] == ("1" if column >= 2 else "0")
            level = y + 30*low
            path.append(f"M235 {level}" if i == start else f"H{x(i)}V{level}")
        svg.append(f'<path d="{"".join(path)}H1015" stroke="{color}" fill="none" stroke-width="3"/>')
    label(30, 406, "In the top two traces, high means released and low means pulling down.", 16)
    label(1020, 406, "Sample index at 12 MHz", 16, "#91a9c1", "end")
    return "\n".join([*svg, "</g>", "</svg>", ""])
