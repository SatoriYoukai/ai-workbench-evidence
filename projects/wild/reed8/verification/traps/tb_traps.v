// Directed trap, misaligned-split, bus-protocol, trace, and restart testbench for reed_cpu.
// Compile and run with Icarus Verilog:
//   iverilog -g2005 -o tb_traps rtl/reed_cpu.v verification/traps/tb_traps.v && vvp tb_traps
`timescale 1ns/1ps

module tb_traps;
    reg         clk;
    reg         rst;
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

    initial clk = 1'b0;
    always #5 clk = ~clk;

    // 1 KiB test RAM (0x00000000 .. 0x000003FF, 256 words)
    localparam MEM_WORDS = 256;
    reg [31:0] mem [0:MEM_WORDS-1];

    // Configurable wait states & fault injection
    integer wait_cycles;
    integer wait_cnt;
    reg     force_fetch_err;
    integer data_req_count;
    integer instr_req_count;
    integer retire_count;
    integer fail_count;

    // Last retired trace capture
    reg [31:0] last_trace_pc;
    reg [31:0] last_trace_insn;
    reg [31:0] last_trace_next_pc;
    reg [31:0] last_trace_rd_data;
    reg [4:0]  last_trace_rd;

    // Protocol monitor state
    reg        prev_valid;
    reg        prev_instr;
    reg [31:0] prev_addr;
    reg [31:0] prev_wdata;
    reg [3:0]  prev_wstrb;
    reg        expect_trace_before_fetch;
    reg        monitor_en;

    // Combinational bus slave response with wait-state counter and spurious mem_err when !ready
    wire addr_in_ram = (mem_addr < (MEM_WORDS * 4));
    wire [7:0] word_idx = mem_addr[9:2];

    always @(*) begin
        mem_ready = 1'b0;
        mem_err   = 1'b0;
        mem_rdata = 32'hDEAD_BEEF;
        if (mem_valid) begin
            if (wait_cnt >= wait_cycles) begin
                mem_ready = 1'b1;
                if (mem_instr && force_fetch_err) begin
                    mem_err = 1'b1;
                end else if (!addr_in_ram) begin
                    mem_err = 1'b1;
                end else begin
                    mem_err   = 1'b0;
                    mem_rdata = mem[word_idx];
                end
            end else begin
                // Deliberately inject spurious mem_err while mem_ready == 0
                mem_ready = 1'b0;
                mem_err   = 1'b1;
                mem_rdata = 32'hBAD0_BAD0;
            end
        end
    end

    // Memory write & bus/trace protocol assertions
    always @(posedge clk) begin
        if (rst) begin
            wait_cnt                  <= 0;
            prev_valid                <= 1'b0;
            prev_instr                <= 1'b0;
            prev_addr                 <= 32'd0;
            prev_wdata                <= 32'd0;
            prev_wstrb                <= 4'd0;
            expect_trace_before_fetch <= 1'b0;
            data_req_count            <= 0;
            instr_req_count           <= 0;
            retire_count              <= 0;
        end else begin
            // Hold-until-ready check
            if (monitor_en && prev_valid) begin
                if (!mem_valid || (mem_instr !== prev_instr) || (mem_addr !== prev_addr) ||
                    (mem_wdata !== prev_wdata) || (mem_wstrb !== prev_wstrb)) begin
                    $display("FAIL: bus request changed before acceptance at t=%0t", $time);
                    fail_count = fail_count + 1;
                end
            end

            if (monitor_en && mem_valid) begin
                if (mem_addr[1:0] !== 2'b00) begin
                    $display("FAIL: unaligned mem_addr=%h", mem_addr);
                    fail_count = fail_count + 1;
                end
                if (trap) begin
                    $display("FAIL: mem_valid asserted while in terminal trap");
                    fail_count = fail_count + 1;
                end
            end

            if (monitor_en && trace_valid) begin
                if (trap) begin
                    $display("FAIL: trace_valid asserted with trap");
                    fail_count = fail_count + 1;
                end
                if (mem_valid) begin
                    $display("FAIL: mem_valid asserted during trace_valid pulse");
                    fail_count = fail_count + 1;
                end
                expect_trace_before_fetch <= 1'b0;
                retire_count              <= retire_count + 1;
                last_trace_pc             <= trace_pc;
                last_trace_insn           <= trace_insn;
                last_trace_next_pc        <= trace_next_pc;
                last_trace_rd_data        <= trace_rd_data;
                last_trace_rd             <= trace_rd;
            end

            if (mem_valid && mem_ready) begin
                wait_cnt   <= 0;
                prev_valid <= 1'b0;
                if (mem_instr) begin
                    if (monitor_en && expect_trace_before_fetch) begin
                        $display("FAIL: instruction fetch before prior instruction retired");
                        fail_count = fail_count + 1;
                    end
                    expect_trace_before_fetch <= 1'b1;
                    instr_req_count           <= instr_req_count + 1;
                end else begin
                    data_req_count <= data_req_count + 1;
                    if (!mem_err && (mem_wstrb != 4'b0000)) begin
                        if (mem_wstrb[0]) mem[word_idx][7:0]   <= mem_wdata[7:0];
                        if (mem_wstrb[1]) mem[word_idx][15:8]  <= mem_wdata[15:8];
                        if (mem_wstrb[2]) mem[word_idx][23:16] <= mem_wdata[23:16];
                        if (mem_wstrb[3]) mem[word_idx][31:24] <= mem_wdata[31:24];
                    end
                end
            end else if (mem_valid) begin
                wait_cnt   <= wait_cnt + 1;
                prev_valid <= 1'b1;
                prev_instr <= mem_instr;
                prev_addr  <= mem_addr;
                prev_wdata <= mem_wdata;
                prev_wstrb <= mem_wstrb;
            end else begin
                wait_cnt   <= 0;
                prev_valid <= 1'b0;
            end
        end
    end

    integer i;
    task clear_mem;
        begin
            for (i = 0; i < MEM_WORDS; i = i + 1)
                mem[i] = 32'h0000_0000;
        end
    endtask

    task do_reset;
        input integer ws;
        begin
            monitor_en      = 1'b0;
            wait_cycles     = ws;
            force_fetch_err = 1'b0;
            rst             = 1'b1;
            repeat (2) @(posedge clk);
            #1;
            rst        = 1'b0;
            monitor_en = 1'b1;
        end
    endtask

    task wait_for_trap;
        input [3:0]   exp_cause;
        input integer max_cycles;
        integer c;
        begin
            c = 0;
            while (!trap && (c < max_cycles)) begin
                @(posedge clk);
                #1;
                c = c + 1;
            end
            if (!trap) begin
                $display("FAIL: timeout waiting for trap cause %0d", exp_cause);
                fail_count = fail_count + 1;
            end else if (trap_cause !== exp_cause) begin
                $display("FAIL: expected trap cause %0d, got %0d", exp_cause, trap_cause);
                fail_count = fail_count + 1;
            end
            // Verify sticky trap and zero bus activity for 8 cycles
            repeat (8) begin
                @(posedge clk);
                #1;
                if (!trap || (trap_cause !== exp_cause) || mem_valid || trace_valid) begin
                    $display("FAIL: trap not sticky or bus/trace active in trap");
                    fail_count = fail_count + 1;
                end
            end
        end
    endtask

    // Instruction encoding helpers (RV32I)
    function [31:0] enc_i;
        input [6:0]  op;
        input [4:0]  rd;
        input [2:0]  f3;
        input [4:0]  rs1;
        input [11:0] imm;
        begin
            enc_i = {imm, rs1, f3, rd, op};
        end
    endfunction

    function [31:0] enc_s;
        input [2:0]  f3;
        input [4:0]  rs1;
        input [4:0]  rs2;
        input [11:0] imm;
        begin
            enc_s = {imm[11:5], rs2, rs1, f3, imm[4:0], 7'b0100011};
        end
    endfunction

    function [31:0] enc_b;
        input [2:0]  f3;
        input [4:0]  rs1;
        input [4:0]  rs2;
        input [12:0] imm;
        begin
            enc_b = {imm[12], imm[10:5], rs2, rs1, f3, imm[4:1], imm[11], 7'b1100011};
        end
    endfunction

    function [31:0] enc_u;
        input [6:0]  op;
        input [4:0]  rd;
        input [19:0] imm20;
        begin
            enc_u = {imm20, rd, op};
        end
    endfunction

    function [31:0] enc_j;
        input [4:0]  rd;
        input [20:0] imm;
        begin
            enc_j = {imm[20], imm[10:1], imm[11], imm[19:12], rd, 7'b1101111};
        end
    endfunction

    initial begin
        fail_count = 0;
        rst        = 1'b1;
        monitor_en = 1'b0;

        // -----------------------------------------------------------------
        // 1. ECALL (cause 11) and EBREAK (cause 3), plus reset restart
        // -----------------------------------------------------------------
        clear_mem();
        mem[0] = 32'h0000_0073; // ECALL
        do_reset(2);
        wait_for_trap(4'd11, 200);
        if (retire_count !== 0) begin
            $display("FAIL: ECALL should not retire (retire_count=%0d)", retire_count);
            fail_count = fail_count + 1;
        end

        clear_mem();
        mem[0] = 32'h0010_0073; // EBREAK
        do_reset(1);
        wait_for_trap(4'd3, 200);
        if (retire_count !== 0) begin
            $display("FAIL: EBREAK should not retire");
            fail_count = fail_count + 1;
        end

        // -----------------------------------------------------------------
        // 2. Instruction fetch access fault (cause 1)
        // -----------------------------------------------------------------
        clear_mem();
        do_reset(2);
        force_fetch_err = 1'b1;
        wait_for_trap(4'd1, 200);

        // -----------------------------------------------------------------
        // 3. Illegal instruction (cause 2): CSRRW, bad funct3, ECALL rd!=0
        // -----------------------------------------------------------------
        clear_mem();
        mem[0] = 32'h3000_1073; // CSRRW x0, mstatus, x0 (no CSRs)
        do_reset(0);
        wait_for_trap(4'd2, 200);

        clear_mem();
        mem[0] = 32'h0000_00F3; // ECALL with rd=1 -> illegal
        do_reset(0);
        wait_for_trap(4'd2, 200);

        // -----------------------------------------------------------------
        // 4. Target misalignment (cause 0): JAL +2, JALR +3, taken BEQ +2;
        //    also verify JALR +1 clears bit 0 and succeeds, and not-taken
        //    branch to +2 succeeds!
        // -----------------------------------------------------------------
        clear_mem();
        mem[0] = enc_i(7'b0010011, 5'd1, 3'b000, 5'd0, 12'd1);        // ADDI x1, x0, 1
        mem[1] = enc_b(3'b000, 5'd1, 5'd0, 13'd2);                    // BEQ x1, x0, +2 (NOT taken -> OK)
        mem[2] = enc_i(7'b0010011, 5'd2, 3'b000, 5'd0, 12'h011);      // ADDI x2, x0, 0x11 (bit 0 set!)
        mem[3] = enc_i(7'b1100111, 5'd3, 3'b000, 5'd2, 12'd0);        // JALR x3, 0(x2) -> 0x10 (OK!)
        mem[4] = enc_j(5'd4, 21'd2);                                  // 0x10: JAL x4, +2 -> trap 0!
        do_reset(1);
        wait_for_trap(4'd0, 400);
        if (retire_count !== 4) begin
            $display("FAIL: expected 4 retired insns before JAL misalign, got %0d", retire_count);
            fail_count = fail_count + 1;
        end

        clear_mem();
        mem[0] = enc_i(7'b0010011, 5'd1, 3'b000, 5'd0, 12'd3);        // ADDI x1, x0, 3
        mem[1] = enc_i(7'b1100111, 5'd2, 3'b000, 5'd1, 12'd0);        // JALR x2, 0(x1) -> 0x2 -> trap 0!
        do_reset(0);
        wait_for_trap(4'd0, 200);

        clear_mem();
        mem[0] = enc_b(3'b000, 5'd0, 5'd0, 13'd2);                    // BEQ x0, x0, +2 (taken -> trap 0!)
        do_reset(0);
        wait_for_trap(4'd0, 200);

        // -----------------------------------------------------------------
        // 5. Load / Store misalignment at >= 0x80000000 (causes 4 & 6)
        //    MUST trap BEFORE any data bus request (data_req_count == 0)!
        // -----------------------------------------------------------------
        clear_mem();
        mem[0] = enc_u(7'b0110111, 5'd1, 20'h80000);                  // LUI x1, 0x80000
        mem[1] = enc_i(7'b0000011, 5'd2, 3'b001, 5'd1, 12'd1);        // LH x2, 1(x1) -> cause 4
        do_reset(1);
        wait_for_trap(4'd4, 300);
        if (data_req_count !== 0) begin
            $display("FAIL: IO misaligned LH issued %0d data requests", data_req_count);
            fail_count = fail_count + 1;
        end

        clear_mem();
        mem[0] = enc_u(7'b0110111, 5'd1, 20'h80000);                  // LUI x1, 0x80000
        mem[1] = enc_s(3'b010, 5'd1, 5'd0, 12'd2);                    // SW x0, 2(x1) -> cause 6
        do_reset(1);
        wait_for_trap(4'd6, 300);
        if (data_req_count !== 0) begin
            $display("FAIL: IO misaligned SW issued %0d data requests", data_req_count);
            fail_count = fail_count + 1;
        end

        // -----------------------------------------------------------------
        // 6. Split misaligned loads/stores below 0x80000000:
        //    - LH at off=1 takes 1 data beat; LW at off=1 takes 2 beats
        //    - Split store 2nd-beat fault leaves 1st beat committed (cause 7)
        //    - Split load 2nd-beat fault traps (cause 5)
        // -----------------------------------------------------------------
        clear_mem();
        mem[64] = 32'hAABB_CCDD; // addr 0x100
        mem[65] = 32'h1122_3344; // addr 0x104
        mem[0]  = enc_i(7'b0010011, 5'd1, 3'b000, 5'd0, 12'h100);     // x1 = 0x100
        mem[1]  = enc_i(7'b0000011, 5'd2, 3'b101, 5'd1, 12'd1);       // LHU x2, 1(x1) -> 0xBBCC (1 beat!)
        mem[2]  = enc_i(7'b0000011, 5'd3, 3'b010, 5'd1, 12'd1);       // LW  x3, 1(x1) -> 0x44AABBCC (2 beats!)
        mem[3]  = 32'h0000_0073;                                      // ECALL
        do_reset(1);
        wait_for_trap(4'd11, 500);
        if (data_req_count !== 3) begin
            $display("FAIL: expected 3 data beats (1 for LHU@1 + 2 for LW@1), got %0d", data_req_count);
            fail_count = fail_count + 1;
        end
        if (last_trace_rd !== 5'd3 || last_trace_rd_data !== 32'h44AA_BBCC) begin
            $display("FAIL: misaligned LW@1 mismatch: rd=%0d data=%h", last_trace_rd, last_trace_rd_data);
            fail_count = fail_count + 1;
        end

        // Split store 2nd beat fault: addr 0x3FE (beat 0 @ 0x3FC OK, beat 1 @ 0x400 OOB -> cause 7)
        clear_mem();
        mem[255] = 32'h0000_0000; // addr 0x3FC
        mem[0]   = enc_u(7'b0110111, 5'd2, 20'h12345);
        mem[1]   = enc_i(7'b0010011, 5'd2, 3'b000, 5'd2, 12'h678);    // x2 = 0x12345678
        mem[2]   = enc_i(7'b0010011, 5'd1, 3'b000, 5'd0, 12'h3FE);    // x1 = 0x3FE
        mem[3]   = enc_s(3'b010, 5'd1, 5'd2, 12'd0);                  // SW x2, 0(x1) -> beat 0 commits 0x5678 to [31:16] of mem[255], beat 1 faults!
        do_reset(1);
        wait_for_trap(4'd7, 500);
        if (mem[255] !== 32'h5678_0000) begin
            $display("FAIL: split store beat 0 did not commit: mem[255]=%h", mem[255]);
            fail_count = fail_count + 1;
        end

        // Split load 2nd beat fault: addr 0x3FE (beat 0 @ 0x3FC OK, beat 1 @ 0x400 OOB -> cause 5)
        clear_mem();
        mem[0] = enc_i(7'b0010011, 5'd1, 3'b000, 5'd0, 12'h3FE);
        mem[1] = enc_i(7'b0000011, 5'd2, 3'b010, 5'd1, 12'd0);        // LW x2, 0(x1) -> cause 5
        do_reset(1);
        wait_for_trap(4'd5, 500);

        // -----------------------------------------------------------------
        // 7. FENCE & FENCE.I with nonzero reserved fields + x0 discard trace
        // -----------------------------------------------------------------
        clear_mem();
        mem[0] = enc_i(7'b0001111, 5'd31, 3'b000, 5'd31, 12'hFFF);    // FENCE nonzero reserved
        mem[1] = enc_i(7'b0001111, 5'd31, 3'b001, 5'd31, 12'hFFF);    // FENCE.I nonzero reserved
        mem[2] = enc_u(7'b0110111, 5'd0,  20'hABCDE);                 // LUI x0, 0xABCDE (discard!)
        mem[3] = 32'h0000_0073;                                       // ECALL
        do_reset(0);
        wait_for_trap(4'd11, 400);
        if (retire_count !== 3 || last_trace_rd !== 5'd0 || last_trace_rd_data !== 32'd0) begin
            $display("FAIL: FENCE/x0 discard trace mismatch: cnt=%0d rd=%0d data=%h",
                     retire_count, last_trace_rd, last_trace_rd_data);
            fail_count = fail_count + 1;
        end

        // -----------------------------------------------------------------
        // 8. Mid-wait-state reset and clean restart (verifies regfile re-zero)
        // -----------------------------------------------------------------
        clear_mem();
        mem[0] = enc_i(7'b0010011, 5'd5, 3'b000, 5'd0, 12'd42);       // x5 = 42
        mem[1] = 32'h0000_0073;
        do_reset(5);
        // Wait until x5=42 retires, then catch the next instruction fetch in-flight
        while (retire_count < 1) @(posedge clk);
        while (!mem_valid) @(posedge clk);
        #1;
        rst = 1'b1;
        @(posedge clk);
        #1;
        rst = 1'b0;
        // Now put ADD x6, x5, x0 at PC=0 to confirm x5 was cleared from 42 back to 0
        mem[0] = 32'h0002_8333; // ADD x6, x5, x0
        mem[1] = 32'h0000_0073;
        wait_for_trap(4'd11, 400);
        if (last_trace_rd !== 5'd6 || last_trace_rd_data !== 32'd0) begin
            $display("FAIL: regfile not zeroed after mid-wait reset: rd=%0d data=%h",
                     last_trace_rd, last_trace_rd_data);
            fail_count = fail_count + 1;
        end

        if (fail_count == 0)
            $display("PASS: all directed trap, split, trace, and restart checks passed.");
        else
            $fatal(1,"FAIL: %0d checks failed.", fail_count);
        $finish;
    end
endmodule
