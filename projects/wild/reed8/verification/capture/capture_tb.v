`timescale 1ns/1ps
module capture_tb;
    reg clk = 0;
    reg rst, arm, abort, edge_mode;
    reg [7:0] probes, mask, value;
    reg [15:0] div_m1, count_m1, pre, rd_index;
    wire [7:0] rd_data;
    wire busy, triggered, done;
    reed_capture dut (
        .clk(clk), .rst(rst), .arm(arm), .abort(abort), .edge_mode(edge_mode),
        .probes(probes), .mask(mask), .value(value), .div_m1(div_m1),
        .count_m1(count_m1), .pre(pre), .rd_index(rd_index),
        .rd_data(rd_data), .busy(busy), .triggered(triggered), .done(done)
    );

    integer fd, result_file, n, limit, rc, reads = 0, control;
    integer arm_at = 0;
    reg [119:0] vector;
    reg [15:0] test_id, owner_id;
    reg [2:0] expected_status;
    reg check_byte;
    reg [7:0] expected_byte;

    initial begin
        if (!$value$plusargs("LENGTH=%d", limit) || limit <= 0)
            $fatal(1, "missing positive LENGTH");
        if (!$value$plusargs("CONTROL=%d", control)) control = 0;
        fd = $fopen("vectors.hex", "r");
        if (!fd) $fatal(1, "cannot open input vectors");
        if (control == 0) begin
            result_file = $fopen("readback.hex", "w");
            if (!result_file) $fatal(1, "cannot open readback file");
        end
        for (n=1; n<=limit; n=n+1) begin
            rc = $fscanf(fd, "%h", vector);
            if (rc != 1 || (^vector) === 1'bx)
                $fatal(1, "invalid stimulus cycle=%0d", n);
            {test_id, rst, arm, abort, edge_mode, probes, mask, value,
             div_m1, count_m1, pre, rd_index, expected_status,
             check_byte, expected_byte} = vector;
            if (arm && !abort && !rst) begin
                arm_at = n;
                owner_id = test_id;
            end
            #5 clk = 1;
            #1;
            // The two deliberate X controls run in separate vvp invocations.
            // They must fail at the same assertions as real output faults.
            if (control == 1) force busy = 1'bx;
            if (control == 2 && check_byte) force rd_data = 8'hxx;
            if ({busy, triggered, done} !== expected_status)
                $fatal(1, "STATUS id=%0d cycle=%0d arm=%0d expected=%b got=%b probes=%02x rst=%b abort=%b",
                       test_id, n, arm_at, expected_status, {busy, triggered, done}, probes, rst, abort);
            if (check_byte) begin
                if (rd_data !== expected_byte)
                    $fatal(1, "READ id=%0d cycle=%0d arm=%0d index=%0d expected=%02x got=%02x",
                           test_id, n, arm_at, rd_index, expected_byte, rd_data);
                reads = reads + 1;
                if (control == 0)
                    $fdisplay(result_file, "%04x%04x%02x", owner_id, rd_index, rd_data);
            end
            #4 clk = 0;
        end
        rc = $fscanf(fd, "%h", vector);
        if (rc == 1) $fatal(1, "extra vector after cycle=%0d", limit);
        $fclose(fd);
        if (control == 0) $fclose(result_file);
        $display("PASS cycles=%0d reads=%0d last_case=%0d", n-1, reads, test_id);
        $finish;
    end
endmodule
