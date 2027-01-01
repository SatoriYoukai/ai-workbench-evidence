`timescale 1ps / 1ps
`default_nettype none

// Reed 8 end-to-end serial-only system testbench.
// Instantiates reed_top exclusively through its documented external ports
// (no internal force, preload, or hierarchical peek).

module tb_system;

    localparam integer CLKS_PER_BIT    = 104;
    localparam [15:0]  RTC_DIV_M1      = 16'd23;   // 24 clocks/sample = 500 kHz at 12 MHz
    localparam integer RTC_CLKS_SAMPLE = 24;
    localparam [15:0]  RTC_PRE         = 16'd10;
    localparam integer RTC_MAX_SAMPLES = 1000;
    localparam [15:0]  SYNTH_DIV_M1    = 16'd11;   // 12 clocks/sample = 1 MHz at 12 MHz
    localparam integer SYNTH_CLKS      = 12;
    localparam integer SYNTH_COUNT     = 16;
    localparam [15:0]  SYNTH_COUNT_M1  = 16'd15;
    localparam [31:0]  SYNTH_COUNT_U32 = 32'd16;
    localparam [15:0]  SYNTH_PRE       = 16'd4;
    localparam integer RX_BYTE_TIMEOUT = 60000;

    localparam [8*22-1:0] EXPECT_IDENT = "REED8/1 12000000 65536";

    // Transaction tag IDs mirrored by verification/system/run.py
    localparam integer TAG_IDENT_INITIAL          = 1;
    localparam integer TAG_STATUS_IDLE            = 2;
    localparam integer TAG_READ_NOT_READY_IDLE    = 3;
    localparam integer TAG_BAD_CHECKSUM           = 4;
    localparam integer TAG_UNKNOWN_OP             = 5;
    localparam integer TAG_INVALID_PARAM_ARM_PRE  = 6;
    localparam integer TAG_INVALID_PARAM_EDGE_M0  = 7;
    localparam integer TAG_JUNK_PREFIX_RECOVERY   = 8;
    localparam integer TAG_FRAMING_ERR_RECOVERY   = 9;
    localparam integer TAG_RTC_ARM_EDGE           = 10;
    localparam integer TAG_RTC_POLL_STATUS        = 11;
    localparam integer TAG_RTC_READ               = 12;
    localparam integer TAG_BUSY_ARM               = 13;
    localparam integer TAG_BUSY_STATUS            = 14;
    localparam integer TAG_BUSY_REJECT_ARM        = 15;
    localparam integer TAG_BUSY_REJECT_EDGE       = 16;
    localparam integer TAG_BUSY_REJECT_READ       = 17;
    localparam integer TAG_BUSY_ABORT             = 18;
    localparam integer TAG_POST_ABORT_STATUS      = 19;
    localparam integer TAG_POST_ABORT_READ        = 20;
    localparam integer TAG_SECOND_ARM_LEVEL       = 21;
    localparam integer TAG_SECOND_POLL_STATUS     = 22;
    localparam integer TAG_SECOND_READ_1          = 23;
    localparam integer TAG_SECOND_READ_2          = 24;
    localparam integer TAG_SECOND_DISCARD         = 25;
    localparam integer TAG_POST_DISCARD_READ      = 26;

    // External DUT signals
    reg        clk;
    reg        btn_n;
    reg        uart_rx;
    wire       uart_tx;
    reg  [7:0] probes;
    wire       led_g_n;
    wire       led_r_n;

    // Simulation state and statistics
    reg [63:0] cycle_count;
    reg [63:0] max_cycles;
    integer    rtc_count;
    integer    boot_check;
    reg [15:0] rtc_count_m1;
    reg [31:0] rtc_count_u32;
    integer    log_fd;
    integer    total_host_tx_bytes;
    integer    total_dut_tx_bytes;
    integer    req_count;
    integer    resp_count;
    reg        boot_check_active;
    reg        sim_done;

    // Stimulus / expected data buffers
    reg [7:0]  rtc_mem   [0:RTC_MAX_SAMPLES-1];
    reg [7:0]  synth_mem [0:SYNTH_COUNT-1];

