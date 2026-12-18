"""Keep a short progress journal and key evidence even if hardening times out."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import time

root = Path("runs/wokwi")
out = Path("layout-diagnostics")
out.mkdir(exist_ok=True)


def status():
    steps = sorted(d for d in root.glob("[0-9]*-*") if d.is_dir())
    written = [d for d in steps if (d / "state_out.json").is_file()]
    latest = steps[-1].name if steps else "initializing"
    last = written[-1].name if written else "none"
    return latest, last


def record(stage):
    with (out/"stages.txt").open("a") as stream:
        print(datetime.now(timezone.utc).isoformat(), *stage, file=stream)


def watch():
    prev = None
    deadline = time.monotonic() + 346 * 60
    while time.monotonic() < deadline and not (out/"stop").exists():
        step = status()
        if step != prev:
            record(step)
            prev = step
        time.sleep(10)


def save():
    (out/"stop").touch()
    record(status())
    provenance = {k: os.environ.get("GITHUB_"+k) for k in
                  ("REPOSITORY", "SHA", "RUN_ID", "RUN_ATTEMPT")}
    provenance["purpose"] = "Diagnostic snapshots only. Never use as tt_submission."
    (out/"source.json").write_text(json.dumps(provenance, indent=2)+"\n")
    # Allow-list step reports. Never collect runner environment, PDK or VCS metadata.
    for pattern in ("*-openroad-resizertimingpostcts/*.log",
                    "*-openroad-repairdesignpostgrt/*.log",
                    "*-openroad-globalrouting/*.log",
                    "*-openroad-detailedrouting/*.log",
                    "*-openroad-checkantennas*/reports/antenna_summary.rpt",
                    "*-openroad-stapostpnr/**/summary.rpt",
                    "*-openroad-stapostpnr/**/checks.rpt",
                    "*-openroad-stapostpnr/**/resolved.sdc",
                    "*-openroad-stapostpnr/*.nl.v",
                    "*-openroad-stapostpnr/*.def",
                    "*-openroad-rcx/*.def",
                    "*-magic-drc/*.log",
                    "*-netgen-lvs/*.log"):
        for src in root.glob(pattern):
            if not src.is_file() or src.is_symlink():
                continue
            dst = out/src.relative_to(root)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    # Persistent, small snapshots for diagnosing a partial run.
    for path in sorted(root.glob("[0-9]*-*/state_out.json")):
        try:
            result = json.loads(path.read_text())["metrics"]
        except (KeyError, ValueError):
            print("Partial state",path)
            continue
        values = {k:v for k,v in result.items()
                  if k.startswith(("timing__", "route__", "antenna__", "magic__drc",
                                   "design__lvs", "design__max_", "design__instance__area"))
                  and isinstance(v, (int,float))}
        (out/(path.parent.name+".json")).write_text(json.dumps(values, sort_keys=True))
    print((out/"stages.txt").read_text()[-2400:])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    watch() if args.watch else save()
