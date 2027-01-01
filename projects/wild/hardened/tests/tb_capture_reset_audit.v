`timescale 1ns/1ps
// Focused plain-Verilog audit testbench for rtl/reed_capture.v reset & synchronizer timing.
// Compile: iverilog -g2012 -DREED_SIM -o derived/sim_capture derived/tb_capture_reset_audit.v rtl/reed_capture.v
// Run:     vvp derived/sim_capture
module tb_capture_reset_audit;
    reg clk = 1'b0;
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

    task step;
        input        i_rst, i_arm, i_abort, i_edge;
        input [7:0]  i_probes, i_mask, i_val;
        input [15:0] i_div_m1, i_cnt_m1, i_pre, i_rd_idx;
        begin
            rst = i_rst; arm = i_arm; abort = i_abort; edge_mode = i_edge;
            probes = i_probes; mask = i_mask; value = i_val;
            div_m1 = i_div_m1; count_m1 = i_cnt_m1; pre = i_pre; rd_index = i_rd_idx;
            #5 clk = 1'b1;
            #1;
            #4 clk = 1'b0;
        end
    endtask

    task check_read;
        input [15:0] idx;
        input [7:0]  exp_b;
        input [8*32-1:0] label;
        begin
            step(0, 0, 0, 0, 8'h00, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, idx);
            step(0, 0, 0, 0, 8'h00, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, idx);
            if (rd_data !== exp_b)
                $fatal(1, "FAIL %0s idx=%0d exp=0x%02x got=0x%02x", label, idx, exp_b, rd_data);
        end
    endtask

    initial begin
        // Case 1: rst=1 with probes=0xAA immediately before arm (N=1, P=0, D=1).
        // RTL resets probe_sync1/2 to 0x00, so sample 0 must be 0x00 (unpatched model predicts 0xAA).
        step(1, 0, 0, 0, 8'hAA, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(0, 1, 0, 0, 8'h55, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        if ({busy, triggered, done} !== 3'b100) $fatal(1, "FAIL case1 arm status");
        step(0, 0, 0, 0, 8'h77, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        if ({busy, triggered, done} !== 3'b011) $fatal(1, "FAIL case1 done status");
        check_read(16'd0, 8'h00, "case1_rst_arm_d1");
        $display("PASS case1_rst_arm_d1: rd_data=0x%02x (unpatched reference.py predicts 0xAA)", rd_data);

        // Case 2: Nonzero probes before rst=1 then immediate arm (D=1).
        step(0, 0, 0, 0, 8'hCC, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(1, 0, 0, 0, 8'hAA, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(0, 1, 0, 0, 8'h55, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(0, 0, 0, 0, 8'h77, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        if ({busy, triggered, done} !== 3'b011) $fatal(1, "FAIL case2 done status");
        check_read(16'd0, 8'h00, "case2_prerst_d1");
        $display("PASS case2_prerst_d1: rd_data=0x%02x", rd_data);

        // Case 3: Control - abort=1 does NOT clear synchronizer, so 0xAA propagates cleanly.
        step(1, 0, 0, 0, 8'h00, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(0, 0, 1, 0, 8'hAA, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(0, 1, 0, 0, 8'h55, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(0, 0, 0, 0, 8'h77, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        if ({busy, triggered, done} !== 3'b011) $fatal(1, "FAIL case3 done status");
        check_read(16'd0, 8'hAA, "case3_abort_sync");
        $display("PASS case3_abort_sync: rd_data=0x%02x (abort preserves sync)", rd_data);

        // Case 4: Boundary - rst=1 immediately before arm with D=2 (div_m1=1) samples arm-edge 0x55.
        step(1, 0, 0, 0, 8'hAA, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(0, 1, 0, 0, 8'h55, 8'h00, 8'h00, 16'd1, 16'd0, 16'd0, 16'd0);
        step(0, 0, 0, 0, 8'h77, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        if ({busy, triggered, done} !== 3'b100) $fatal(1, "FAIL case4 mid status");
        step(0, 0, 0, 0, 8'h99, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        if ({busy, triggered, done} !== 3'b011) $fatal(1, "FAIL case4 done status");
        check_read(16'd0, 8'h55, "case4_rst_arm_d2");
        $display("PASS case4_rst_arm_d2: rd_data=0x%02x", rd_data);

        // Case 5: Boundary - 1 non-reset cycle between rst=1 and arm (D=1) captures 0xBB cleanly.
        step(1, 0, 0, 0, 8'hAA, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(0, 0, 0, 0, 8'hBB, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(0, 1, 0, 0, 8'h55, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(0, 0, 0, 0, 8'h77, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        if ({busy, triggered, done} !== 3'b011) $fatal(1, "FAIL case5 done status");
        check_read(16'd0, 8'hBB, "case5_rst_gap1_d1");
        $display("PASS case5_rst_gap1_d1: rd_data=0x%02x", rd_data);

        // Case 6: Illegal arm on done=1 and arm while busy=1 must be ignored without corruption.
        step(0, 1, 0, 0, 8'h11, 8'h00, 8'h00, 16'd0, 16'd1, 16'd2, 16'd0); // pre > count_m1
        if ({busy, triggered, done} !== 3'b011) $fatal(1, "FAIL case6a illegal pre");
        step(0, 1, 0, 1, 8'h11, 8'h00, 8'h00, 16'd0, 16'd1, 16'd0, 16'd0); // edge with mask=0
        if ({busy, triggered, done} !== 3'b011) $fatal(1, "FAIL case6b illegal edge");
        check_read(16'd0, 8'hBB, "case6_done_preserved");

        step(0, 1, 0, 0, 8'h33, 8'h00, 8'h00, 16'd1, 16'd1, 16'd0, 16'd0); // N=2, D=2
        step(0, 1, 0, 1, 8'h44, 8'hFF, 8'hFF, 16'd5, 16'd5, 16'd0, 16'd0); // arm while busy
        step(0, 0, 0, 0, 8'h55, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0); // sample 0 = 0x33
        if ({busy, triggered, done} !== 3'b110) $fatal(1, "FAIL case6c sample0 status");
        step(0, 0, 0, 0, 8'h66, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0);
        step(0, 0, 0, 0, 8'h77, 8'h00, 8'h00, 16'd0, 16'd0, 16'd0, 16'd0); // sample 1 = 0x55
        if ({busy, triggered, done} !== 3'b011) $fatal(1, "FAIL case6c done status");
        check_read(16'd0, 8'h33, "case6c_idx0");
        check_read(16'd1, 8'h55, "case6c_idx1");
        $display("PASS case6_guards: illegal/busy arm ignored");
        $display("PASS ALL CAPTURE RESET AUDIT CHECKS (6/6)");
        $finish;
    end
endmodule
