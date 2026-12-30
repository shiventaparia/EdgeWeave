"""Build a V3 Tiny Tapeout overlay only in a disposable checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from check import HERE

ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "asic"))
from placement import locations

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
    core.write_bytes(candidate)
    config.write_text(json.dumps(cfg, indent=2) + "\n")
    print("V3 IHP core", hashlib.sha256(candidate).hexdigest(), "seeds", len(seeds))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discover", action="store_true", required=True)
    parser.parse_args()
    import os
    if Path.cwd() == ROOT and os.getenv("GITHUB_ACTIONS") != "true":
        parser.error("use a separate scratch copy of the TT overlay as the working directory")
    prepare(Path.cwd(), locations())
