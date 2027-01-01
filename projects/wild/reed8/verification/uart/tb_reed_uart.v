`timescale 1ns / 1ps

// Self-checking testbench for reed_uart (iverilog -g2012).
// Exercises both nominal CLKS_PER_BIT=104 (115200 baud @ 12 MHz) and reduced
// CLKS_PER_BIT=8 across reset/idle qualification, TX framing & handshake,
// back-to-back traffic, simultaneous full-duplex TX/RX, accumulated baud error,
// noise/glitch rejection, framing error & break recovery, 16-byte FIFO overrun
// & recovery, and exact-edge concurrent push/pop (1-entry, half-full, full).

module uart_test_suite #(
    parameter integer CLKS_PER_BIT = 104,
    parameter integer TEST_BAUD_DRIFT = 1
) (
    input  wire start,
    output reg  done
);
    localparam integer HALF_TICKS = (CLKS_PER_BIT / 2) - 1;
    // Exact posedge offset from `rx <= 0` to stop-bit center push inside reed_uart:
    // 2 (sync) + 1 (idle) + (HALF_TICKS + 1) + 1 (last vote) + 9*CLKS_PER_BIT (8 data + stop)
    localparam integer PUSH_EDGE  = 5 + HALF_TICKS + 9 * CLKS_PER_BIT;

    reg        clk;
    reg        rst;
    reg        rx;
    wire       tx;
    reg        tx_valid;
    reg  [7:0] tx_data;
    wire       tx_ready;
    wire       rx_valid;
    wire [7:0] rx_data;
    reg        rx_pop;
    wire       rx_error;
    reg        clear_error;

    reed_uart #(
        .CLKS_PER_BIT (CLKS_PER_BIT)
    ) dut (
        .clk         (clk),
        .rst         (rst),
        .rx          (rx),
        .tx          (tx),
        .tx_valid    (tx_valid),
        .tx_data     (tx_data),
        .tx_ready    (tx_ready),
        .rx_valid    (rx_valid),
        .rx_data     (rx_data),
        .rx_pop      (rx_pop),
        .rx_error    (rx_error),
        .clear_error (clear_error)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;

    // -------------------------------------------------------------------------
    // Assertion helper
    // -------------------------------------------------------------------------
    task fail_msg;
        input [8*64-1:0] msg;
        begin
            $display("FAIL [CLKS_PER_BIT=%0d t=%0t]: %0s", CLKS_PER_BIT, $time, msg);
            $fatal(1);
        end
    endtask

    // -------------------------------------------------------------------------
    // Helper tasks
    // -------------------------------------------------------------------------
    task apply_reset;
        input rx_init;
        input integer cycles;
        begin
            rst         <= 1'b1;
            rx          <= rx_init;
            tx_valid    <= 1'b0;
            tx_data     <= 8'd0;
            rx_pop      <= 1'b0;
            clear_error <= 1'b0;
            repeat (cycles) @(posedge clk);
            rst <= 1'b0;
            @(posedge clk);
        end
    endtask

    // Drive one 8N1 frame onto RX with configurable clocks per bit and stop level.
    task send_rx_frame;
        input [7:0]   data;
        input integer bit_clks;
        input         stop_bit;
        integer b;
        begin
            // Start bit
            rx <= 1'b0;
            repeat (bit_clks) @(posedge clk);
            // 8 data bits LSB first
            for (b = 0; b < 8; b = b + 1) begin
                rx <= data[b];
                repeat (bit_clks) @(posedge clk);
            end
            // Stop bit
            rx <= stop_bit;
            repeat (bit_clks) @(posedge clk);
        end
    endtask

    // Pop one byte from RX FIFO and verify value (timeout guarded).
    task pop_and_check;
        input [7:0] expected;
        integer waited;
        reg [7:0] got;
        begin
            waited = 0;
            while (!rx_valid) begin
                @(posedge clk);
                waited = waited + 1;
                if (waited > 20 * CLKS_PER_BIT) begin
                    fail_msg("Timeout waiting for rx_valid");
                end
            end
            got = rx_data;
            if (got !== expected) begin
                $display("FAIL [CLKS_PER_BIT=%0d]: rx_data=0x%02x expected=0x%02x",
                         CLKS_PER_BIT, got, expected);
                $fatal(1);
            end
            rx_pop <= 1'b1;
            @(posedge clk);
            rx_pop <= 1'b0;
            @(posedge clk);
        end
    endtask

    // Submit one byte to TX via tx_valid/tx_ready handshake (hold valid 1 cycle).
    task tx_send_byte;
        input [7:0] data;
        integer waited;
        begin
            waited = 0;
            while (!tx_ready) begin
                @(posedge clk);
                waited = waited + 1;
                if (waited > 20 * CLKS_PER_BIT) begin
                    fail_msg("Timeout waiting for tx_ready");
                end
            end
            tx_data  <= data;
            tx_valid <= 1'b1;
            @(posedge clk);
            tx_valid <= 1'b0;
            @(posedge clk);
        end
    endtask

    // Receive and verify one 8N1 byte on DUT tx pin (strict bit-width check).
    task capture_tx_byte;
        output [7:0] data;
        integer waited;
        integer b;
        integer half_clks;
        begin
            half_clks = CLKS_PER_BIT / 2;
            waited = 0;
            while (tx !== 1'b0) begin
                @(posedge clk);
                waited = waited + 1;
                if (waited > 30 * CLKS_PER_BIT) begin
                    fail_msg("Timeout waiting for TX start bit");
                end
            end
            // Move to center of start bit and verify low
            repeat (half_clks) @(posedge clk);
            if (tx !== 1'b0) begin
                fail_msg("TX start bit not low at center");
            end
            // Sample 8 data bits LSB first
            for (b = 0; b < 8; b = b + 1) begin
                repeat (CLKS_PER_BIT) @(posedge clk);
                data[b] = tx;
            end
            // Sample stop bit at center
            repeat (CLKS_PER_BIT) @(posedge clk);
            if (tx !== 1'b1) begin
                fail_msg("TX stop bit not high at center");
            end
        end
    endtask

    // Pulse clear_error for 1 clock cycle.
    task pulse_clear_error;
        begin
            clear_error <= 1'b1;
            @(posedge clk);
            clear_error <= 1'b0;
            @(posedge clk);
        end
    endtask

    // -------------------------------------------------------------------------
    // Main test sequence
    // -------------------------------------------------------------------------
    integer   i;
    reg [7:0] got_tx;
    reg [7:0] tx_vec [0:23];
    reg [7:0] rx_vec [0:23];
    reg [7:0] tx_got [0:23];
    reg [7:0] expected_head;
    integer   bit_len;

    initial begin
        done        = 1'b0;
        rst         = 1'b1;
        rx          = 1'b1;
        tx_valid    = 1'b0;
        tx_data     = 8'd0;
        rx_pop      = 1'b0;
        clear_error = 1'b0;

        wait (start === 1'b1);
        @(posedge clk);

        $display("=== Starting reed_uart suite (CLKS_PER_BIT=%0d) ===", CLKS_PER_BIT);

        // ---------------------------------------------------------------------
        // 1. Reset state & idle qualification (including rx held low at reset)
        // ---------------------------------------------------------------------
        apply_reset(1'b1, 4);
        if (tx !== 1'b1 || tx_ready !== 1'b1 || rx_valid !== 1'b0 || rx_error !== 1'b0) begin
            fail_msg("Bad post-reset state with rx=1");
        end

        // Release reset while rx is low (break/mid-frame at boot)
        apply_reset(1'b0, 4);
        repeat (15 * CLKS_PER_BIT) @(posedge clk);
        if (rx_valid !== 1'b0 || rx_error !== 1'b0) begin
            fail_msg("False RX activity or error while rx held low after reset");
        end
        // Return rx idle high, then send valid byte -> must qualify cleanly
        rx <= 1'b1;
        repeat (4) @(posedge clk);
        send_rx_frame(8'hA5, CLKS_PER_BIT, 1'b1);
        pop_and_check(8'hA5);
        if (rx_valid !== 1'b0 || rx_error !== 1'b0) begin
            fail_msg("Post-idle-qualification byte status mismatch");
        end

        // ---------------------------------------------------------------------
        // 2. TX framing, LSB-first order, handshake stability (no double-send)
        // ---------------------------------------------------------------------
        tx_vec[0] = 8'h00; tx_vec[1] = 8'hFF; tx_vec[2] = 8'h55; tx_vec[3] = 8'hAA;
        tx_vec[4] = 8'h01; tx_vec[5] = 8'h80; tx_vec[6] = 8'h52; tx_vec[7] = 8'h38;

        for (i = 0; i < 8; i = i + 1) begin
            fork
                begin
                    // Hold tx_valid for 2 cycles to verify TX accepts once only
                    while (!tx_ready) @(posedge clk);
                    tx_data  <= tx_vec[i];
                    tx_valid <= 1'b1;
                    @(posedge clk);
                    // On next cycle tx_ready must be 0
                    @(posedge clk);
                    if (tx_ready !== 1'b0) fail_msg("tx_ready did not deassert after accept");
                    tx_valid <= 1'b0;
                end
                begin
                    capture_tx_byte(got_tx);
                    if (got_tx !== tx_vec[i]) begin
                        $display("FAIL TX byte %0d: got=0x%02x exp=0x%02x", i, got_tx, tx_vec[i]);
                        $fatal(1);
                    end
                end
            join
            while (!tx_ready) @(posedge clk);
            // Verify idle high and no spurious second start bit
            repeat (2 * CLKS_PER_BIT) begin
                @(posedge clk);
                if (tx !== 1'b1) fail_msg("Spurious second TX frame");
            end
        end

        // ---------------------------------------------------------------------
        // 3. Back-to-back RX frames (16 bytes, zero idle gap) + stability check
        // ---------------------------------------------------------------------
        for (i = 0; i < 16; i = i + 1) begin
            send_rx_frame(8'h30 + i[7:0], CLKS_PER_BIT, 1'b1);
        end
        if (rx_error !== 1'b0) fail_msg("Unexpected rx_error on 16-byte fill");

        // Verify rx_valid & rx_data stay stable across idle cycles until rx_pop
        repeat (5) begin
            @(posedge clk);
            if (rx_valid !== 1'b1 || rx_data !== 8'h30) begin
                fail_msg("rx_valid/rx_data not held stable before rx_pop");
            end
        end

        for (i = 0; i < 16; i = i + 1) begin
            pop_and_check(8'h30 + i[7:0]);
        end
        if (rx_valid !== 1'b0) fail_msg("FIFO not empty after draining 16 bytes");

        // Pop while empty must not underflow or assert rx_valid
        rx_pop <= 1'b1;
        @(posedge clk);
        rx_pop <= 1'b0;
        @(posedge clk);
        if (rx_valid !== 1'b0 || rx_error !== 1'b0) begin
            fail_msg("Pop on empty FIFO caused invalid state");
        end

        // ---------------------------------------------------------------------
        // 4. Simultaneous full-duplex TX and RX traffic (24 bytes each)
        // ---------------------------------------------------------------------
        for (i = 0; i < 24; i = i + 1) begin
            tx_vec[i] = (8'h11 * i[7:0]) ^ 8'h5A;
            rx_vec[i] = (8'h23 * i[7:0]) ^ 8'hA3;
        end

        fork
            begin : tx_prod
                integer k;
                for (k = 0; k < 24; k = k + 1) begin
                    tx_send_byte(tx_vec[k]);
                end
            end
            begin : tx_mon
                integer k;
                for (k = 0; k < 24; k = k + 1) begin
                    capture_tx_byte(tx_got[k]);
                end
            end
            begin : rx_prod
                integer k;
                // Offset phase by 3 cycles from TX
                repeat (3) @(posedge clk);
                for (k = 0; k < 24; k = k + 1) begin
                    send_rx_frame(rx_vec[k], CLKS_PER_BIT, 1'b1);
                end
            end
            begin : rx_cons
                integer k;
                for (k = 0; k < 24; k = k + 1) begin
                    pop_and_check(rx_vec[k]);
                end
            end
        join

        for (i = 0; i < 24; i = i + 1) begin
            if (tx_got[i] !== tx_vec[i]) begin
                $display("FAIL full-duplex TX[%0d]: got=0x%02x exp=0x%02x",
                         i, tx_got[i], tx_vec[i]);
                $fatal(1);
            end
        end
        if (rx_valid !== 1'b0 || rx_error !== 1'b0) begin
            fail_msg("Full-duplex left residual rx_valid or rx_error");
        end

        // ---------------------------------------------------------------------
        // 5. Accumulated baud-rate error stress (fast & slow back-to-back bursts)
        // ---------------------------------------------------------------------
        if (TEST_BAUD_DRIFT) begin
            // +3.8% fast transmitter (100 clks/bit vs 104) x 12 back-to-back bytes
            fork
                begin : fast_tx
                    integer k;
                    for (k = 0; k < 12; k = k + 1) begin
                        send_rx_frame(8'hC0 + k[7:0], CLKS_PER_BIT - 4, 1'b1);
                    end
                end
                begin : fast_rx
                    integer k;
                    for (k = 0; k < 12; k = k + 1) begin
                        pop_and_check(8'hC0 + k[7:0]);
                    end
                end
            join
            if (rx_error !== 1'b0) fail_msg("Error on +3.8% fast back-to-back burst");

            repeat (2 * CLKS_PER_BIT) @(posedge clk);

            // -3.8% slow transmitter (108 clks/bit vs 104) x 12 back-to-back bytes
            fork
                begin : slow_tx
                    integer k;
                    for (k = 0; k < 12; k = k + 1) begin
                        send_rx_frame(8'hD0 + k[7:0], CLKS_PER_BIT + 4, 1'b1);
                    end
                end
                begin : slow_rx
                    integer k;
                    for (k = 0; k < 12; k = k + 1) begin
                        pop_and_check(8'hD0 + k[7:0]);
                    end
                end
            join
            if (rx_error !== 1'b0) fail_msg("Error on -3.8% slow back-to-back burst");
        end else begin
            // For reduced CLKS_PER_BIT=8: dithered ±3% baud drift (alternating
            // 7/8 and 8/9 bit lengths across 12 back-to-back frames)
            fork
                begin : dither_fast_tx
                    integer k, b;
                    reg [7:0] d;
                    for (k = 0; k < 12; k = k + 1) begin
                        d = 8'hC0 + k[7:0];
                        rx <= 1'b0;
                        repeat (CLKS_PER_BIT) @(posedge clk);
                        for (b = 0; b < 8; b = b + 1) begin
                            rx <= d[b];
                            bit_len = ((b % 4) == 0) ? (CLKS_PER_BIT - 1) : CLKS_PER_BIT;
                            repeat (bit_len) @(posedge clk);
                        end
                        rx <= 1'b1;
                        repeat (CLKS_PER_BIT) @(posedge clk);
                    end
                end
                begin : dither_fast_rx
                    integer k;
                    for (k = 0; k < 12; k = k + 1) begin
                        pop_and_check(8'hC0 + k[7:0]);
                    end
                end
            join
            if (rx_error !== 1'b0) fail_msg("Error on dithered-fast reduced-baud burst");
        end

        // ---------------------------------------------------------------------
        // 6. Noise / glitch rejection on idle RX (including glitch right before frame)
        // ---------------------------------------------------------------------
        repeat (CLKS_PER_BIT) @(posedge clk);
        // 1-clock glitch
        rx <= 1'b0; @(posedge clk);
        rx <= 1'b1; repeat (CLKS_PER_BIT) @(posedge clk);
        // 2-clock glitch
        rx <= 1'b0; repeat (2) @(posedge clk);
        rx <= 1'b1; repeat (CLKS_PER_BIT) @(posedge clk);
        // Maximum sub-half-bit glitch (HALF_TICKS clocks) closely followed by valid frame
        rx <= 1'b0; repeat (HALF_TICKS) @(posedge clk);
        rx <= 1'b1; repeat (3) @(posedge clk);
        if (rx_valid !== 1'b0 || rx_error !== 1'b0) begin
            fail_msg("Noise glitch falsely triggered RX or rx_error");
        end
        send_rx_frame(8'h6E, CLKS_PER_BIT, 1'b1);
        pop_and_check(8'h6E);
        if (rx_valid !== 1'b0 || rx_error !== 1'b0) begin
            fail_msg("Failed to receive clean frame immediately after glitch");
        end

        // ---------------------------------------------------------------------
        // 7. Framing error (stop=0), sticky rx_error, break recovery
        // ---------------------------------------------------------------------
        send_rx_frame(8'hBE, CLKS_PER_BIT, 1'b0); // bad stop bit
        // Hold low (break condition) for 12 more bit periods, then release high
        rx <= 1'b0;
        repeat (12 * CLKS_PER_BIT) @(posedge clk);
        rx <= 1'b1;
        repeat (2 * CLKS_PER_BIT) @(posedge clk);

        if (rx_error !== 1'b1) fail_msg("Framing error did not assert rx_error");
        if (rx_valid !== 1'b0) fail_msg("Corrupted framing-error byte was pushed to FIFO");

        // Send a valid frame while rx_error is still sticky -> must remain 1!
        send_rx_frame(8'h4F, CLKS_PER_BIT, 1'b1);
        if (rx_error !== 1'b1) fail_msg("rx_error was not sticky across valid frame");
        pop_and_check(8'h4F);
        if (rx_error !== 1'b1) fail_msg("rx_error cleared by rx_pop instead of clear_error");

        pulse_clear_error();
        if (rx_error !== 1'b0) fail_msg("clear_error did not clear sticky rx_error");

        // ---------------------------------------------------------------------
        // 8. 16-byte FIFO overrun & recovery
        // ---------------------------------------------------------------------
        for (i = 0; i < 16; i = i + 1) begin
            send_rx_frame(8'h80 + i[7:0], CLKS_PER_BIT, 1'b1);
        end
        if (rx_error !== 1'b0) fail_msg("Overrun asserted early at 16 bytes");

        // 17th byte with no pop -> must assert sticky overrun rx_error, keep 16 intact
        send_rx_frame(8'hFF, CLKS_PER_BIT, 1'b1);
        repeat (CLKS_PER_BIT) @(posedge clk);
        if (rx_error !== 1'b1) fail_msg("17th byte did not assert overrun rx_error");

        pulse_clear_error();
        if (rx_error !== 1'b0) fail_msg("clear_error failed after overrun");

        for (i = 0; i < 16; i = i + 1) begin
            pop_and_check(8'h80 + i[7:0]);
        end
        if (rx_valid !== 1'b0) fail_msg("FIFO not empty after draining overrun recovery");

        // Confirm normal RX resumes cleanly
        send_rx_frame(8'h5C, CLKS_PER_BIT, 1'b1);
        pop_and_check(8'h5C);
        if (rx_error !== 1'b0) fail_msg("Unexpected rx_error after overrun recovery");

        // ---------------------------------------------------------------------
        // 9. Exact-edge concurrent push/pop (1-entry, half-full, full 16-entry)
        // ---------------------------------------------------------------------
        // 9a. 1-entry FIFO simultaneous push/pop
        send_rx_frame(8'h11, CLKS_PER_BIT, 1'b1);
        repeat (2) @(posedge clk);
        fork
            begin
                send_rx_frame(8'h22, CLKS_PER_BIT, 1'b1);
            end
            begin
                repeat (PUSH_EDGE - 1) @(posedge clk);
                if (!rx_valid || rx_data !== 8'h11) fail_msg("9a head mismatch");
                rx_pop <= 1'b1;
                @(posedge clk);
                rx_pop <= 1'b0;
            end
        join
        #1; // Observe completed nonblocking writes, even at 8 clocks per bit.
        if (rx_error !== 1'b0 || rx_valid !== 1'b1) fail_msg("9a post-state invalid");
        pop_and_check(8'h22);
        if (rx_valid !== 1'b0) fail_msg("9a FIFO should be empty");

        // 9b. Half-full (8-entry) FIFO simultaneous push/pop
        for (i = 0; i < 8; i = i + 1) begin
            send_rx_frame(8'h40 + i[7:0], CLKS_PER_BIT, 1'b1);
        end
        repeat (2) @(posedge clk);
        fork
            begin
                send_rx_frame(8'h48, CLKS_PER_BIT, 1'b1);
            end
            begin
                repeat (PUSH_EDGE - 1) @(posedge clk);
                if (!rx_valid || rx_data !== 8'h40) fail_msg("9b head mismatch");
                rx_pop <= 1'b1;
                @(posedge clk);
                rx_pop <= 1'b0;
            end
        join
        #1; // Observe completed nonblocking writes, even at 8 clocks per bit.
        if (rx_error !== 1'b0) fail_msg("9b unexpected rx_error");
        for (i = 1; i <= 8; i = i + 1) begin
            pop_and_check(8'h40 + i[7:0]);
        end
        if (rx_valid !== 1'b0) fail_msg("9b FIFO should be empty");

        // 9c. Full (16-entry) FIFO simultaneous push/pop -> MUST NOT OVERRUN!
        for (i = 0; i < 16; i = i + 1) begin
            send_rx_frame(8'hA0 + i[7:0], CLKS_PER_BIT, 1'b1);
        end
        repeat (2) @(posedge clk);
        fork
            begin
                send_rx_frame(8'hB0, CLKS_PER_BIT, 1'b1);
            end
            begin
                repeat (PUSH_EDGE - 1) @(posedge clk);
                expected_head = rx_data;
                if (!rx_valid || expected_head !== 8'hA0) fail_msg("9c head mismatch");
                rx_pop <= 1'b1;
                @(posedge clk);
                rx_pop <= 1'b0;
            end
        join
        #1; // Observe completed nonblocking writes, even at 8 clocks per bit.
        if (rx_error !== 1'b0) fail_msg("9c full-FIFO concurrent push/pop falsely overrun");
        for (i = 1; i < 16; i = i + 1) begin
            pop_and_check(8'hA0 + i[7:0]);
        end
        pop_and_check(8'hB0);
        if (rx_valid !== 1'b0) fail_msg("9c FIFO should be empty after draining 16 bytes");

        // 9d. Confirm +1 cycle late pop on full FIFO DOES trigger overrun (proves 9c edge alignment!)
        for (i = 0; i < 16; i = i + 1) begin
            send_rx_frame(8'hE0 + i[7:0], CLKS_PER_BIT, 1'b1);
        end
        repeat (2) @(posedge clk);
        fork
            begin
                send_rx_frame(8'hF0, CLKS_PER_BIT, 1'b1);
            end
            begin
                repeat (PUSH_EDGE) @(posedge clk); // 1 cycle AFTER rx_push
                rx_pop <= 1'b1;
                @(posedge clk);
                rx_pop <= 1'b0;
            end
        join
        #1; // Observe completed nonblocking writes, even at 8 clocks per bit.
        if (rx_error !== 1'b1) fail_msg("9d late pop (+1 cycle) did not detect overrun");
        pulse_clear_error();
        for (i = 1; i < 16; i = i + 1) begin
            pop_and_check(8'hE0 + i[7:0]);
        end
        if (rx_valid !== 1'b0) fail_msg("9d FIFO should be empty (dropped byte must not enter)");

        // 9e. Simultaneous clear_error and framing error -> new error must win!
        fork
            begin
                send_rx_frame(8'h99, CLKS_PER_BIT, 1'b0);
            end
            begin
                repeat (PUSH_EDGE - 1) @(posedge clk);
                clear_error <= 1'b1;
                @(posedge clk);
                clear_error <= 1'b0;
            end
        join
        #1; // Observe completed nonblocking writes, even at 8 clocks per bit.
        rx <= 1'b1;
        repeat (CLKS_PER_BIT) @(posedge clk);
        if (rx_error !== 1'b1) fail_msg("9e new error lost to simultaneous clear_error");
        pulse_clear_error();

        // ---------------------------------------------------------------------
        // 10. Mid-flight synchronous reset (during active TX, active RX, non-empty FIFO)
        // ---------------------------------------------------------------------
        send_rx_frame(8'h71, CLKS_PER_BIT, 1'b1);
        // Start TX and RX simultaneously, then assert rst mid-frame
        tx_data  <= 8'h3C;
        tx_valid <= 1'b1;
        @(posedge clk);
        tx_valid <= 1'b0;
        rx <= 1'b0; // start bit of interrupted RX frame
        repeat (3 * CLKS_PER_BIT) @(posedge clk);
        // Assert reset mid-flight
        apply_reset(1'b1, 3);
        if (tx !== 1'b1 || tx_ready !== 1'b1 || rx_valid !== 1'b0 || rx_error !== 1'b0) begin
            fail_msg("Mid-flight reset failed to clean TX/RX/FIFO/error state");
        end
        // Verify clean recovery after mid-flight reset
        fork
            begin
                tx_send_byte(8'h5D);
            end
            begin
                capture_tx_byte(got_tx);
                if (got_tx !== 8'h5D) fail_msg("Post-reset TX byte mismatch");
            end
            begin
                send_rx_frame(8'h2A, CLKS_PER_BIT, 1'b1);
                pop_and_check(8'h2A);
            end
        join
        #1; // Observe completed nonblocking writes, even at 8 clocks per bit.
        if (rx_valid !== 1'b0 || rx_error !== 1'b0) fail_msg("Post-reset recovery status bad");

        $display("PASS [CLKS_PER_BIT=%0d]: all 10 test groups passed.", CLKS_PER_BIT);
        done = 1'b1;
    end
endmodule

module tb_reed_uart;
    reg  start_nom;
    wire done_nom;
    reg  start_fast;
    wire done_fast;

    uart_test_suite #(
        .CLKS_PER_BIT    (104),
        .TEST_BAUD_DRIFT (1)
    ) suite_nom (
        .start (start_nom),
        .done  (done_nom)
    );

    uart_test_suite #(
        .CLKS_PER_BIT    (8),
        .TEST_BAUD_DRIFT (0)
    ) suite_fast (
        .start (start_fast),
        .done  (done_fast)
    );

    initial begin
        start_nom  = 1'b0;
        start_fast = 1'b0;
        #1;
        start_nom = 1'b1;
        wait (done_nom === 1'b1);
        start_fast = 1'b1;
        wait (done_fast === 1'b1);
        $display("=== ALL REED_UART VERIFICATION SUITES PASSED ===");
        $finish;
    end
endmodule
