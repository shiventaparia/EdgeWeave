"""Overlay an official, clean Tiny Tapeout IHP template checkout, locally only."""
from pathlib import Path
import argparse
from shutil import copy
root=Path(__file__).resolve().parent.parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("template",type=Path)
parser.add_argument("--private-ci",action="store_true",
                    help="disable Pages and automatic workflow runs in the local template")
args=parser.parse_args()
target=args.template.resolve()
f=target/"info.yaml"
s=f.read_text()
for a,b in {'title:        ""':'title:        "EdgeWeave V3"',
            'author:       ""':'author:       "Shiven Taparia"',
            'description:  ""':'description:  "Eight-lane programmable protocol emulator with streaming TX, RX and program readback"',
            'clock_hz:     0':'clock_hz:     12000000',
            'tiles: "1x1"':'tiles: "8x4"',
            '"tt_um_example"':'"tt_um_edgeweave"',
            '- "project.v"':'- "edgeweave.v"\n    - "tt_um_edgeweave.v"'}.items():
    if a not in s: raise SystemExit(f"unexpected template; absent: {a}")
    s=s.replace(a,b,1)
for key, names in {'ui':['host_nibble0','host_nibble1','host_nibble2','host_nibble3','host_request','sample_nibble_select','status_sample_select',''],
                   'uo':['status_or_sample0','status_or_sample1','status_or_sample2','status_or_sample3','busy','host_ack','rx_valid','tx_ready'],
                   'uio':[f'lane{i}' for i in range(8)]}.items():
    for i,value in enumerate(names):
        s=s.replace(f'{key}[{i}]: ""',f'{key}[{i}]: "{value}"',1)
f.write_text(s)
for p in (root/"rtl").glob("*.v"): copy(p,target/"src"/p.name)
core = target / "src/edgeweave.v"
core.write_text(chr(96) + "define EDGEWEAVE_IHP\n" + core.read_text())
# Latch borrowing reports zero setup slack at the D pin. Repair only
# negative slack, without changing hold repair or final corner checks.
# Spread the smaller latch array. Close timing at the advertised 12 MHz.
config = target / "src/config.json"
settings = config.read_text()
for old, new in [('"PL_TARGET_DENSITY_PCT": 60', '"PL_TARGET_DENSITY_PCT": 42'),
                 ('"CLOCK_PERIOD": 20', '"CLOCK_PERIOD": 83.33,\n'
                  '  "PL_RESIZER_SETUP_SLACK_MARGIN": 0.0,\n'
                  '  "GRT_RESIZER_SETUP_SLACK_MARGIN": 0.0'),
                 ('"GRT_ALLOW_CONGESTION": 1', '"GRT_ALLOW_CONGESTION": 0,\n'
                  '  "CTS_APPLY_NDR": "root_only",\n'
                  # Match the library fanout limit during electrical repair.
                  '  "MAX_FANOUT_CONSTRAINT": 8,\n'
                  # Check and resize the remaining long control paths using global RC.
                  '  "RUN_POST_GRT_DESIGN_REPAIR": true,\n'
                  # All 24 violating nets in build 14 crossed the 300 um span screen.
                  '  "GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH": 300,\n'
                  # Reserve local escape tracks for detailed routing on M2/M3.
                  '  "GRT_LAYER_ADJUSTMENTS": [0.30, 0.40, 0.30, 0.20]')]:
    if settings.count(old) != 1:
        raise SystemExit("unexpected template configuration: " + old)
    settings = settings.replace(old, new)
import json
from placement import locations, place_reset_ties, place_controls
cfg = json.loads(settings)
cells = place_controls(place_reset_ties(locations()))
assert len(cells) == 11900
# Preserve the exact numeric representation and key order of the routed overlay.
placements = {n: {"location": list(map(float, c["location"])), "orientation": c["orientation"]}
              for n, c in sorted(cells.items())}
keys = list(cfg)
keys.insert(keys.index("PL_TARGET_DENSITY_PCT"), "MANUAL_GLOBAL_PLACEMENTS")
cfg["MANUAL_GLOBAL_PLACEMENTS"] = placements
config.write_text(json.dumps({k: cfg[k] for k in keys}, indent=2) + "\n")
for p in [target/"test"/"tb.v",target/"test"/"Makefile"]:
    t=p.read_text().replace("tt_um_example user_project","tt_um_edgeweave user_project")
    p.write_text(t.replace("PROJECT_SOURCES = project.v","PROJECT_SOURCES = edgeweave.v tt_um_edgeweave.v"))
# Portable RTL smoke tests use the behavioral memory. Synthesis keeps src/.
mk=target/"test"/"Makefile"
mk.write_text(mk.read_text().replace("SRC_DIR = $(PWD)/../src","SRC_DIR = $(PWD)/../rtl"))
copy(root/"asic"/"test.py",target/"test"/"test.py")
# The concise datasheet is maintained independently of the repository ISA guide.
datasheet = root / "docs/info.md"
sections = [s for s in datasheet.read_text(encoding="utf-8").splitlines() if s.startswith("## ")]
if sections != ["## How it works", "## How to test", "## External hardware"]:
    raise SystemExit("Unexpected Tiny Tapeout datasheet sections")
copy(datasheet, target / "docs/info.md")

if args.private_ci:
    workflows=target/".github"/"workflows"
    gds=workflows/"gds.yaml"
    original=gds.read_text()
    prefix, separator, _=original.partition("\n  viewer:\n")
    if not separator or "  push:\n" not in prefix:
        raise SystemExit("unexpected workflow; inspect before using --private-ci")
    gds.write_text(prefix.replace("  push:\n", "", 1)+"\n")
    for stem in ("test","docs","fpga"):
        path=workflows/(stem+".yaml")
        workflow=path.read_text()
        first, token, rest=workflow.partition("\njobs:")
        if not token or "\non:" not in first:
            raise SystemExit(f"unexpected workflow {path}")
        path.write_text(first.split("\non:",1)[0]+"\non: [workflow_dispatch]"+token+rest)
