"""Construct a SAT miter at actual store cell boundaries, with arbitrary state."""
from pathlib import Path
import re
import sys

old = Path(sys.argv[1]).read_text()
new = Path("rtl/edgeweave.v").read_text()
def parts(text):
    i = text.index("  genvar bank,")
    j = text.index("  endgenerate", i) + len("  endgenerate")
    return text[:i], text[i:j], text[j:]

assert parts(old)[0] == new[:new.index("  // Route copies only.")] and parts(old)[2] == parts(new)[2], "change outside physical array"
print("""
module sg13cmos5l_buf_2(input A, output X); assign X=A; endmodule
module sg13cmos5l_buf_4(input A, output X); assign X=A; endmodule
module sg13cmos5l_mux2_1(input A0,A1,S, output X); assign X=S?A1:A0; endmodule
module sg13cmos5l_mux4_1(input A0,A1,A2,A3,S0,S1, output X);
  assign X=S1?(S0?A3:A2):(S0?A1:A0);
endmodule
""")
ports = """input [6143:0] m, input [383:0] q, input [23:0] incoming,
input [8:0] length, input [7:0] row, input pending, append, input [3:0] pc"""
for name, text in (("gold", old), ("trial", new)):
    print("module "+name+"("+ports+""", output [7167:0] result);
    localparam BANKS=16, ADDR_BITS=8, BANK_BITS=4;
    wire [23:0] payload[0:15], mem[0:255], bank_read[0:15];
    wire [6143:0] d;
    wire [383:0] staged, rd;
    wire [255:0] enables;
    assign result={rd,enables,staged,d};
    for(genvar i=0;i<16;i=i+1) begin
        assign rd[i*24+:24]=bank_read[i];
    end""")
    block = text[text.index("  // Route copies only."):text.index("  genvar bank,")] if name=="trial" else ""
    block += parts(text)[1]
    for pattern, repl in [
        (r"sg13cmos5l_dfrbpq_1 data_i\(\.CLK\(clk\), \.D\(next_bit\), \.RESET_B\(1'b1\),\s*\.Q\(payload\[bank\]\[lane\]\)\);",
         "assign staged[bank*24+lane]=next_bit; assign payload[bank][lane]=q[bank*24+lane];"),
        (r"sg13cmos5l_lgcp_1 gate_i\(\.CLK\(clk\), \.GATE\((.*?)\),\s*\.GCLK\(write_phase\)\);",
         r"assign enables[w]=\1;"),
        (r"sg13cmos5l_dlhq_1 bit_i\(\.GATE\(write_phase\), \.D\((.*?)\), \.Q\(mem\[w\]\[b\]\)\);",
         r"assign d[w*24+b]=\1; assign mem[w][b]=m[w*24+b];")]:
        block,n = re.subn(pattern,repl,block)
        assert n==1, pattern
    print(block.replace("(* keep *)",""),"\nendmodule")
print("module proof("+ports+""", output mismatch);
    wire [7167:0] a,b;
    gold ref_i(m,q,incoming,length,row,pending,append,pc,a);
    trial uut(m,q,incoming,length,row,pending,append,pc,b);
    assign mismatch = |(a^b);
endmodule""")