`ifdef MAPPED_NETLIST
    reed_top dut (
        .clk     (clk),
        .btn_n   (btn_n),
        .uart_rx (uart_rx),
        .uart_tx (uart_tx),
        .probes  (probes),
        .led_g_n (led_g_n),
        .led_r_n (led_r_n)
    );
`else
    reed_top #(
        .MEMFILE      ("firmware.hex"),
        .CLKS_PER_BIT (CLKS_PER_BIT)
    ) dut (
        .clk     (clk),
        .btn_n   (btn_n),
        .uart_rx (uart_rx),
        .uart_tx (uart_tx),
        .probes  (probes),
        .led_g_n (led_g_n),
        .led_r_n (led_r_n)
    );
`endif

    // Virtual 12 MHz clock (period = 83,333 ps alternating 41,667 / 41,666 ps)
    initial begin
        clk = 1'b0;
        forever begin
            #41667 clk = 1'b1;
            #41666 clk = 1'b0;
        end
    end

    task fail_sim;
        input [8*64-1:0] reason;
        begin
            sim_done = 1'b1;
            if (log_fd != 0) begin
                $fwrite(log_fd, "SIM_FAIL %0d %0s\n", cycle_count, reason);
                $fclose(log_fd);
                log_fd = 0;
            end
            $display("FAIL: %0s at cycle %0d", reason, cycle_count);
            $fatal(1, "System verification failed");
        end
    endtask

    // Continuous safety monitor: cycle counter, trap LED, unknowns, unsolicited boot TX, timeout
    always @(posedge clk) begin
        cycle_count <= cycle_count + 64'd1;

        if (!sim_done) begin
            if (cycle_count >= max_cycles) begin
                fail_sim("GLOBAL_TIMEOUT_EXCEEDED");
            end

            if (cycle_count >= 64'd256) begin
                if (uart_tx !== 1'b0 && uart_tx !== 1'b1) begin
                    fail_sim("UNKNOWN_ON_UART_TX");
                end
                if (led_g_n !== 1'b0 && led_g_n !== 1'b1) begin
                    fail_sim("UNKNOWN_ON_LED_G_N");
                end
                if (led_r_n !== 1'b0 && led_r_n !== 1'b1) begin
                    fail_sim("UNKNOWN_ON_LED_R_N");
                end
                if (led_r_n === 1'b0) begin
                    fail_sim("CPU_TRAP_DETECTED_ON_LED_R_N");
                end
                if (boot_check_active && uart_tx !== 1'b1) begin
                    fail_sim("UNSOLICITED_BOOT_UART_TRAFFIC");
                end
            end
        end
    end

    // Bit-accurate 8N1 UART transmitter (host -> DUT uart_rx)
    task uart_send_byte;
        input [7:0] tx_byte;
        input       bad_stop;
        integer bit_idx;
        begin
            uart_rx <= 1'b0;
            repeat (CLKS_PER_BIT) @(posedge clk);

            for (bit_idx = 0; bit_idx < 8; bit_idx = bit_idx + 1) begin
                uart_rx <= tx_byte[bit_idx];
                repeat (CLKS_PER_BIT) @(posedge clk);
            end

            uart_rx <= bad_stop ? 1'b0 : 1'b1;
            repeat (CLKS_PER_BIT) @(posedge clk);

            if (bad_stop) begin
                // Return line to idle high for 12 bit times so any UART RX re-syncs cleanly
                uart_rx <= 1'b1;
                repeat (12 * CLKS_PER_BIT) @(posedge clk);
            end

            total_host_tx_bytes = total_host_tx_bytes + 1;
        end
    endtask

    // Bit-accurate 8N1 UART receiver (DUT uart_tx -> host)
    task uart_recv_byte;
        output [7:0] rx_byte;
        integer wait_cnt;
        integer bit_idx;
        begin
            rx_byte  = 8'h00;
            wait_cnt = 0;

            while (uart_tx !== 1'b0) begin
                @(posedge clk);
                wait_cnt = wait_cnt + 1;
                if (wait_cnt > RX_BYTE_TIMEOUT) begin
                    fail_sim("UART_RX_TIMEOUT_WAITING_FOR_START_BIT");
                end
            end

            // Sample start bit center
            repeat (CLKS_PER_BIT / 2) @(posedge clk);
            if (uart_tx !== 1'b0) begin
                fail_sim("UART_TX_START_BIT_FRAMING_ERROR");
            end

            // Sample 8 data bits LSB first
            for (bit_idx = 0; bit_idx < 8; bit_idx = bit_idx + 1) begin
                repeat (CLKS_PER_BIT) @(posedge clk);
                if (uart_tx !== 1'b0 && uart_tx !== 1'b1) begin
                    fail_sim("UART_TX_DATA_BIT_UNKNOWN");
                end
                rx_byte[bit_idx] = uart_tx;
            end

            // Sample stop bit center
            repeat (CLKS_PER_BIT) @(posedge clk);
            if (uart_tx !== 1'b1) begin
                fail_sim("UART_TX_STOP_BIT_FRAMING_ERROR");
            end

            // Advance 1/4 bit time past stop center to stay clear of stop edge and ready for next start
            repeat (CLKS_PER_BIT / 4) @(posedge clk);
            total_dut_tx_bytes = total_dut_tx_bytes + 1;
        end
    endtask

    // Send a 13-byte Reed 8 request frame
    task send_req_frame;
        input integer tag_id;
        input [7:0]   op;
        input [15:0]  div_m1;
        input [15:0]  count_m1;
        input [15:0]  pre;
        input [7:0]   mask;
        input [7:0]   value;
        input         corrupt_ck;
        reg [7:0]     buf_req [0:12];
        reg [7:0]     ck_a;
        reg [7:0]     ck_b;
        reg [63:0]    start_cyc;
        integer       i;
        begin
            buf_req[0]  = 8'h52;
            buf_req[1]  = 8'h38;
            buf_req[2]  = op;
            buf_req[3]  = div_m1[7:0];
            buf_req[4]  = div_m1[15:8];
            buf_req[5]  = count_m1[7:0];
            buf_req[6]  = count_m1[15:8];
            buf_req[7]  = pre[7:0];
            buf_req[8]  = pre[15:8];
            buf_req[9]  = mask;
            buf_req[10] = value;

            ck_a = 8'h00;
            ck_b = 8'h00;
            for (i = 0; i < 11; i = i + 1) begin
                ck_a = ck_a + buf_req[i];
                ck_b = ck_b + ck_a;
            end
            buf_req[11] = corrupt_ck ? (ck_a ^ 8'h01) : ck_a;
            buf_req[12] = ck_b;

            start_cyc = cycle_count;
            $fwrite(log_fd, "REQ %0d %0d ", tag_id, start_cyc);
            for (i = 0; i < 13; i = i + 1) begin
                $fwrite(log_fd, "%02x", buf_req[i]);
                uart_send_byte(buf_req[i], 1'b0);
            end
            $fwrite(log_fd, " %0d %0d %0d\n", cycle_count, led_g_n, led_r_n);
            req_count = req_count + 1;
        end
    endtask

    // Receive and verify a Reed 8 response frame.
    // verify_mode: 0 = none (empty or status byte returned in last_byte),
    //              1 = check IDENT string,
    //              2 = check rtc_mem[0..rtc_count-1],
    //              3 = check synth_mem[0..SYNTH_COUNT-1].
    task recv_resp_frame;
        input  integer tag_id;
        input  [7:0]   exp_op;
        input  [7:0]   exp_status;
        input  [31:0]  exp_len;
        input  integer verify_mode;
        output [7:0]   first_body_byte;
        reg [7:0]      hdr [0:7];
        reg [31:0]     resp_len;
        reg [7:0]      ck_a;
        reg [7:0]      ck_b;
        reg [7:0]      rx_b;
        reg [7:0]      rx_a;
        reg [7:0]      rx_c;
        reg [7:0]      exp_b;
        reg [63:0]     start_cyc;
        integer        i;
        begin
            first_body_byte = 8'h00;
            start_cyc       = cycle_count;

            for (i = 0; i < 8; i = i + 1) begin
                uart_recv_byte(hdr[i]);
                if (i == 0) begin
                    start_cyc = cycle_count;
                end
            end

            $fwrite(log_fd, "RESP %0d %0d ", tag_id, start_cyc);
            ck_a = 8'h00;
            ck_b = 8'h00;
            for (i = 0; i < 8; i = i + 1) begin
                $fwrite(log_fd, "%02x", hdr[i]);
                ck_a = ck_a + hdr[i];
                ck_b = ck_b + ck_a;
            end

            if (hdr[0] !== 8'h52 || hdr[1] !== 8'h38) begin
                $fwrite(log_fd, "\n");
                fail_sim("RESPONSE_BAD_MAGIC");
            end
            if (hdr[2] !== exp_op) begin
                $fwrite(log_fd, "\n");
                fail_sim("RESPONSE_BAD_OP_ECHO");
            end
            if (hdr[3] !== exp_status) begin
                $fwrite(log_fd, "\n");
                fail_sim("RESPONSE_UNEXPECTED_STATUS");
            end

            resp_len = {hdr[7], hdr[6], hdr[5], hdr[4]};
            if (resp_len !== exp_len) begin
                $fwrite(log_fd, "\n");
                fail_sim("RESPONSE_UNEXPECTED_LENGTH");
            end
            if (resp_len > 32'd65536) begin
                $fwrite(log_fd, "\n");
                fail_sim("RESPONSE_LENGTH_OUT_OF_RANGE");
            end

            for (i = 0; i < resp_len; i = i + 1) begin
                uart_recv_byte(rx_b);
                $fwrite(log_fd, "%02x", rx_b);
                ck_a = ck_a + rx_b;
                ck_b = ck_b + ck_a;

                if (i == 0) begin
                    first_body_byte = rx_b;
                end

                if (verify_mode == 1) begin
                    exp_b = EXPECT_IDENT[8*(21 - i) +: 8];
                    if (rx_b !== exp_b) begin
                        $fwrite(log_fd, "\n");
                        fail_sim("IDENT_PAYLOAD_MISMATCH");
                    end
                end else if (verify_mode == 2) begin
                    if (rx_b !== rtc_mem[i]) begin
                        $fwrite(log_fd, "\n");
                        $display("RTC mismatch at sample %0d: got 0x%02x expected 0x%02x", i, rx_b, rtc_mem[i]);
                        fail_sim("RTC_CAPTURE_BYTE_MISMATCH");
                    end
                end else if (verify_mode == 3) begin
                    if (rx_b !== synth_mem[i]) begin
                        $fwrite(log_fd, "\n");
                        $display("Synth mismatch at sample %0d: got 0x%02x expected 0x%02x", i, rx_b, synth_mem[i]);
                        fail_sim("SECOND_CAPTURE_BYTE_MISMATCH");
                    end
                end
            end

            uart_recv_byte(rx_a);
            uart_recv_byte(rx_c);
            $fwrite(log_fd, "%02x%02x %0d %0d %0d\n", rx_a, rx_c, cycle_count, led_g_n, led_r_n);

            if (rx_a !== ck_a || rx_c !== ck_b) begin
                $display("Checksum mismatch on tag %0d: got %02x %02x expected %02x %02x",
                         tag_id, rx_a, rx_c, ck_a, ck_b);
                fail_sim("RESPONSE_BAD_CHECKSUM");
            end

            // Wait past the end of the final stop bit before returning to caller
            repeat (CLKS_PER_BIT / 2) @(posedge clk);
            resp_count = resp_count + 1;
        end
    endtask

    // Main end-to-end test sequence
    integer    k;
    integer    poll_idx;
    reg [7:0]  cap_status;
    reg [7:0]  dummy_b;
    reg [63:0] play_start;

    initial begin
        btn_n               = 1'b1;
        uart_rx             = 1'b1;
        probes              = 8'hFF;
        cycle_count         = 64'd0;
        total_host_tx_bytes = 0;
        total_dut_tx_bytes  = 0;
        req_count           = 0;
        resp_count          = 0;
        boot_check_active   = 1'b1;
        sim_done            = 1'b0;

        rtc_count  = RTC_MAX_SAMPLES;
        boot_check = 0;
        max_cycles = 64'd6000000;
        if ($value$plusargs("BOOT_CHECK=%d", boot_check)) begin
            // 1 = fast boot + identify + 16-sample level capture check
        end
        if ($value$plusargs("RTC_COUNT=%d", rtc_count)) begin
            if (rtc_count < 11 || rtc_count > RTC_MAX_SAMPLES) begin
                $display("FAIL: Invalid RTC_COUNT=%0d", rtc_count);
                $fatal(1, "Invalid RTC_COUNT");
            end
        end
        if ($value$plusargs("MAX_CYCLES=%d", max_cycles)) begin
            // Override default watchdog limit
        end
        rtc_count_m1  = rtc_count[15:0] - 16'd1;
        rtc_count_u32 = rtc_count[31:0];

        if (boot_check == 0) begin
            $readmemh("rtc_probes.hex", rtc_mem);
        end

        // Distinct 16-byte synthetic waveform for second acquisition (pre=4, trigger=0xA5 at index 4)
        synth_mem[0]  = 8'hC1;
        synth_mem[1]  = 8'hC2;
        synth_mem[2]  = 8'hC3;
        synth_mem[3]  = 8'hC4;
        synth_mem[4]  = 8'hA5;
        synth_mem[5]  = 8'h15;
        synth_mem[6]  = 8'h26;
        synth_mem[7]  = 8'h37;
        synth_mem[8]  = 8'h48;
        synth_mem[9]  = 8'h59;
        synth_mem[10] = 8'h6A;
        synth_mem[11] = 8'h7B;
        synth_mem[12] = 8'h8C;
        synth_mem[13] = 8'h9D;
        synth_mem[14] = 8'hAE;
        synth_mem[15] = 8'hBF;

        log_fd = $fopen("frames.log", "w");
        if (log_fd == 0) begin
            $display("FAIL: Could not open frames.log");
            $fatal(1, "Could not open frames.log");
        end

        // Wait for POR + CPU register clear + firmware boot; monitor checks no boot banner
        repeat (512) @(posedge clk);
        boot_check_active = 1'b0;
        if (led_g_n !== 1'b1) begin
            fail_sim("LED_G_N_NOT_IDLE_AFTER_BOOT");
        end

        // 1. Identify (I)
        send_req_frame(TAG_IDENT_INITIAL, 8'h49, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
        recv_resp_frame(TAG_IDENT_INITIAL, 8'h49, 8'd0, 32'd22, 1, dummy_b);

        if (boot_check == 0) begin
            // 2. Status while idle (S -> 0x00)
            send_req_frame(TAG_STATUS_IDLE, 8'h53, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_STATUS_IDLE, 8'h53, 8'd0, 32'd1, 0, cap_status);
            if (cap_status !== 8'h00) begin
                fail_sim("IDLE_STATUS_NOT_ZERO");
            end

            // 3. Read while not done (R -> status 5)
            send_req_frame(TAG_READ_NOT_READY_IDLE, 8'h52, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_READ_NOT_READY_IDLE, 8'h52, 8'd5, 32'd0, 0, dummy_b);

            // 4. Invalid host requests: bad checksum (status 1), unknown OP (status 2), invalid params (status 3)
            send_req_frame(TAG_BAD_CHECKSUM, 8'h41, 16'd0, 16'd15, 16'd0, 8'd0, 8'd0, 1'b1);
            recv_resp_frame(TAG_BAD_CHECKSUM, 8'h41, 8'd1, 32'd0, 0, dummy_b);
            if (led_g_n !== 1'b1) begin
                fail_sim("BAD_CHECKSUM_MODIFIED_CAPTURE");
            end

            send_req_frame(TAG_UNKNOWN_OP, 8'h51, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_UNKNOWN_OP, 8'h51, 8'd2, 32'd0, 0, dummy_b);

            send_req_frame(TAG_INVALID_PARAM_ARM_PRE, 8'h41, 16'd0, 16'd4, 16'd5, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_INVALID_PARAM_ARM_PRE, 8'h41, 8'd3, 32'd0, 0, dummy_b);

            send_req_frame(TAG_INVALID_PARAM_EDGE_M0, 8'h45, 16'd0, 16'd10, 16'd2, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_INVALID_PARAM_EDGE_M0, 8'h45, 8'd3, 32'd0, 0, dummy_b);

            // 5. Junk before magic (including repeated 0x52) followed by valid S
            play_start = cycle_count;
            $fwrite(log_fd, "JUNK %0d %0d 00ff52a55252 ", TAG_JUNK_PREFIX_RECOVERY, play_start);
            uart_send_byte(8'h00, 1'b0);
            uart_send_byte(8'hFF, 1'b0);
            uart_send_byte(8'h52, 1'b0);
            uart_send_byte(8'hA5, 1'b0);
            uart_send_byte(8'h52, 1'b0);
            uart_send_byte(8'h52, 1'b0);
            $fwrite(log_fd, "%0d\n", cycle_count);

            send_req_frame(TAG_JUNK_PREFIX_RECOVERY, 8'h53, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_JUNK_PREFIX_RECOVERY, 8'h53, 8'd0, 32'd1, 0, cap_status);
            if (cap_status !== 8'h00) begin
                fail_sim("JUNK_RECOVERY_BAD_STATUS");
            end

            // 6. Partial frame interrupted by UART framing error (bad stop bit), then valid I recovery
            play_start = cycle_count;
            $fwrite(log_fd, "JUNK %0d %0d 52384900 ", TAG_FRAMING_ERR_RECOVERY, play_start);
            uart_send_byte(8'h52, 1'b0);
            uart_send_byte(8'h38, 1'b0);
            uart_send_byte(8'h49, 1'b0);
            uart_send_byte(8'h00, 1'b0);
            $fwrite(log_fd, "%0d\n", cycle_count);

            play_start = cycle_count;
            $fwrite(log_fd, "FRAMING_ERR %0d %0d 55 ", TAG_FRAMING_ERR_RECOVERY, play_start);
            uart_send_byte(8'h55, 1'b1);
            $fwrite(log_fd, "%0d\n", cycle_count);

            send_req_frame(TAG_FRAMING_ERR_RECOVERY, 8'h49, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_FRAMING_ERR_RECOVERY, 8'h49, 8'd0, 32'd22, 1, dummy_b);

            // 7. Primary real-trace acquisition: examples/rtc.bin @ 500 kHz (div_m1=23, pre=10, mask=2, value=0, edge)
            // Hold probes=0xFF before and during arm + arm ACK, then advance after arm ACK ends.
            probes <= 8'hFF;
            repeat (8) @(posedge clk);

            send_req_frame(TAG_RTC_ARM_EDGE, 8'h45, RTC_DIV_M1, rtc_count_m1, RTC_PRE, 8'h02, 8'h00, 1'b0);
            recv_resp_frame(TAG_RTC_ARM_EDGE, 8'h45, 8'd0, 32'd0, 0, dummy_b);
            if (led_g_n !== 1'b0) begin
                fail_sim("LED_G_N_NOT_BUSY_AFTER_RTC_ARM");
            end

            play_start = cycle_count;
            for (k = 0; k < rtc_count; k = k + 1) begin
                probes <= rtc_mem[k];
                repeat (RTC_CLKS_SAMPLE) @(posedge clk);
            end
            probes <= 8'hFF;
            // Allow 2-FF input synchronizer + final sample beat to settle
            repeat (2 * RTC_CLKS_SAMPLE) @(posedge clk);
            $fwrite(log_fd, "PLAY_RTC %0d %0d %0d %0d\n", play_start, cycle_count, rtc_count, RTC_CLKS_SAMPLE);

            // Poll S over serial until done
            cap_status = 8'h00;
            for (poll_idx = 0; poll_idx < 8; poll_idx = poll_idx + 1) begin
                send_req_frame(TAG_RTC_POLL_STATUS, 8'h53, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
                recv_resp_frame(TAG_RTC_POLL_STATUS, 8'h53, 8'd0, 32'd1, 0, cap_status);
                if ((cap_status & 8'h04) != 8'h00) begin
                    poll_idx = 8; // Break
                end
            end
            if (cap_status !== 8'h06) begin
                $display("Unexpected RTC done status: 0x%02x", cap_status);
                fail_sim("RTC_CAPTURE_NOT_DONE");
            end
            if (led_g_n !== 1'b1) begin
                fail_sim("LED_G_N_STILL_BUSY_AFTER_RTC_DONE");
            end

            // Read full RTC capture over real serial and verify every byte against rtc_mem
            send_req_frame(TAG_RTC_READ, 8'h52, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_RTC_READ, 8'h52, 8'd0, rtc_count_u32, 2, dummy_b);

            // 8. Busy rejection (A/E -> 4, R -> 5) and Abort (X)
            probes <= 8'hFF;
            send_req_frame(TAG_BUSY_ARM, 8'h41, 16'd0, 16'd15, 16'd0, 8'hFF, 8'hA5, 1'b0);
            recv_resp_frame(TAG_BUSY_ARM, 8'h41, 8'd0, 32'd0, 0, dummy_b);
            if (led_g_n !== 1'b0) begin
                fail_sim("LED_G_N_NOT_BUSY_ON_BUSY_TEST");
            end

            send_req_frame(TAG_BUSY_STATUS, 8'h53, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_BUSY_STATUS, 8'h53, 8'd0, 32'd1, 0, cap_status);
            if (cap_status !== 8'h01) begin
                fail_sim("BUSY_STATUS_MISMATCH");
            end

            send_req_frame(TAG_BUSY_REJECT_ARM, 8'h41, 16'd0, 16'd3, 16'd0, 8'h00, 8'h00, 1'b0);
            recv_resp_frame(TAG_BUSY_REJECT_ARM, 8'h41, 8'd4, 32'd0, 0, dummy_b);

            send_req_frame(TAG_BUSY_REJECT_EDGE, 8'h45, 16'd0, 16'd3, 16'd0, 8'h01, 8'h00, 1'b0);
            recv_resp_frame(TAG_BUSY_REJECT_EDGE, 8'h45, 8'd4, 32'd0, 0, dummy_b);

            send_req_frame(TAG_BUSY_REJECT_READ, 8'h52, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_BUSY_REJECT_READ, 8'h52, 8'd5, 32'd0, 0, dummy_b);

            send_req_frame(TAG_BUSY_ABORT, 8'h58, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_BUSY_ABORT, 8'h58, 8'd0, 32'd0, 0, dummy_b);
            if (led_g_n !== 1'b1) begin
                fail_sim("LED_G_N_STILL_BUSY_AFTER_ABORT");
            end

            send_req_frame(TAG_POST_ABORT_STATUS, 8'h53, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_POST_ABORT_STATUS, 8'h53, 8'd0, 32'd1, 0, cap_status);
            if (cap_status !== 8'h00) begin
                fail_sim("POST_ABORT_STATUS_NOT_ZERO");
            end

            send_req_frame(TAG_POST_ABORT_READ, 8'h52, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_POST_ABORT_READ, 8'h52, 8'd5, 32'd0, 0, dummy_b);
        end

        // 9. Level acquisition (div_m1=11, N=16, pre=4, mask=0xFF, value=0xA5).
        // Runs in full, smoke, and --boot-check modes.
        probes <= 8'h00;
        repeat (8) @(posedge clk);

        send_req_frame(TAG_SECOND_ARM_LEVEL, 8'h41, SYNTH_DIV_M1, SYNTH_COUNT_M1, SYNTH_PRE, 8'hFF, 8'hA5, 1'b0);
        recv_resp_frame(TAG_SECOND_ARM_LEVEL, 8'h41, 8'd0, 32'd0, 0, dummy_b);
        if (led_g_n !== 1'b0) begin
            fail_sim("LED_G_N_NOT_BUSY_ON_SECOND_ARM");
        end

        play_start = cycle_count;
        for (k = 0; k < SYNTH_COUNT; k = k + 1) begin
            probes <= synth_mem[k];
            repeat (SYNTH_CLKS) @(posedge clk);
        end
        probes <= 8'h00;
        repeat (2 * SYNTH_CLKS) @(posedge clk);
        $fwrite(log_fd, "PLAY_SYNTH %0d %0d %0d %0d\n", play_start, cycle_count, SYNTH_COUNT, SYNTH_CLKS);

        cap_status = 8'h00;
        for (poll_idx = 0; poll_idx < 8; poll_idx = poll_idx + 1) begin
            send_req_frame(TAG_SECOND_POLL_STATUS, 8'h53, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_SECOND_POLL_STATUS, 8'h53, 8'd0, 32'd1, 0, cap_status);
            if ((cap_status & 8'h04) != 8'h00) begin
                poll_idx = 8;
            end
        end
        if (cap_status !== 8'h06) begin
            fail_sim("SECOND_CAPTURE_NOT_DONE");
        end
        if (led_g_n !== 1'b1) begin
            fail_sim("LED_G_N_STILL_BUSY_AFTER_SECOND_DONE");
        end

        // First readout (verified in full, smoke, and --boot-check)
        send_req_frame(TAG_SECOND_READ_1, 8'h52, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
        recv_resp_frame(TAG_SECOND_READ_1, 8'h52, 8'd0, SYNTH_COUNT_U32, 3, dummy_b);

        if (boot_check == 0) begin
            // Repeatable non-destructive second readout
            send_req_frame(TAG_SECOND_READ_2, 8'h52, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_SECOND_READ_2, 8'h52, 8'd0, SYNTH_COUNT_U32, 3, dummy_b);

            // Discard completed capture and confirm R returns status 5
            send_req_frame(TAG_SECOND_DISCARD, 8'h58, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_SECOND_DISCARD, 8'h58, 8'd0, 32'd0, 0, dummy_b);

            send_req_frame(TAG_POST_DISCARD_READ, 8'h52, 16'd0, 16'd0, 16'd0, 8'd0, 8'd0, 1'b0);
            recv_resp_frame(TAG_POST_DISCARD_READ, 8'h52, 8'd5, 32'd0, 0, dummy_b);
        end

        sim_done = 1'b1;
        $fwrite(log_fd, "SIM_PASS %0d %0d %0d %0d %0d\n",
                cycle_count, total_host_tx_bytes, total_dut_tx_bytes, req_count, resp_count);
        $fclose(log_fd);
        log_fd = 0;

        $display("PASS: system simulation completed in %0d cycles (%0d host TX bytes, %0d DUT TX bytes)",
                 cycle_count, total_host_tx_bytes, total_dut_tx_bytes);
        $finish;
    end

endmodule

`default_nettype wire
