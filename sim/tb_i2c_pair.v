`timescale 1ns/1ps
// Two complete Tiny Tapeout tops. Only these two instances can drive the bus.
module tb_i2c_pair;
    localparam BOUNDED_MODE = `BOUNDED;
    reg clk = 0, tclk = 0, rst_n = 0;
    always #41.667 clk = ~clk;
    always #41.750 tclk = ~tclk; // let the phase drift across the transaction

    reg [7:0] ui[0:1];
    wire [7:0] out[0:1], val[0:1], oe[0:1];
    tri1 [1:0] bus;
    wire scl = bus[1], sda = bus[0];
    wire stage = oe[1][2] ? val[1][2] : 1'b0;
    wire [1:0] flags = BOUNDED_MODE ? out[1][7:6] : 2'b0;
    for (genvar j=0; j<2; j=j+1) begin: line
        assign bus[j] = oe[0][j] ? val[0][j] : 1'bz;
        assign bus[j] = oe[1][j] ? val[1][j] : 1'bz;
    end
    tt_um_edgeweave controller_chip(.clk(clk), .rst_n(rst_n), .ena(1'b1),
        .ui_in(ui[0]), .uo_out(out[0]), .uio_oe(oe[0]), .uio_out(val[0]),
        .uio_in({6'b0, bus}));
    // Target's local pin 2 -> 3 jumper is separate from the bus.
    tt_um_edgeweave target_chip(.clk(tclk), .rst_n(rst_n), .ena(1'b1),
        .ui_in(ui[1]), .uo_out(out[1]), .uio_oe(oe[1]), .uio_out(val[1]),
        .uio_in({2'b0, flags, stage, 1'b0, bus}));

    reg [23:0] rom[0:`WORDS-1];
    integer cursor = 0, fd, k;
    reg capture = 0;
    task tick; begin @(negedge clk); end endtask
    task nib(input integer side, input [3:0] data);
        integer n;
        begin
            tick; ui[side][3:0] = data; #4; ui[side][4] = ~ui[side][4];
            n = 0;
            do begin
                tick; n = n+1;
                if (n > 12) $fatal(1,"host %0d ACK timeout",side);
            end while (out[side][5] !== ui[side][4]);
        end
    endtask
    task load_image(input integer side);
        integer size, a, b;
        begin
            size = rom[cursor]; cursor = cursor+1;
            if (size < 1 || size > 256) $fatal(1,"invalid image");
            nib(side,4); nib(side,0); nib(side,3); nib(side,0);
            for (a=0; a<size; a=a+1) begin
                nib(side,1);
                for (b=5; b>=0; b=b-1) nib(side,rom[cursor][4*b+:4]);
                cursor = cursor+1;
            end
            nib(side,2);
            if (out[side][4:0] !== 0) $fatal(1,"commit failed");
        end
    endtask
    task read_byte(input integer side, output [7:0] value);
        begin
            ui[side][6:5] = 2; tick; value[3:0] = out[side][3:0];
            ui[side][6:5] = 3; tick; value[7:4] = out[side][3:0];
            ui[side][6:5] = 0; tick;
        end
    endtask

    // Sample halfway through each controller cycle, including the two
    // independent drive enables. A high on an enabled bus lane is illegal.
    always @(negedge clk) if (rst_n) begin
        if ((^bus) === 1'bx || (oe[0] & val[0]) !== 0 ||
            (oe[1] & val[1] & 8'hfb) !== 0 ||
            oe[0][7:2] !== 0 || oe[1][7:3] !== 0) $fatal(1,"unsafe drive");
        if (capture)
            $fdisplay(fd,"%b%b%b%b",bus,oe[0][1:0],oe[1][1:0],out[1][7:6]);
    end

    task start_pair;
        begin
            nib(1,9);
            if (out[1][7:6] !== 2'b10) $fatal(1,"target not armed");
            nib(0,3);
            if (!out[0][4]) $fatal(1,"controller not running");
        end
    endtask
    task finish_pair(input [3:0] controller, input [3:0] target);
        begin
            while (out[0][4] || out[1][4]) tick;
            repeat(4) tick;
            if (out[0][4:0] !== {1'b0,controller} || out[1][4:0] !== {1'b0,target}
                || oe[0] !== 0 || oe[1] !== 0 || bus !== 2'b11 || out[1][6] !== 0)
                $fatal(1,"termination C=%h T=%h bus=%b",out[0],out[1],bus);
        end
    endtask
    task get_index(input [7:0] expected, output [7:0] index);
        begin
            while (!out[1][6] && out[1][4]) tick;
            read_byte(1,index);
            if (!out[1][6] || index !== expected) $fatal(1,"index %h expected %h",index,expected);
            if (!BOUNDED_MODE) nib(1,7);
        end
    endtask
    task exchange(input [7:0] expected, input [7:0] salt, input integer lag);
        reg [7:0] index, reply, got;
        begin
            start_pair;
            get_index(expected,index);
            // Only the target host computes the response from the published byte.
            reply = index ^ salt;
            if (lag > 0) begin
                while (!(oe[1][1] && !oe[0][1])) tick;
                repeat(lag) tick;
                if (scl !== 0 || oe[0][1] !== 0 || oe[1][1] !== 1)
                    $fatal(1,"target failed to stretch");
            end
            if (out[1][7] !== 1) $fatal(1,"TX blocked");
            nib(1,6); nib(1,reply[7:4]); nib(1,reply[3:0]);
            if (BOUNDED_MODE) nib(1,7);
            finish_pair(1,1);
            read_byte(0,got);
            if (got !== (expected ^ salt)) $fatal(1,"received %h expected %h",got,expected^salt);
        end
    endtask

    // In bounded mode the target stretches *before* the read address ACK.
    // Observe from its first driven SCL-low edge, in the target clock domain.
    integer held = 0, stretch_ticks = 0;
    always @(negedge tclk) begin
        if (oe[1][1] === 1) held = held+1;
        else if (held) begin
            stretch_ticks = held;
            held = 0;
        end
    end

    // A failed A5 must be NACKed on the wire, not just reported as an error.
    integer rises;
    reg previous_scl, previous_sda, monitor, saw_stop, saw_nack;
    always @(negedge clk) if (monitor) begin
        if (!previous_scl && scl) begin
            rises = rises+1;
            // 18 pulses, one rise for repeated START, then eight address bits.
            if (rises == 28 && sda && !oe[0][0] && !oe[1][0]) saw_nack = 1;
        end
        if (previous_scl && scl && !previous_sda && sda) saw_stop = 1;
        previous_scl = scl; previous_sda = sda;
    end
    localparam SILENT=0, HEADER=1, HALF=2, NO_POP=3, EARLY_POP=4,
               LAST=5, LATE=6;
    task boundary(input integer scenario);
        reg [7:0] index, got;
        begin
            rises = 0; previous_scl = 1; previous_sda = 1;
            saw_stop = 0; saw_nack = 0; monitor = 1; stretch_ticks = 0;
            start_pair;
            get_index('h19,index);
            if (scenario == EARLY_POP) nib(1,7);
            if (scenario == HEADER || scenario == HALF) nib(1,6);
            if (scenario == HALF) nib(1,9);
            if (scenario == NO_POP || scenario == LAST || scenario == LATE) begin
                nib(1,6); nib(1,4); nib(1,12);
            end
            if (scenario == LAST || scenario == LATE) begin
                // Offset from the first target negedge with SCL enabled.
                // Three clocks to accept POP and three to observe RX_VALID low.
                do @(negedge tclk); while (oe[1][1] !== 1);
                repeat(scenario == LAST ? 250 : 251) @(negedge tclk);
                ui[1][3:0] = 7; #4; ui[1][4] = ~ui[1][4];
                repeat(3) @(negedge tclk);
                if (out[1][5] !== ui[1][4] || out[1][6] !== 0) $fatal(1,"POP timing");
            end
            while (out[0][4] || out[1][4]) tick;
            repeat(4) tick;
            monitor = 0;
            if (!saw_stop || bus !== 3 || oe[0] !== 0 || oe[1] !== 0)
                $fatal(1,"case %0d missing STOP or unreleased bus",scenario);
            if (scenario == LAST) begin
                finish_pair(1,1);
                read_byte(0,got);
                if (got !== 8'h4c || saw_nack || rises != 38) $fatal(1,"last observation");
            end else begin
                if (!saw_nack || rises != 29 || out[0][3:0] !== 8 ||
                    out[1][3:0] !== (scenario == EARLY_POP ? 8 : 2))
                    $fatal(1,"case %0d rises %0d C=%h T=%h",scenario,rises,out[0],out[1]);
                if (scenario != EARLY_POP && stretch_ticks != 256)
                    $fatal(1,"case %0d held %0d ticks",scenario,stretch_ticks);
                // No target host intervention until after the STOP. Finish only
                // a known outstanding frame, then drain any retained RX byte.
                if (scenario == HEADER) nib(1,9);
                if (scenario == HEADER || scenario == HALF) nib(1,5);
                if (out[1][6] !== (scenario != EARLY_POP && scenario != LATE))
                    $fatal(1,"unexpected pending index");
                if (out[1][6]) nib(1,7);
                finish_pair(8,scenario == EARLY_POP ? 8 : 2);
            end
            $display("PASS boundary %0d, SCL rises %0d, C=%h T=%h",scenario,rises,out[0][3:0],out[1][3:0]);
        end
    endtask
    reg [7:0] discarded;
    initial begin #400000000; $fatal(1,"pair timeout"); end
    initial begin
        ui[0] = 0; ui[1] = 0;
        $readmemh("pair.hex",rom);
        fd = $fopen("pins.txt","w");
        if (!fd) $fatal(1,"trace open failed");
        repeat(8) tick; rst_n = 1; repeat(5) tick;
        load_image(1);
        load_image(0);
        exchange('h19,'hac,0);
        capture <= 1;
        exchange('h19,'h55,120);
        capture <= 0;
        $display("PASS same images, index 19, replies B5 then 4C with clock stretching");

        if (BOUNDED_MODE) begin
            capture <= 1;
            for (k=SILENT; k<=LATE; k=k+1) begin
                boundary(k);
                exchange('h19,'haa,0);
            end
            capture <= 0;
            $display("PASS 7 bounded cases and 7 retries without reload or reset");
        end else begin
            start_pair;
            get_index('h19,discarded); // Host goes silent after POP.
            while (out[0][4]) tick;
            if (out[0][3:0] !== 2 || oe[0] !== 0 || oe[1][1] !== 1)
                $fatal(1,"expected controller timeout while target holds SCL");
            nib(1,5); // Explicit host STOP on stalled target.
            finish_pair(2,7);
            exchange('h19,'haa,0);
            $display("PASS missing TX, controller timeout, target host STOP and clean retry");
        end

        load_image(0);
        start_pair; finish_pair(8,8);
        $display("PASS wrong address NACK and software rejection on both chips");
        load_image(0);
        exchange('he7,'h55,0);
        $display("PASS new index E7 -> B2 after rejection without reloading target");
        for (k=0; k<`SWEEP; k=k+1) begin
            load_image(0);
            exchange(k,'h55,k%160);
        end
        if (`SWEEP) $display("PASS 256 register indices and 256 replies with one target image");
        if (cursor !== `WORDS) $fatal(1,"unused firmware");
        $fclose(fd);
        $finish;
    end
endmodule
