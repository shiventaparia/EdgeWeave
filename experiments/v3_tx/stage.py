"""Build a V3 Tiny Tapeout overlay only in a disposable checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from check import HERE

ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "asic"))
from placement import locations
from plan import derive

CORE_SHA = "6953766e1b1a8bbbdcda6167a3ac0b7dc036e122ccdd7f7b7da12276e7749cc9"


def generated():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "core.v"
        subprocess.run([sys.executable, "-B", HERE / "check.py", "--emit", output], check=True)
        data = output.read_bytes()
    if hashlib.sha256(data).hexdigest() != CORE_SHA:
        raise ValueError("unreviewed V3 core")
    return b"`define EDGEWEAVE_IHP\n" + data


def prepare(target, seeds):
    core = target / "src/edgeweave.v"
    config = target / "src/config.json"
    if core.read_text() != "`define EDGEWEAVE_IHP\n" + (ROOT / "rtl/edgeweave.v").read_text():
        raise ValueError("expected pristine template overlay")
    candidate = generated()
    cfg = json.loads(config.read_text())
    cfg["MANUAL_GLOBAL_PLACEMENTS"] = seeds
    info = target / "info.yaml"
    docs = target / "docs/info.md"
    title = 'title:        "EdgeWeave"'
    if title not in info.read_text() or "EdgeWeave V2" not in docs.read_text():
        raise ValueError("unexpected V2 documentation")
    info.write_text(info.read_text().replace(title, 'title:        "EdgeWeave V3"', 1))
    docs.write_text(docs.read_text().replace("EdgeWeave V2", "EdgeWeave V3").replace(
        "Check status separately.", "Check status separately. Command 6 always owns the next "
        "two transfers. Send the high then low nibble even if the command is rejected or "
        "execution ends. If framing becomes uncertain, reset and reload."))
    core.write_bytes(candidate)
    config.write_text(json.dumps(cfg, indent=2) + "\n")
    print("V3 IHP core", hashlib.sha256(candidate).hexdigest(), "seeds", len(seeds))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--discover", action="store_true", help="prepare the initial memory grid")
    mode.add_argument("--build", type=Path, help="prepare using the discovery DEF")
    mode.add_argument("--check", type=Path, help="rebuild and compare with the actual post-GPL DEF")
    args = parser.parse_args()
    if args.check:
        if Path("src/edgeweave.v").read_bytes() != generated():
            raise ValueError("V3 synthesis input mismatch")
        if Path("src/tt_um_edgeweave.v").read_text() != (ROOT / "rtl/tt_um_edgeweave.v").read_text():
            raise ValueError("wrapper mismatch")
        cfg = json.loads(Path("src/config.json").read_text())
        merged = json.loads(Path("src/config_merged.json").read_text())
        if (merged["DESIGN_NAME"] != "tt_um_edgeweave" or
                merged["VERILOG_FILES"] != ["dir::edgeweave.v", "dir::tt_um_edgeweave.v"] or
                merged["CLOCK_PERIOD"] != 83.33 or merged["MAX_FANOUT_CONSTRAINT"] != 8 or
                merged["MANUAL_GLOBAL_PLACEMENTS"] != cfg["MANUAL_GLOBAL_PLACEMENTS"]):
            raise ValueError("unexpected Tiny Tapeout synthesis configuration")
        if derive(args.check) != cfg["MANUAL_GLOBAL_PLACEMENTS"]:
            raise ValueError("post-repair V3 placement drift")
        print("PASS independent V3 placement regeneration")
    else:
        if Path.cwd() == ROOT and os.getenv("GITHUB_ACTIONS") != "true":
            parser.error("use a separate scratch copy of the TT overlay as the working directory")
        prepare(Path.cwd(), locations() if args.discover else derive(args.build))
