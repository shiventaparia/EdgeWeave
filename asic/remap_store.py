"""Derive tie numbering and bounded control seeds from mapped DEF snapshots."""
from pathlib import Path
from decimal import Decimal as D
import csv
import json
from placement import locations
import bisect, collections, re, sys
src = Path(sys.argv[1])
early = src.is_file()
defs = [src] if early else sorted(src.rglob("*.def"))
print("DEF snapshots", [p.parent.name for p in defs])
snapshot = src if early else [p for p in defs if "resizertimingpostcts" in p.parent.name or p.parent.name.endswith("-openroad-cts")][-1]
print("Measured snapshot",snapshot)
data = snapshot.read_text().replace(chr(92),"")
units = int(re.search(r"UNITS DISTANCE MICRONS (\d+)",data)[1])
fixed = locations()
# placement.py is frozen. Convert its rounded coordinates at the boundary.
for cell in fixed.values():
    cell["location"] = [D(str(t)) for t in cell["location"]]
pos = {n:(c,D(x)/units,D(y)/units) for n,c,x,y in re.findall(
    r"- (\S+) (\S+)[^;]*?\+ (?:PLACED|FIXED) \( (\d+) (\d+) \)",data.split("COMPONENTS ")[1].split("END COMPONENTS")[0])}
print("Missing at snapshot",len(set(fixed)-pos.keys()),sorted(set(fixed)-pos.keys())[:6])
feedback = {n for n in fixed if n.endswith(".feedback_i")}
assert len(feedback)==384
assert all(pos[n][0]=="sg13cmos5l_dlygate4sd3_1" for n in feedback)
seen=set()
ties={}
loads=collections.Counter()
for net in data.split("\nNETS ")[-1].split("END NETS")[0].split("\n    - ")[1:]:
    pins = re.findall(r"\( (\S+) (\S+) \)",net.split("+")[0])
    for n,p in pins:
        if n in feedback and p=="X":
            assert (n.removesuffix("feedback_i")+"load_i","A0") in pins, n
            seen.add(n)
        if p=="RESET_B" and n.endswith(".data_i"):
            ties[n], = [q for q,pin in pins if q!=n]
        if n in fixed and p in ("X","Q") and n.endswith((".data_i",".drive_i",".enable_i",".bus_i",".pc_i")):
            loads[n.split(".")[-1],len(pins)-1]+=1
assert seen==feedback
print("Verified A0 delays",len(seen))
print("Tree loads",loads)
print("Tie sample",sorted(ties.items())[:3],len(ties))
assert len(ties)==384
start=int(ties[min(ties)].split("_")[-1])
assert all(ties[n]==f"{n}_{i}" for i,n in enumerate(sorted(ties),start))
print("Tie start",start)
def component_map(path):
    src = path.read_text(errors="replace").replace(chr(92),"")
    items = src.split("COMPONENTS ")[1].split("END COMPONENTS")[0]
    return {n:(c,D(x)/units,D(y)/units) for n,c,x,y in re.findall(
        r"- (\S+) (\S+)[^;]*?\+ (?:PLACED|FIXED) \( (\d+) (\d+) \)",items)}
before = pos if early else component_map(next(p for p in defs if "repairdesignpostgpl" in p.parent.name))
seeded = pos if early else component_map(next(p for p in defs if "manualglobalplacement" in p.parent.name))
near = collections.defaultdict(list)
nets = []
clocked = set()
for net in data.split("\nNETS ")[-1].split("END NETS")[0].split("\n    - ")[1:]:
    pins = re.findall(r"\( (\S+) (\S+) \)",net.split("+")[0])
    nodes = sorted({n for n,p in pins if n in pos})
    if any(p=="CLK" or p=="GCLK" or p=="GATE" and ".bit_i" in n or n=="PIN" for n,p in pins):
        clocked.update(nodes)
    if len(nodes)<2: continue
    nets.append(nodes)
    for n in nodes: near[n].append(nodes)
def measure(xy):
    lengths = [0,0]
    cross = [0]*17
    for nodes in nets:
        pts = [xy[n] for n in nodes]
        xs,ys = zip(*pts)
        a,b = min(xs),max(xs)
        lengths[0]+=b-a
        lengths[1]+=max(ys)-min(ys)
        for k in range(17):
            cross[k]+=int(a<(k+1)*100<b)
    return list(map(round,lengths)), max(cross),cross
base = {n:t[1:] for n,t in pos.items()}
if early:
    # Project the actual V2 post-repair graph onto the stable bank grid.
    for reg, tie in ties.items():
        x,y=fixed[reg]["location"]
        assert pos[tie][0]=="sg13cmos5l_tiehi"
        fixed[tie]={"location":[x,y + 3*D("3.78")]}
    base.update({n:tuple(item["location"]) for n,item in fixed.items()})
print("Baseline span and cuts",measure(base))
# Use only unseeded gates present before manual placement. Exclude clocks, sequential cells and ties.
valid = {n for n,(c,x,y) in pos.items() if n in before and n in seeded and n not in clocked
         and not n.startswith("core.") and re.fullmatch("[A-Za-z0-9_]+",n)
         and re.search(r"_(buf|mux|and|or|nand|nor|a[0-9]|o[0-9]|inv|xor|xnor)",c)
         and not re.search("hold|clk|delay",n,re.I) and len(near[n])>=2}
