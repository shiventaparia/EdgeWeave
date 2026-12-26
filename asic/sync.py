"""Generate or compare the reviewer-facing TT tree using a clean pinned template."""
from pathlib import Path
import argparse, shutil, subprocess, sys, tempfile

root = Path(__file__).resolve().parents[1]
files = ('info.yaml src/config.json src/edgeweave.v src/tt_um_edgeweave.v '
         'docs/info.md test/Makefile test/tb.v test/test.py test/requirements.txt').split()
parser = argparse.ArgumentParser()
parser.add_argument('template',type=Path)
parser.add_argument('--write',action='store_true')
args = parser.parse_args()
with tempfile.TemporaryDirectory() as tmp:
    tree=Path(tmp)/'tt'
    shutil.copytree(args.template,tree,ignore=shutil.ignore_patterns('.git'))
    subprocess.run([sys.executable,str(root/'asic/prepare_template.py'),str(tree)],check=True)
    for name in files:
        dest=root/name
        if args.write:
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes((tree/name).read_bytes().replace(b'\r\n',b'\n'))
        if dest.read_bytes().replace(b'\r\n',b'\n')!=(tree/name).read_bytes().replace(b'\r\n',b'\n'):
            raise SystemExit('Template mismatch in '+name)
print('PASS Tiny Tapeout overlay, 9 files')
