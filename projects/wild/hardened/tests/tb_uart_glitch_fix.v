`timescale 1ns/1ps
// Hardened start-bit glitch replay and boundary regression testbench for derived/uartfix/reed_uart.v.
// Asserts corrected received payloads and rx_error == 0 (fails on unpatched rtl/reed_uart.v).
//
// Compile & run candidate fix:
//   iverilog -g2012 -s tb_uart_glitch_fix -o derived/uartfix/sim_fix \
//       derived/uartfix/tb_uart_glitch_fix.v derived/uartfix/reed_uart.v
//   vvp derived/uartfix/sim_fix
//
// Negative control against original RTL (expected non-zero exit at 0xAA start glitch):
//   iverilog -g2012 -s tb_uart_glitch_fix -o derived/uartfix/sim_orig \
//       derived/uartfix/tb_uart_glitch_fix.v rtl/reed_uart.v
//   vvp derived/uartfix/sim_orig

module uart_fix_suite #(parameter integer CLKS_PER_BIT = 104) (
    input  wire start,
    output reg  done
);
    localparam integer CENTER    = CLKS_PER_BIT / 2;
    localparam integer PUSH_TICK = 4 + CENTER + 9 * CLKS_PER_BIT;

    reg clk = 1'b0, rst = 1'b1, rx = 1'b1, rx_pop = 1'b0, clear_error = 1'b0;
    wire tx, tx_ready, rx_valid, rx_error;
    wire [7:0] rx_data;
    reg  [7:0] got_b;
    integer i, g_clk;

    reed_uart #(.CLKS_PER_BIT(CLKS_PER_BIT)) dut (
        .clk(clk), .rst(rst), .rx(rx), .tx(tx),
        .tx_valid(1'b0), .tx_data(8'h00), .tx_ready(tx_ready),
        .rx_valid(rx_valid), .rx_data(rx_data), .rx_pop(rx_pop),
        .rx_error(rx_error), .clear_error(clear_error)
    );

    task tick;
        input i_rst, i_rx, i_pop, i_clr;
        begin
            rst = i_rst; rx = i_rx; rx_pop = i_pop; clear_error = i_clr;
            #5 clk = 1'b1;
            #1;
            #4 clk = 1'b0;
        end
    endtask

    task reset_uart;
        input rx_init;
        integer k;
        begin
            for (k = 0; k < 4; k = k + 1) tick(1'b1, rx_init, 1'b0, 1'b0);
            for (k = 0; k < 4; k = k + 1) tick(1'b0, rx_init, 1'b0, 1'b0);
        end
    endtask

    task send_frame_opts;
        input [7:0]   payload;
        input integer bit_clks;
        input         stop_bit;
        input integer g_bit;    // -1=none, 0=start, 1..8=data[0..7], 9=stop
        input integer g_pos;    // 1..bit_clks
        input integer pop_tick; // 0=none, else 1-based tick to pulse rx_pop
        integer bidx, k, t;
        reg lvl, do_pop;
        begin
            t = 0;
            for (k = 1; k <= bit_clks; k = k + 1) begin
                t = t + 1;
                lvl = (g_bit == 0 && k == g_pos) ? 1'b1 : 1'b0;
                do_pop = (pop_tick != 0 && t == pop_tick);
                tick(1'b0, lvl, do_pop, 1'b0);
            end
            for (bidx = 0; bidx < 8; bidx = bidx + 1) begin
                for (k = 1; k <= bit_clks; k = k + 1) begin
                    t = t + 1;
                    lvl = payload[bidx];
                    if (g_bit == (bidx + 1) && k == g_pos) lvl = ~lvl;
                    do_pop = (pop_tick != 0 && t == pop_tick);
                    tick(1'b0, lvl, do_pop, 1'b0);
                end
            end
            for (k = 1; k <= bit_clks; k = k + 1) begin
                t = t + 1;
                lvl = (g_bit == 9 && k == g_pos) ? ~stop_bit : stop_bit;
                do_pop = (pop_tick != 0 && t == pop_tick);
                tick(1'b0, lvl, do_pop, 1'b0);
            end
        end
    endtask

    task send_frame;
        input [7:0]   payload;
        input integer g_bit;
        input integer g_pos;
        begin
            send_frame_opts(payload, CLKS_PER_BIT, 1'b1, g_bit, g_pos, 0);
        end
    endtask

    task idle_clks;
        input integer count;
        integer k;
        begin
            for (k = 0; k < count; k = k + 1) tick(1'b0, 1'b1, 1'b0, 1'b0);
        end
    endtask

    task send_false_low;
        input integer low_clks;
        input integer high_clks;
        integer k;
        begin
            for (k = 0; k < low_clks; k = k + 1) tick(1'b0, 1'b0, 1'b0, 1'b0);
            for (k = 0; k < high_clks; k = k + 1) tick(1'b0, 1'b1, 1'b0, 1'b0);
        end
    endtask

    task pop_one;
        output [7:0] out_b;
        begin
            if (rx_valid !== 1'b1)
                $fatal(1, "FAIL[CPB=%0d]: expected rx_valid=1", CLKS_PER_BIT);
            out_b = rx_data;
            tick(1'b0, 1'b1, 1'b1, 1'b0);
        end
    endtask

    task check_full_fifo_phase;
        input [7:0]   new_byte;
        input integer g_bit;
        input integer g_pos;
        integer k;
        begin
            reset_uart(1'b1);
            for (k = 0; k < 16; k = k + 1) begin
                send_frame(8'h10 + k[7:0], -1, 0);
            end
            idle_clks(4);
            if (rx_error !== 1'b0)
                $fatal(1, "FAIL[CPB=%0d]: unexpected error filling 16-byte FIFO", CLKS_PER_BIT);
            send_frame_opts(new_byte, CLKS_PER_BIT, 1'b1, g_bit, g_pos, PUSH_TICK);
            idle_clks(4);
            if (rx_error !== 1'b0)
                $fatal(1, "FAIL[CPB=%0d]: PUSH_TICK phase mismatch (g_bit=%0d g_pos=%0d)",
                       CLKS_PER_BIT, g_bit, g_pos);
            for (k = 1; k < 16; k = k + 1) begin
                pop_one(got_b);
                if (got_b !== (8'h10 + k[7:0]))
                    $fatal(1, "FAIL[CPB=%0d]: FIFO order got=0x%02x exp=0x%02x",
                           CLKS_PER_BIT, got_b, 8'h10 + k[7:0]);
            end
            pop_one(got_b);
            if (got_b !== new_byte || rx_valid !== 1'b0 || rx_error !== 1'b0)
                $fatal(1, "FAIL[CPB=%0d]: FIFO tail got=0x%02x exp=0x%02x",
                       CLKS_PER_BIT, got_b, new_byte);
        end
    endtask

    initial begin
        done = 1'b0;
        wait (start === 1'b1);

        // 1. Reset under break (rx=0) must hold wait_high=1 without false framing or error.
        reset_uart(1'b0);
        for (i = 0; i < 2 * CLKS_PER_BIT; i = i + 1) tick(1'b0, 1'b0, 1'b0, 1'b0);
        if (rx_valid !== 1'b0 || rx_error !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d]: false activity under break", CLKS_PER_BIT);
        idle_clks(4);
        send_frame(8'hA5, -1, 0);
        idle_clks(CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'hA5 || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d]: post-break recovery got=0x%02x err=%b",
                   CLKS_PER_BIT, got_b, rx_error);

        // 2. Positive controls: 1-clock glitch at data midpoint, stop midpoint, start CENTER+2.
        send_frame(8'hAA, 4, CENTER + 1);
        idle_clks(CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'hAA || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d]: data midpoint voter failed got=0x%02x", CLKS_PER_BIT, got_b);

        send_frame(8'hAA, 9, CENTER + 1);
        idle_clks(CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'hAA || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d]: stop midpoint voter failed got=0x%02x", CLKS_PER_BIT, got_b);

        send_frame(8'hAA, 0, CENTER + 2);
        idle_clks(CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'hAA || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d]: start clock CENTER+2 failed got=0x%02x", CLKS_PER_BIT, got_b);
        $display("PASS[CPB=%0d] controls: break recovery & data/stop/start(CENTER+2) glitches",
                 CLKS_PER_BIT);

        // 3. Repro replay: start-bit 1-clock HIGH glitch at CENTER+1 on 0xAA + idle -> must be 0xAA, err=0.
        send_frame(8'hAA, 0, CENTER + 1);
        idle_clks(2 * CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'hAA || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d] start_glitch_0xAA: sent=0xAA got=0x%02x err=%b valid=%b",
                   CLKS_PER_BIT, got_b, rx_error, rx_valid);
        $display("PASS[CPB=%0d] start_glitch_0xAA: sent=0xAA got=0x%02x rx_error=%b",
                 CLKS_PER_BIT, got_b, rx_error);

        // 4. Repro replay: start-bit 1-clock HIGH glitch at CENTER+1 on 0x55 + idle -> must be 0x55, err=0.
        send_frame(8'h55, 0, CENTER + 1);
        idle_clks(3 * CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'h55 || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d] start_glitch_0x55: sent=0x55 got=0x%02x err=%b valid=%b",
                   CLKS_PER_BIT, got_b, rx_error, rx_valid);
        $display("PASS[CPB=%0d] start_glitch_0x55: sent=0x55 got=0x%02x rx_error=%b",
                 CLKS_PER_BIT, got_b, rx_error);

        // 5. Repro replay: start-bit glitch at CENTER+1 on 0xAA + back-to-back 0x33 -> both valid, err=0.
        reset_uart(1'b1);
        send_frame(8'hAA, 0, CENTER + 1);
        send_frame(8'h33, -1, 0);
        idle_clks(2 * CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'hAA || rx_error !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d] b2b byte0: got=0x%02x err=%b", CLKS_PER_BIT, got_b, rx_error);
        pop_one(got_b);
        if (got_b !== 8'h33 || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d] b2b byte1: got=0x%02x err=%b", CLKS_PER_BIT, got_b, rx_error);
        $display("PASS[CPB=%0d] start_glitch_b2b: got=0xAA,0x33 rx_error=%b", CLKS_PER_BIT, rx_error);

        // 6. Exhaustive sweep across ALL 1-clock start-bit glitch positions g_clk = 1..CLKS_PER_BIT.
        for (g_clk = 1; g_clk <= CLKS_PER_BIT; g_clk = g_clk + 1) begin
            send_frame(8'hAA, 0, g_clk);
            idle_clks(2 * CLKS_PER_BIT);
            pop_one(got_b);
            if (got_b !== 8'hAA || rx_error !== 1'b0 || rx_valid !== 1'b0)
                $fatal(1, "FAIL[CPB=%0d] sweep 0xAA g_clk=%0d got=0x%02x err=%b",
                       CLKS_PER_BIT, g_clk, got_b, rx_error);

            send_frame(8'h55, 0, g_clk);
            idle_clks(2 * CLKS_PER_BIT);
            pop_one(got_b);
            if (got_b !== 8'h55 || rx_error !== 1'b0 || rx_valid !== 1'b0)
                $fatal(1, "FAIL[CPB=%0d] sweep 0x55 g_clk=%0d got=0x%02x err=%b",
                       CLKS_PER_BIT, g_clk, got_b, rx_error);

            send_frame(8'hAA, 0, g_clk);
            send_frame(8'h33, -1, 0);
            idle_clks(2 * CLKS_PER_BIT);
            pop_one(got_b);
            if (got_b !== 8'hAA || rx_error !== 1'b0)
                $fatal(1, "FAIL[CPB=%0d] sweep b2b0 g_clk=%0d got=0x%02x err=%b",
                       CLKS_PER_BIT, g_clk, got_b, rx_error);
            pop_one(got_b);
            if (got_b !== 8'h33 || rx_error !== 1'b0 || rx_valid !== 1'b0)
                $fatal(1, "FAIL[CPB=%0d] sweep b2b1 g_clk=%0d got=0x%02x err=%b",
                       CLKS_PER_BIT, g_clk, got_b, rx_error);
        end
        $display("PASS[CPB=%0d] exhaustive_start_glitch_sweep: g_clk=1..%0d (0xAA, 0x55, b2b)",
                 CLKS_PER_BIT, CLKS_PER_BIT);

        // 7. False low pulse before a real frame (W=1,2,CENTER-1,CENTER with G=2; plus W=1,G=1).
        send_false_low(1, 2);
        send_frame(8'h6E, -1, 0);
        idle_clks(CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'h6E || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d] false_low(1,2) got=0x%02x err=%b", CLKS_PER_BIT, got_b, rx_error);

        send_false_low(2, 2);
        send_frame(8'h91, -1, 0);
        idle_clks(CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'h91 || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d] false_low(2,2) got=0x%02x err=%b", CLKS_PER_BIT, got_b, rx_error);

        send_false_low(CENTER - 1, 2);
        send_frame(8'hC3, -1, 0);
        idle_clks(CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'hC3 || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d] false_low(CENTER-1,2) got=0x%02x err=%b", CLKS_PER_BIT, got_b, rx_error);

        // W=CENTER, G=2 specifically exercises `else if (rx_bit == 0 && voted)` at rx_timer == 0.
        send_false_low(CENTER, 2);
        send_frame(8'h3C, -1, 0);
        idle_clks(CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'h3C || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d] false_low(CENTER,2) got=0x%02x err=%b", CLKS_PER_BIT, got_b, rx_error);

        send_false_low(1, 1);
        send_frame(8'h5A, -1, 0);
        idle_clks(CLKS_PER_BIT);
        pop_one(got_b);
        if (got_b !== 8'h5A || rx_error !== 1'b0 || rx_valid !== 1'b0)
            $fatal(1, "FAIL[CPB=%0d] false_low(1,1) got=0x%02x err=%b", CLKS_PER_BIT, got_b, rx_error);
        $display("PASS[CPB=%0d] false_low_pulses: W=1,2,CENTER-1,CENTER (G=2) & (1,1)", CLKS_PER_BIT);

        // 8. Exact PUSH_TICK phase preservation under full 16-byte FIFO concurrent push/pop
        //    for clean frame, g_clk=2, and g_clk=CENTER+1 (proves exact 0-clock phase shift).
        check_full_fifo_phase(8'hB0, -1, 0);
        check_full_fifo_phase(8'hB1,  0, 2);
        check_full_fifo_phase(8'hB2,  0, CENTER + 1);
        $display("PASS[CPB=%0d] exact_push_phase: clean, g_clk=2, g_clk=CENTER+1 at tick %0d",
                 CLKS_PER_BIT, PUSH_TICK);

        done = 1'b1;
    end
endmodule

module tb_uart_glitch_fix;
    reg start_104 = 1'b0, start_8 = 1'b0;
    wire done_104, done_8;

    uart_fix_suite #(.CLKS_PER_BIT(104)) u_104 (.start(start_104), .done(done_104));
    uart_fix_suite #(.CLKS_PER_BIT(8))   u_8   (.start(start_8),   .done(done_8));

    initial begin
        #1 start_104 = 1'b1;
        wait (done_104 === 1'b1);
        start_8 = 1'b1;
        wait (done_8 === 1'b1);
        $display("PASS ALL UART START-GLITCH FIX SUITES (CLKS_PER_BIT=104 & 8)");
        $finish;
    end
endmodule
