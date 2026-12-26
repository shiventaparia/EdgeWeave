"""Build 15 firmware and pin tests. All timings assume 12 MHz."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
from assemble import assemble
from verify import simulate, write_hex
from bus_examples import spi


def target():
    # Dedicated, fixed-length mode 0 frame. Wait for each half period.
    code = ['wait 3,0,2400']
    for bit in f'{0xd0:08b}':
        code += ['wait 2,1,120', 'sample 0', f'jsample {1-int(bit)},bad', 'wait 2,0,120']
    for bit in f'{0x60:08b}':
        code += [f'drive 2,{2*int(bit)}', 'wait 2,1,120', 'wait 2,0,120']
    return '\n'.join(code + ['drive 0,0', 'wait 3,1,120', 'halt', 'bad: halt 1'])+'\n'


def pixel(grb=0x108004):
    if not 0 <= grb < 1 << 24:
        raise ValueError('expected 24-bit GRB')
    reset = ['drive 1,0','delay 3599']
    code = reset.copy()
    for b in f'{grb:024b}':
        high = 10 if int(b) else 4
        code += ['drive 1,1',f'delay {high-1}','drive 1,0',f'delay {14-high}']
    return '\n'.join(code+reset+['halt'])+'\n'


def sensor():
    # Send register address and dummy byte without releasing CS.
    a,b = [spi(v).splitlines() for v in (0xd0,0)]
    return '\n'.join(a[:-5]+b[2:])+'\n'


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--netlist',type=Path)
    parser.add_argument('--emit',choices=['sensor','target','pixel'])
    parser.add_argument('--grb',type=lambda s:int(s,0),default=0x108004)
    args=parser.parse_args()
    programs=dict(sensor=sensor(),target=target(),pixel=pixel(args.grb))
    if args.emit:
        print(programs[args.emit],end='')
    else:
        with TemporaryDirectory() as tmp:
            options=[]
            for name,code in programs.items():
                n=write_hex(Path(tmp)/(name+'.hex'),code)
                print(name,n,'words')
                options.append(f'-D{name.upper()}={n}')
            simulate(Path(tmp),'tb_peripherals',*options,f"-DGRB=24'h{args.grb:06x}",
                     netlist=args.netlist.resolve() if args.netlist else None)
