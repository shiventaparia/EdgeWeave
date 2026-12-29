"""Compare I2C bus levels from two simulator traces in an offline report."""
import json
from pathlib import Path
import re


def signals(rows, name):
    pins = []
    for line, row in enumerate(rows, 1):
        if not isinstance(row, str) or not re.fullmatch(
                r"[01] [0-9a-fA-F] [0-9a-fA-F]{2} [0-9a-fA-F]{2} [01]{2}", row):
            raise ValueError(f"{name} row {line}: expected busy status oe value SCL/SDA, got {row!r}")
        pins.append(row[-2:])
    return ["".join(pair[i] for pair in pins) for i in (0, 1)]


def render(path, expected, observed, first):
    if not expected or len(expected) != len(observed):
        raise ValueError("expected nonempty traces of equal length")
    data = signals(expected, "expected") + signals(observed, "observed")
    edges = [i for i in range(len(expected))
             if data[0][i] != data[2][i] or data[1][i] != data[3][i]]
    if not edges:
        raise ValueError("identical SCL and SDA traces")
    if edges[0] != first:
        raise ValueError(f"first bus mismatch at cycle {edges[0]}, expected {first}")
    label = " + ".join(name for j, name in enumerate(("SCL", "SDA"))
                       if data[j][first] != data[j + 2][first])
    html = PAGE.replace("@DATA@", json.dumps(data)).replace("@EDGES@", json.dumps(edges))
    with Path(path).open("x", encoding="utf-8") as report:
        report.write(html.replace("@FIRST@", label))


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>EdgeWeave | I2C pin differences</title>
<style>
*{box-sizing:border-box}body{background:#0b1620;color:#ecf5fa;font:17px/1.5 system-ui;margin:5vw auto;padding:0 4vw;max-width:1160px}
small,output{color:#7fe3cf;font:600 14px monospace;letter-spacing:.08em}
h1{font-size:clamp(28px,5vw,56px);line-height:1.1;letter-spacing:-.04em;margin:18px 0}
p{max-width:75ch;color:#bfd2de}section{border:1px solid #345065;border-radius:16px;background:#101f2d;padding:2vw}
nav{display:flex;gap:10px;align-items:center;flex-wrap:wrap}button,select{background:#21394b;color:white;cursor:pointer;border:1px solid #507180;border-radius:7px;padding:10px;font:inherit}
input{width:100%;accent-color:#7fe3cf}svg{display:block;width:100%;min-width:630px}div{overflow:auto}
strong{color:#ffbd78}footer{font-size:14px;color:#a6baca;margin-top:20px}
</style>
<small>EDGEWEAVE / I2C / RTL SIMULATION</small>
<h1>First difference on @FIRST@</h1>
<p>Amber marks show cycles where the two bus captures disagree. Step through the differences to inspect each pin.</p>
<section>
<nav><button id="back">Previous difference</button><button id="next">Next difference</button>
<select id="zoom" aria-label="Visible clocks"><option>21</option><option>151</option><option>501</option><option value="all">Full frame</option></select>
<output id="where" aria-live="polite"></output></nav>
<div><svg role="img" aria-label="Original and modified clock and data traces" viewBox="0 0 940 315"></svg></div>
<input id="cursor" aria-label="Cycle relative to RUN" type="range" min="0">
<p id="detail"></p>
</section>
<footer>Cycle 0 is the RUN acknowledgement. Each step is one clock. At nominal 12 MHz, a tick lasts 83.33 ns. These are simulated pin levels. The design has no internal trace buffer.</footer>
<script>
const lines=@DATA@, differences=@EDGES@, n=lines[0].length;
const el=id=>document.getElementById(id), slider=el("cursor"), svg=document.querySelector("svg");
slider.max=n-1;slider.value=differences[0];
function draw(){
 const i=Number(slider.value), count=Math.min(n,Number(el("zoom").value)||n);
 const start=Math.max(0,Math.min(n-count,i-Math.floor(count/2))),end=start+count;
 const step=775/count,x=k=>145+(k-start)*step;
 let s="";
 const label=(a,b,t,c="#bfd2de")=>'<text x="'+a+'" y="'+b+'" fill="'+c+'" font-family="monospace" font-size="15">'+t+'</text>';
 for(const k of differences)if(k>=start&&k<end)s+='<rect y="28" height="250" x="'+x(k)+'" width="'+Math.max(1,step)+'" fill="#ffbd78" opacity=".21"/>';
 for(let j=0;j<4;j++){
  let line=lines[j],base=70+64*j,color=j<2?"#7fe3cf":"#ffbd78";
  s+=label(5,base-10,["Original SCL","Original SDA","Modified SCL","Modified SDA"][j],color);
  let d="M"+x(start)+" "+(base-30*line[start]);
  for(let k=start+1;k<end;k++)if(line[k]!=line[k-1])d+=" H"+x(k)+" V"+(base-30*line[k]);
  s+='<path d="'+d+' H920" fill="none" stroke="'+color+'" stroke-width="2"/>';
 }
 s+='<path stroke="white" stroke-dasharray="4 4" d="M'+x(i+.5)+' 18 V280"/>';
 svg.innerHTML=s+label(145,304,start)+label(875,304,end-1);
 el("where").textContent="CYCLE "+i+" / "+(n-1);
 const pins=["SCL","SDA"].filter((_,j)=>lines[j][i]!==lines[j+2][i]);
 el("detail").textContent=(pins.length?"Difference on "+pins.join(" + "):"Pins match")+" | SCL "+lines[0][i]+" vs "+lines[2][i]+" | SDA "+lines[1][i]+" vs "+lines[3][i]+" | "+differences.length+" differing cycles in this frame.";
}
function jump(dir){
 const order=dir>0?differences:[...differences].reverse();
 slider.value=order.find(k=>dir*(k-Number(slider.value))>0)??order[0];draw();
}
el("back").onclick=()=>jump(-1);el("next").onclick=()=>jump(1);
slider.oninput=el("zoom").onchange=draw;draw();
</script></html>"""
