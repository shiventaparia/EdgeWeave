from pathlib import Path
from peripherals import sensor
from assemble import assemble
from fpga.host_nibbles import load_commands

commands=load_commands(assemble(sensor())).split()+['3']
assert len(commands)==724
out=Path('build_pynq_sensor')
out.mkdir(exist_ok=True)
(out/'sensor.mem').write_text('\n'.join(commands)+'\n')