root = {n for n in valid if any(any(".lanes[" in q or ".gate_i" in q for q in ns) for ns in near[n])}
expanded = root | {q for n in root for ns in near[n] for q in ns if q in valid}
print("Candidates",len(root),len(expanded),sorted(root)[:4],sorted(root)[-4:])
xs = [D(32+428*b+16*i) for b in range(4) for i in range(24)]
ys = [14+174*b+i*D("3.78") for b in range(4) for i in (0,2,6,8,9,10,12,16,26,28,29,30,32,36,38,39,40,41,42,43)]
# Prefer the frozen V2 site only for equal-cost moves. The graph and
# occupancy still decide eligibility, cost, and the improvement threshold.
with Path(__file__).with_name("control_placement.csv").open(newline="") as stream:
    # These six row ties changed order when moving off binary floats.
    row_ties = {"_5112_", "_5114_", "_5503_", "_5531_", "_5726_", "_5749_"}
    prior = {r["instance"]: (xs[int(r["column"])], ys[int(r["row"])])
             for r in csv.DictReader(stream) if r["instance"] in row_ties}


def search(allowed, limit=20):
    bins = collections.Counter()
    block = lambda x,y: (xs.index(x)//4, ys.index(y)//5)
    xy = dict(base)
    taken = {tuple(c["location"]) for c in fixed.values()}
    plan = {}
    for pass_id in range(6):
        for n in sorted(allowed,reverse=bool(pass_id%2)):
            boxes=[list(zip(*(xy[q] for q in ns if q!=n))) for ns in near[n]]
            ranges=[[(min(pts[d]),max(pts[d])) for pts in boxes] for d in range(2)]
            def cost(d,t): return sum(max(lo-t,0,t-hi) for lo,hi in ranges[d])
            def best(d,grid):
                edges=sorted(k for pair in ranges[d] for k in pair)
                center=(edges[len(boxes)-1]+edges[len(boxes)])/2
                start=bisect.bisect_left(grid,center)
                return sorted((cost(d,t),abs(t-center),t) for t in grid[max(0,start-6):start+6])[:7]
            x,y=xy[n]
            orig=cost(0,x)+D("0.7")*cost(1,y)
            options=[(cx+D("0.7")*cy,dx+dy,u,v) for cx,dx,u in best(0,xs) for cy,dy,v in best(1,ys)
                     if (u,v) not in taken and bins[block(u,v)] < limit]
            if not options: continue
            score,_,u,v=min(options, key=lambda o: (o[0], o[2:] != prior.get(n), *o[1:]))
            if orig-score < (12 if n in plan else 55): continue
            if n in plan:
                taken.remove(plan[n])
                bins[block(*plan[n])]-=1
            bins[block(u,v)]+=1
            plan[n]=xy[n]=(u,v)
            taken.add((u,v))
    print("Placement estimate",len(plan),measure(xy))
    return plan

assert not (set(fixed)-before.keys())
assert all(n in before for n in ties.values())
plan=search(expanded,8)
# Run 51930765451 added a ninth load (antenna diode) to this buffer.
# Keep its eight sinks close enough to shorten the exposed wire.
cluster = ["_4120_", "_4123_", "_4128_", "_4131_", "_4119_",
           "_4134_", "_4140_", "_4144_", "_4198_"]
assert sorted(cluster) in near["_4119_"], "Recheck the eight-load buffer after synthesis"
targets = {n: (xs[15+i%3], ys[73+i//3]) for i,n in enumerate(cluster)}
others = {n:xy for n,xy in plan.items() if n not in targets}
taken = {tuple(item["location"]) for item in fixed.values()} | set(others.values())
assert not taken.intersection(targets.values()), "buffer cluster collides with another seed"
assert len(set(targets.values())) == len(targets)
bins = collections.Counter((xs.index(x)//4, ys.index(y)//5)
                           for x,y in [*others.values(), *targets.values()])
assert max(bins.values()) <= 8, "buffer cluster exceeds control bin capacity"
plan.update(targets)
print("Clustered placement",len(plan),measure({**base,**plan}))
for n,(x,y) in sorted(plan.items()):
    print("seed",n,xs.index(x),ys.index(y))

if "--check" in sys.argv:
    from placement import place_reset_ties,place_controls
    expected=place_controls(place_reset_ties(locations()))
    config = Path(__file__).resolve().parents[1] / "src/config.json"
    assert expected == json.loads(config.read_text())["MANUAL_GLOBAL_PLACEMENTS"]
    if early:
        regenerated = {n:tuple(c["location"]) for n,c in fixed.items()} | plan
        reference = {n:tuple(D(str(t)) for t in c["location"]) for n,c in expected.items()}
        changes = {n for n in regenerated.keys() | reference.keys()
                   if regenerated.get(n) != reference.get(n)}
        assert not changes, ("placement drift", len(changes), sorted(changes)[:12])
    assert set(expected)<=before.keys(), sorted(set(expected)-before.keys())[:20]
    assert all(tie in expected for tie in ties.values())
    assert len(expected)==len(set(tuple(v["location"]) for v in expected.values()))
    assert all(n in valid for n in expected.keys()-fixed.keys()-set(ties.values()))
    print("PASS",len(expected),"unique physical seeds including all reset tie connections")
