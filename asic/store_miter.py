"""Construct a SAT miter at actual store cell boundaries, with arbitrary state."""
from pathlib import Path
import re
import sys

old = Path(sys.argv[1]).read_text()
ROOT = Path(__file__).resolve().parents[1]
new = (ROOT / "rtl/edgeweave.v").read_text()
def parts(text):
    i = text.index("  genvar bank,")
    j = text.index("  endgenerate", i) + len("  endgenerate")
    return text[:i], text[i:j], text[j:]

# Control now supports streaming. Check the unchanged APPEND path separately.
start = "  // Stage an accepted APPEND."
assert parts(old)[0].split(start)[1].strip() == new.split(start)[1].split("  // Route copies only.")[0].strip()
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
# Recover the gold PC cone directly from the streaming FPGA clocked controller.
# Other sequential writes have no effect on the same-edge PC calculation.
def pc_cone(source):
    """Accept only the reviewed controller syntax. Never strip across lines."""
    controller = source.rsplit("  always @(posedge clk) begin", 1)[1].split("endmodule", 1)[0]
    if not controller.rstrip().endswith("`undef EW_PC"):
        raise ValueError("missing EW_PC terminator")
    controller = controller.rstrip().removesuffix("`undef EW_PC")
    memory = """`ifndef EDGEWEAVE_IHP
                mem[length[ADDR_BITS-1:0]] <= {shift[19:0],h_data};
`endif"""
    if controller.count(memory) != 1:
        raise ValueError("unrecognized APPEND write in controller")
    controller = controller.replace(memory, "")
    registers = set("""h_ack parser parts shift length loading committed od loop_count history
                      read_part streaming rx_valid tx_valid bits_left tx_byte tx_shift rx_byte
                      budget wait_left status busy pad_oe pad_out waiting delay_left""".split())
    write = re.compile(r"\b(\w+)(?:\[[0-9:]+\])?[ \t]*<=[ \t]*([^;\n]+);")
    macro = re.compile(r"`EW_PC\((0|pc\+1'b1|op\[7:0\])\)")
    calls = 0
    result = []

    def discard(match):
        if match[1] not in registers or "<=" in match[2] or "`EW_PC" in match[2]:
            raise ValueError(f"unexpected controller assignment: {match[0]}")
        return "begin end"

    for line in controller.splitlines():
        code = line.partition("//")[0]
        if re.search(r"}\s*<=", code) or re.match(r"\s*<=", code):
            raise ValueError(f"unsupported assignment: {line}")
        code = write.sub(discard, code)
        if "<=" in code:
            raise ValueError(f"unsupported or multi-line assignment: {line}")
        code, count = macro.subn(r"expected = \1;", code)
        calls += count
        code = re.sub(r"\bhalt\([^();]*\);", "begin end", code)
        if "EW_PC" in code or "halt(" in code or "`" in code:
            raise ValueError(f"unexpected controller statement: {line}")
        result.append(code)
    if calls != 17:
        raise ValueError(f"expected 17 EW_PC calls, found {calls}")
    return "\n".join(result)


gold = pc_cone(new)
candidate = new[new.index("  reg [8:0] pc_next;"):new.index("  always @(posedge clk) pc <= pc_d;")]
print("module proof("+ports+""", input [8:0] fetch, input [23:0] op,budget,
input [15:0] delay_left,wait_left, input rst_n,request,busy,committed,waiting,loading,
input [7:0] in_s,od,history,loop_count, input [3:0] h_data, input [2:0] parts,
input [1:0] parser,read_part, input streaming,tx_valid,rx_valid,
input [2:0] bits_left, input [7:0] tx_shift,tx_byte,output mismatch);
    wire tx_ready=streaming && busy && !tx_valid && parser==0;
    wire pop=request && parser==0 && h_data==7 && rx_valid;
    wire tx_bit=bits_left==0 ? tx_byte[7] : tx_shift[7];
    wire shifting=bits_left!=0 || tx_valid;
    wire [7:0] lane_mask=8'b1 << op[19:17];
    wire [7167:0] a,b;
    gold ref_i(m,q,incoming,length,row,pending,append,pc,a);
    trial uut(m,q,incoming,length,row,pending,append,pc,b);
    localparam IDLE=0, LOAD_WORD=1, LOAD_OD=2, LOAD_TX=3, ADDR_BITS=8;
    wire stop_now=request && parser==IDLE && h_data==5;
    wire [7:0] drive_oe=op[15:8],drive_data=op[7:0];
    reg [8:0] expected;
    always @* begin
      expected=fetch;
""")
print(re.sub(r"\bpc\b","fetch",gold))
print(re.sub(r"\bpc\b","fetch",candidate))
# prove.py independently proves LOAD_TX implies busy. No other state restriction.
print("assign mismatch = (|(a^b)) | ((busy || parser!=LOAD_TX) && expected!=pc_d); endmodule")
