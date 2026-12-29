"""Check EdgeWeave's 12 MHz post-route reports in an original GDS_logs ZIP.

Usage: python3 asic/check_routed.py GDS_logs.zip (or an extracted runs/wokwi directory)
This checks extracted timing, electrical limits and final physical error counts.
Tiny Tapeout precheck, gate simulation and the pin regression are separate.
"""
import argparse
import json
import math
from pathlib import Path
from zipfile import ZipFile


CORNERS = ("nom_fast_1p32V_m40C", "nom_typ_1p20V_25C", "nom_slow_1p08V_125C")
PHYSICAL = (
    "route__drc_errors", "magic__drc_error__count", "design__lvs_error__count",
    "design__critical_disconnected_pin__count", "route__antenna_violation__count",
    "antenna__violating__nets", "antenna__violating__pins",
)
SDC = (
    "create_clock -name clk -period 83.3300 [get_ports {clk}]",
    "set_clock_uncertainty 0.2500 clk",
    "set_max_fanout 8.0000 [current_design]",
)


def read_evidence(archive):
    """Read only the final metrics and signoff reports. Do not extract the ZIP."""
    root = "runs/wokwi/"
    with ZipFile(archive) as z:
        files = [name for name in z.namelist() if name.startswith(root)]
        if len(files) != len(set(files)):
            raise ValueError("Duplicate entries in GDS_logs")
        states = [f for f in files if f.endswith("-misc-reportmanufacturability/state_out.json")]
        if len(states) != 1:
            raise ValueError(f"Expected one final manufacturability state, found {len(states)}")
        metrics = json.loads(z.read(states[0]))["metrics"]
        reports = [f for f in files if "-openroad-stapostpnr/" in f and f.endswith("/checks.rpt")]
        if sorted(f.split("/")[-2] for f in reports) != sorted(CORNERS):
            raise ValueError("Missing or unexpected extracted corners")
        corners = {}
        for name in reports:
            folder, corner = name.rsplit("/", 1)[0], name.split("/")[-2]
            sdc = z.read(folder + "/resolved.sdc").decode()
            corners[corner] = (sdc, z.read(name).decode())
        return metrics, corners


def step_number(path):
    return int(path.name.split("-", 1)[0])


def read_directory(root):
    """Read an actions/download-artifact tree rooted at runs/wokwi."""
    steps = sorted(root.glob("[0-9]*-*"), key=step_number)
    states = [p / "state_out.json" for p in steps if p.name.endswith("-misc-reportmanufacturability")]
    if len(states) != 1:
        raise ValueError("Expected one final manufacturability state")
    metrics = json.loads(states[0].read_text())["metrics"]
    reports = [f for p in steps if p.name.endswith("-openroad-stapostpnr")
               for f in p.rglob("checks.rpt")]
    if sorted(f.parent.name for f in reports) != sorted(CORNERS):
        raise ValueError("Missing or unexpected extracted corners")
    corners = {f.parent.name: ((f.parent / "resolved.sdc").read_text(), f.read_text())
               for f in reports}
    return metrics, corners


def evaluate(metrics, corners):
    errors = []

    def check(key, *, nonnegative=False):
        value = metrics.get(key)
        if type(value) not in (int, float) or not math.isfinite(value):
            errors.append(f"{key} missing or invalid")
        elif value < 0 or (not nonnegative and value != 0):
            errors.append(f"{key} = {value}")
        return value

    for key in PHYSICAL:
        check(key)
    # Keep the aggregate checks from the electrical audit too. A corrupt
    # summary must not hide behind otherwise valid per-corner reports.
    for mode in ("setup", "hold"):
        check(f"timing__{mode}__ws", nonnegative=True)
        check(f"timing__{mode}__tns")
    if set(corners) != set(CORNERS):
        errors.append("Missing or unexpected extracted corners")
    for corner in CORNERS:
        if corner not in corners:
            continue
        sdc, report = corners[corner]
        commands = {line.split()[0] for line in SDC}
        constraints = [line for line in sdc.splitlines()
                       if line.strip() and line.split()[0] in commands]
        if sorted(constraints) != sorted(SDC):
            errors.append(f"{corner} has unexpected clock or fanout constraints")
        if not report.strip() or "VIOLATED" in report:
            errors.append(f"{corner} checks.rpt is empty or contains violations")
        suffix = "__corner:" + corner
        ws = {}
        for mode in ("setup", "hold"):
            ws[mode] = check(f"timing__{mode}__ws" + suffix, nonnegative=True)
            check(f"timing__{mode}__tns" + suffix)
        counts = {kind: check("design__max_" + kind + "_violation__count" + suffix)
                  for kind in ("fanout", "cap", "slew")}
        print(corner, "slack (ns)", ws, "violations", counts)
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    reader = read_directory if args.archive.is_dir() else read_evidence
    errors = evaluate(*reader(args.archive))
    if errors:
        raise SystemExit("FAIL\n" + "\n".join(errors))
    print("PASS routed report checks")


if __name__ == "__main__":
    main()
