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

assert parts(old)[0] == new[:new.index("  // Route copies only.")] , "unexpected store inputs"
# Verify the original controller still expands identically on the FPGA.
tail = new[new.index("  task halt;"):].replace(chr(96)+"undef EW_PC\n","")
assert re.sub(r"`EW_PC\(([^)]+)\)",r"pc<=\1;",tail)==old[old.index("  task halt;"):]
assert "always @(posedge clk) pc <= pc_d;" in new
print("""
module sg13cmos5l_dlygate4sd3_1(input A, output X); assign X=A; endmodule
module sg13cmos5l_buf_8(input A, output X); assign X=A; endmodule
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
# Recover the gold PC cone directly from the original clocked controller.
# Other sequential writes have no effect on the same-edge PC calculation.
gold = old.split("  always @(posedge clk) begin")[-1].split("endmodule")[0]
gold = re.sub(r"`ifndef EDGEWEAVE_IHP.*?`endif","",gold,flags=re.S)
gold = re.sub(r"\b(?!pc\b)\w+\s*<=\s*[^;]+;|halt\([^;]+;","begin end",gold)
gold = re.sub(r"\bpc\s*<=", "expected =",gold)
candidate = new[new.index("  reg [8:0] pc_next;"):new.index("  always @(posedge clk) pc <= pc_d;")]
print("module proof("+ports+""", input [8:0] fetch, input [23:0] op,budget,
input [15:0] delay_left,wait_left, input rst_n,request,busy,committed,waiting,loading,
input [7:0] in_s,od,samples,loop_count, input [3:0] h_data, input [2:0] parts,
input [1:0] parser,output mismatch);
    wire [7167:0] a,b;
    gold ref_i(m,q,incoming,length,row,pending,append,pc,a);
    trial uut(m,q,incoming,length,row,pending,append,pc,b);
    localparam IDLE=0, LOAD_WORD=1, LOAD_OD=2, ADDR_BITS=8;
    wire stop_now=request && parser==IDLE && h_data==5;
    wire [7:0] drive_oe=op[15:8],drive_data=op[7:0];
    reg [8:0] expected;
    always @* begin
      expected=fetch;
""")
print(re.sub(r"\bpc\b","fetch",gold))
print(re.sub(r"\bpc\b","fetch",candidate))
print("assign mismatch = (|(a^b)) | (expected!=pc_d); endmodule")
