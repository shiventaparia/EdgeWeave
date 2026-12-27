"""Audit the routed DEF and extracted checks from a LibreLane GDS_logs archive."""
import collections
import json
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
sta = next(root.glob("*-openroad-stapostpnr"))
cfg = json.loads((sta/"config.json").read_text())
for k in sorted(cfg):
    if re.search("MAX_(FANOUT|TRANSITION|CAP)|REPAIR|DONT_TOUCH|RESIZER|SDC_FILE|ANTENNA|DIODE|CLOCK_PERIOD", k):
        print(k, str(cfg[k])[:100])
print((sta/"summary.rpt").read_text())
path = sorted(root.glob("[0-9]*-*/*.def"))[-1]
data = path.read_text().replace(chr(92),"")
print("Using",path)
cells = dict(re.findall(r"^\s*- (\S+) (\S+)", data.split("COMPONENTS ")[1].split("END COMPONENTS")[0],re.M))
pin_net = {}
drivers = {}
classes = {}
nodes = {}
for net in data.split("\nNETS ")[-1].split("END NETS")[0].split("\n    - ")[1:]:
    name = net.split()[0]
    pins = re.findall(r"\( (\S+) (\S+) \)",net.split("+")[0])
    group = []
    for inst,pin in pins:
        key = inst+"/"+pin
        pin_net[key] = name
        group.append(key)
        if pin in ("Y","X","Q","Q_N","GCLK","L_HI","L_LO") or (inst=="PIN" and pin.startswith(("ui_in","uio_in","ena","rst_n","clk"))):
            drivers[name]=key
    nodes[name]=group
    classes[name]="other"
    for label,match in [("payload",".bit_i/D"),("write input",".load_i/A1"),("write enable",".load_i/S"),("read select",".pick_i/S"),("bank select",".read_i/S"),("word enable",".gate_i/GATE"),("clock","/CLK"),("column write",".bus_i/A"),("address distribution",".pc_i/A"),("local staging",".drive_i/A"),("accept",".enable_i/A")]:
        if any(match in s for s in group):
            classes[name]=label
            break
for pin in ["fanout229/X","fanout241/X","core.banks[0].lanes[0].data_i/Q"]:
    if pin not in pin_net: continue
    pins=nodes[pin_net[pin]]
    print("LOADS",pin,collections.Counter(re.sub(r'\d+','#',x) for x in pins))
print("DEF",len(cells),len(nodes),len(drivers))
reports=sorted(sta.rglob("checks.rpt"))
assert len(reports)==3
metrics=json.loads(sorted(root.glob("[0-9]*-*/state_out.json"))[-1].read_text())["metrics"]
for k,v in sorted(metrics.items()):
    if re.match(r"timing__(setup|hold)__(ws|tns|vio__count)|unconstrained|antenna|route__antenna|design__lvs_error|magic__drc|route__drc_errors|design__critical_disconnected",k):
        print("final",k,v)
for path in sorted(root.glob("*-openroad-checkantennas*/reports/antenna_summary.rpt"))[-1:]:
    print(path,path.read_text()[:1800])
errors = []
for metric in ("antenna__violating__nets", "antenna__violating__pins",
               "design__critical_disconnected_pin__count", "design__lvs_error__count",
               "magic__drc_error__count", "route__antenna_violation__count", "route__drc_errors"):
    if metrics[metric] != 0:
        errors.append(f"{metric} = {metrics[metric]}")
for metric in ("timing__setup__ws", "timing__hold__ws"):
    if not float(metrics[metric]) >= 0:
        errors.append(f"{metric} = {metrics[metric]}")
for f in reports:
    print("CORNER",f.parent.name)
    for s in (f.parent/"resolved.sdc").read_text().splitlines():
        if re.match("^(create_clock|set_max_fanout|set_max_transition|set_max_capacitance|set_clock_uncertainty)",s):
            print("SDC",s[:180])
    section=""
    bad=collections.defaultdict(list)
    for l in f.read_text().splitlines():
        if l.strip().lower().startswith(("max slew","max capacitance","max fanout")):
            section=l.strip().lower()
        if "(VIOLATED)" not in l: continue
        # OpenSTA omits printed slack for some max-fanout rows (e.g. 9 vs 8).
        pin,limit,actual=l.split()[:3]
        slack=float(limit)-float(actual)
        key=pin.replace(chr(92),"")
        # OpenSTA names top-level ports without the DEF PIN/ prefix.
        net=pin_net.get(key,pin_net.get("PIN/"+key,"?"))
        driver=drivers.get(net,"?")
        bad[section].append((float(slack),pin,net,driver,classes.get(net,"?"),"input port" if driver.startswith("PIN/") else cells.get(driver.split("/")[0],"?"),limit,actual))
    print("Violating rows",f.parent.name,{k:len(v) for k,v in bad.items()})
    for section,rows in sorted(bad.items()):
        assert all(r[2]!="?" and r[3]!="?" for r in rows),section
        errors.append(f"{f.parent.name} {section} violations = {len(rows)}")
        bynet={r[2]:r for r in rows}
        print("Pin classes",section,collections.Counter(r[4] for r in rows))
        print("GROUP",section,len(rows),"nets",len(bynet),"affected",collections.Counter(r[4] for r in bynet.values()),"cells",collections.Counter(r[5] for r in bynet.values()).most_common(8))
        print("LIMITS",collections.Counter(r[6] for r in rows).most_common(8))
        print("WORST",min(rows))
        if "slow" in f.parent.name:
            for c in sorted(set(r[4] for r in rows)):
                r=min(x for x in rows if x[4]==c)
                group=nodes.get(r[2],[])
                print("CLASS",c,r,"diodes",sum(p.startswith("ANTENNA") for p in group),"pins",len(group),group[:3])

if errors:
    raise SystemExit("\n".join(errors))
