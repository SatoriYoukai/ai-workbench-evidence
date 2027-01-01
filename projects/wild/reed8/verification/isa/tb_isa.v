`timescale 1ns/1ps
`default_nettype none

// Self-checking Icarus Verilog (-g2012) testbench for running unmodified
// upstream riscv-tests rv32ui tests on reed_cpu.
//
// Memory map:
//   0x0000_0000 .. 0x0000_FFFF : 64 KiB unified RWX RAM (16384 x 32-bit words).
//                                Supports instruction fetch, byte/half/word
//                                stores, self-modifying code (fence_i.S), and
//                                split misaligned accesses (ma_data.S).
//   0x8000_0000                : Write-only full-word (4'b1111) MMIO sentinel.
//                                PASS = 32'h5041_0001 (requires x3 == 1).
//                                FAIL = 32'hFA11_xxxx (xxxx = TESTNUM[15:0]).
//   All other accesses         : Return mem_err = 1 (bus access fault).

module tb_isa;
    localparam integer RAM_WORDS = 16384; // 64 KiB
    localparam [31:0]  SENTINEL_ADDR = 32'h8000_0000;
    localparam [31:0]  SENTINEL_PASS = 32'h5041_0001;
    localparam [15:0]  SENTINEL_FAIL_HI = 16'hFA11;

    reg         clk = 1'b0;
    reg         rst = 1'b1;

    wire        mem_valid;
    wire        mem_instr;
    wire [31:0] mem_addr;
    wire [31:0] mem_wdata;
    wire [3:0]  mem_wstrb;
    reg         mem_ready;
    reg         mem_err;
    reg  [31:0] mem_rdata;

    wire        trap;
    wire [3:0]  trap_cause;
    wire        trace_valid;
    wire [31:0] trace_pc;
    wire [31:0] trace_insn;
    wire [31:0] trace_next_pc;
    wire [31:0] trace_rd_data;
    wire [4:0]  trace_rd;

    reed_cpu dut (
        .clk           (clk),
        .rst           (rst),
        .mem_valid     (mem_valid),
        .mem_instr     (mem_instr),
        .mem_addr      (mem_addr),
        .mem_wdata     (mem_wdata),
        .mem_wstrb     (mem_wstrb),
        .mem_ready     (mem_ready),
        .mem_err       (mem_err),
        .mem_rdata     (mem_rdata),
        .trap          (trap),
        .trap_cause    (trap_cause),
        .trace_valid   (trace_valid),
        .trace_pc      (trace_pc),
        .trace_insn    (trace_insn),
        .trace_next_pc (trace_next_pc),
        .trace_rd_data (trace_rd_data),
        .trace_rd      (trace_rd)
    );

    // 12 MHz nominal period (exact frequency does not affect cycle counts)
    always #40 clk = ~clk;

    // Unified 64 KiB RWX RAM + self-modification tracking bitmap
    reg [31:0]          ram [0:RAM_WORDS-1];
    reg [RAM_WORDS-1:0] written_word;

    // Bus protocol stability registers
    reg        pend_instr;
    reg [31:0] pend_addr;
    reg [31:0] pend_wdata;
    reg [3:0]  pend_wstrb;

    // Sentinel and architectural shadow tracking
    reg        sentinel_pending;
    reg [31:0] sentinel_val;
    reg [31:0] sentinel_x3;
    reg [31:0] sentinel_x3_prev;

    reg [31:0] x3_cur;
    reg [31:0] x3_prev;
    integer    x3_writes;

    reg        finished;

    integer    cycles;
    integer    retired_insns;
    integer    ram_writes;
    integer    self_mod_fetches;
    integer    split_mem_ops;
    integer    data_beats_cur;
    integer    max_cycles;

    reg [4095:0] hex_path;
    reg [1023:0] test_name;

    integer i;

    task automatic finish_result(
        input [63:0]  status_str,
        input [255:0] reason_str,
        input [31:0]  rep_testnum,
        input [31:0]  rep_last_testnum,
        input [31:0]  rep_x3,
        input [31:0]  rep_sentinel,
        input integer rep_insns,
        input integer rep_cycles,
        input integer rep_trap,
        input integer rep_trap_cause
    );
        begin
            if (!finished) begin
                finished = 1'b1;
                $display(
                    "ISA_RESULT status=%0s reason=%0s testnum=%0d last_testnum=%0d x3=%0d sentinel=0x%08x insns=%0d cycles=%0d trap=%0d trap_cause=%0d ram_writes=%0d self_mod_fetches=%0d split_mem_ops=%0d",
                    status_str,
                    reason_str,
                    rep_testnum,
                    rep_last_testnum,
                    rep_x3,
                    rep_sentinel,
                    rep_insns,
                    rep_cycles,
                    rep_trap,
                    rep_trap_cause,
                    ram_writes,
                    self_mod_fetches,
                    split_mem_ops
                );
                $finish;
            end
        end
    endtask

    initial begin
        hex_path   = 4096'd0;
        test_name  = "unknown";
        max_cycles = 200000;

        if (!$value$plusargs("HEX=%s", hex_path)) begin
            $display("ISA_RESULT status=ERROR reason=MISSING_HEX_PLUSARG testnum=0 last_testnum=0 x3=0 sentinel=0x00000000 insns=0 cycles=0 trap=0 trap_cause=0 ram_writes=0 self_mod_fetches=0 split_mem_ops=0");
            $fatal(1, "Missing +HEX=<file> plusarg");
        end
        if (!$value$plusargs("MAX_CYCLES=%d", max_cycles)) begin
            max_cycles = 200000;
        end
        if (!$value$plusargs("TEST_NAME=%s", test_name)) begin
            test_name = "unknown";
        end

        for (i = 0; i < RAM_WORDS; i = i + 1) begin
            ram[i] = 32'h0000_0000;
        end
        $readmemh(hex_path, ram);

        written_word     = {RAM_WORDS{1'b0}};
        mem_ready        = 1'b0;
        mem_err          = 1'b0;
        mem_rdata        = 32'h0000_0000;
        pend_instr       = 1'b0;
        pend_addr        = 32'd0;
        pend_wdata       = 32'd0;
        pend_wstrb       = 4'd0;
        sentinel_pending = 1'b0;
        sentinel_val     = 32'd0;
        sentinel_x3      = 32'd0;
        sentinel_x3_prev = 32'd0;
        x3_cur           = 32'd0;
        x3_prev          = 32'd0;
        x3_writes        = 0;
        finished         = 1'b0;
        cycles           = 0;
        retired_insns    = 0;
        ram_writes       = 0;
        self_mod_fetches = 0;
        split_mem_ops    = 0;
        data_beats_cur   = 0;

        rst = 1'b1;
        repeat (4) @(posedge clk);
        @(negedge clk);
        rst = 1'b0;
    end

    wire [13:0] ram_word_idx = mem_addr[15:2];
    wire        in_ram       = (mem_addr[31:16] == 16'h0000);
    wire        is_sentinel  = (mem_addr == SENTINEL_ADDR);
    wire        is_write     = (mem_wstrb != 4'b0000);
    wire        is_full_wr   = (mem_wstrb == 4'b1111);

    always @(posedge clk) begin
        if (rst) begin
            mem_ready <= 1'b0;
            mem_err   <= 1'b0;
            mem_rdata <= 32'h0000_0000;
        end else begin
            cycles <= cycles + 1;

            // -----------------------------------------------------------------
            // 1. Strict X/Z checks on all core outputs (zero false positives)
            // -----------------------------------------------------------------
            if (^mem_valid === 1'bx) begin
                finish_result("FAIL", "X_ON_MEM_VALID", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 0, 0);
            end
            if (^trap === 1'bx) begin
                finish_result("FAIL", "X_ON_TRAP", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 0, 0);
            end
            if (^trace_valid === 1'bx) begin
                finish_result("FAIL", "X_ON_TRACE_VALID", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 0, 0);
            end

            if (mem_valid === 1'b1) begin
                if ((^mem_instr === 1'bx) || (^mem_addr === 1'bx) || (^mem_wstrb === 1'bx)) begin
                    finish_result("FAIL", "X_ON_BUS_CTRL", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 0, 0);
                end
                if (mem_addr[1:0] !== 2'b00) begin
                    finish_result("FAIL", "UNALIGNED_BUS_ADDR", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 0, 0);
                end
                if (mem_instr && (mem_wstrb !== 4'b0000)) begin
                    finish_result("FAIL", "INSTR_FETCH_WITH_WSTRB", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 0, 0);
                end
                if ((mem_wstrb[0] && (^mem_wdata[ 7: 0] === 1'bx)) ||
                    (mem_wstrb[1] && (^mem_wdata[15: 8] === 1'bx)) ||
                    (mem_wstrb[2] && (^mem_wdata[23:16] === 1'bx)) ||
                    (mem_wstrb[3] && (^mem_wdata[31:24] === 1'bx))) begin
                    finish_result("FAIL", "X_ON_MEM_WDATA", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 0, 0);
                end
            end

            if (trap === 1'b1) begin
                if (^trap_cause === 1'bx) begin
                    finish_result("FAIL", "X_ON_TRAP_CAUSE", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 1, -1);
                end else if (mem_valid === 1'b1) begin
                    finish_result("FAIL", "BUS_REQ_IN_TRAP", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 1, {28'd0, trap_cause});
                end else begin
                    finish_result("FAIL", "CPU_TRAP", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 1, {28'd0, trap_cause});
                end
            end

            // -----------------------------------------------------------------
            // 2. Trace checking, retired instruction counting, x3 tracking
            // -----------------------------------------------------------------
            if (!finished && (trace_valid === 1'b1)) begin
                if ((^trace_pc === 1'bx) || (^trace_insn === 1'bx) ||
                    (^trace_next_pc === 1'bx) || (^trace_rd === 1'bx) ||
                    (^trace_rd_data === 1'bx)) begin
                    finish_result("FAIL", "X_ON_TRACE_FIELDS", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 0, 0);
                end else if ((trace_rd === 5'd0) && (trace_rd_data !== 32'd0)) begin
                    finish_result("FAIL", "NONZERO_X0_TRACE", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 0, 0);
                end else begin
                    retired_insns  <= retired_insns + 1;
                    data_beats_cur <= 0;

                    if (trace_rd === 5'd3) begin
                        x3_prev   <= x3_cur;
                        x3_cur    <= trace_rd_data;
                        x3_writes <= x3_writes + 1;
                    end

                    if (sentinel_pending) begin
                        if (sentinel_val === SENTINEL_PASS) begin
                            if (sentinel_x3 !== 32'd1) begin
                                finish_result("FAIL", "PASS_X3_MISMATCH", sentinel_x3, sentinel_x3_prev, sentinel_x3, sentinel_val, retired_insns + 1, cycles, 0, 0);
                            end else begin
                                finish_result("PASS", "OK", 32'd1, sentinel_x3_prev, sentinel_x3, sentinel_val, retired_insns + 1, cycles, 0, 0);
                            end
                        end else if (sentinel_val[31:16] === SENTINEL_FAIL_HI) begin
                            if (sentinel_x3[15:0] !== sentinel_val[15:0]) begin
                                finish_result("FAIL", "FAIL_X3_MISMATCH", {16'd0, sentinel_val[15:0]}, sentinel_x3_prev, sentinel_x3, sentinel_val, retired_insns + 1, cycles, 0, 0);
                            end else begin
                                finish_result("FAIL", "RVTEST_FAIL", {16'd0, sentinel_val[15:0]}, sentinel_x3_prev, sentinel_x3, sentinel_val, retired_insns + 1, cycles, 0, 0);
                            end
                        end else begin
                            finish_result("FAIL", "BAD_SENTINEL", sentinel_x3, sentinel_x3_prev, sentinel_x3, sentinel_val, retired_insns + 1, cycles, 0, 0);
                        end
                    end
                end
            end

            // -----------------------------------------------------------------
            // 3. Single-outstanding synchronous bus response (1-cycle latency)
            // -----------------------------------------------------------------
            if (mem_ready) begin
                // Verify core held every request field stable until acceptance
                if ((mem_valid !== 1'b1) ||
                    (mem_instr !== pend_instr) ||
                    (mem_addr  !== pend_addr)  ||
                    (mem_wstrb !== pend_wstrb) ||
                    (mem_wdata !== pend_wdata)) begin
                    finish_result("FAIL", "BUS_HOLD_VIOLATION", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 0, 0);
                end
                mem_ready <= 1'b0;
                mem_err   <= 1'b0;
            end else if (mem_valid) begin
                pend_instr <= mem_instr;
                pend_addr  <= mem_addr;
                pend_wdata <= mem_wdata;
                pend_wstrb <= mem_wstrb;
                mem_ready  <= 1'b1;

                if (in_ram) begin
                    mem_err <= 1'b0;
                    if (!mem_instr) begin
                        if (data_beats_cur >= 1) begin
                            split_mem_ops <= split_mem_ops + 1;
                        end
                        data_beats_cur <= data_beats_cur + 1;
                    end

                    if (is_write) begin
                        if (mem_wstrb[0]) ram[ram_word_idx][ 7: 0] <= mem_wdata[ 7: 0];
                        if (mem_wstrb[1]) ram[ram_word_idx][15: 8] <= mem_wdata[15: 8];
                        if (mem_wstrb[2]) ram[ram_word_idx][23:16] <= mem_wdata[23:16];
                        if (mem_wstrb[3]) ram[ram_word_idx][31:24] <= mem_wdata[31:24];
                        written_word[ram_word_idx] <= 1'b1;
                        ram_writes <= ram_writes + 1;
                        mem_rdata  <= 32'h0000_0000;
                    end else begin
                        if (mem_instr && (written_word[ram_word_idx] === 1'b1)) begin
                            self_mod_fetches <= self_mod_fetches + 1;
                        end
                        mem_rdata <= ram[ram_word_idx];
                    end
                end else if (is_sentinel && !mem_instr && is_full_wr) begin
                    mem_err          <= 1'b0;
                    mem_rdata        <= 32'h0000_0000;
                    sentinel_pending <= 1'b1;
                    sentinel_val     <= mem_wdata;
                    sentinel_x3      <= x3_cur;
                    sentinel_x3_prev <= x3_prev;
                end else begin
                    // Unmapped address, fetch from sentinel, read from sentinel,
                    // or partial write to sentinel -> bus error.
                    mem_err   <= 1'b1;
                    mem_rdata <= 32'h0000_0000;
                end
            end

            // -----------------------------------------------------------------
            // 4. Cycle limit timeout guard
            // -----------------------------------------------------------------
            if (cycles >= max_cycles) begin
                finish_result("TIMEOUT", "CYCLE_LIMIT", x3_cur, x3_prev, x3_cur, sentinel_val, retired_insns, cycles, 0, 0);
            end
        end
    end
endmodule

`default_nettype wire
