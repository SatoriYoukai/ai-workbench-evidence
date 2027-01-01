// Reed 8 RV32I multicycle soft core
// Synthesizable Verilog-2005 targeting Lattice iCE40UP5K (12 MHz) and Icarus Verilog.
//
// Features:
// - Full RV32I base integer ISA + FENCE / FENCE.I (serialized no-op) + ECALL / EBREAK
// - Strict decode: all unimplemented opcodes / funct3 / funct7 / CSR / system encodings trap (cause 2)
// - Inferred synchronous BRAM 32x32 register file, cleared sequentially on synchronous reset
// - Iterative 1-bit-per-cycle shifter (no parallel barrel shifter)
// - Single-outstanding unified memory bus, no speculative fetch or prefetch
// - Split misaligned loads/stores below 0x80000000 using minimum beats (low word then high word)
// - Pre-bus misalignment traps for unaligned loads/stores at or above 0x80000000
// - Taken branch / JAL / JALR (after bit-0 clear) target misalignment trap (IALIGN=32)
// - Registered single-cycle trace_valid pulse per retired instruction, strictly before next fetch

module reed_cpu (
    input  wire        clk,
    input  wire        rst,
    output reg         mem_valid,
    output reg         mem_instr,
    output reg  [31:0] mem_addr,
    output reg  [31:0] mem_wdata,
    output reg  [3:0]  mem_wstrb,
    input  wire        mem_ready,
    input  wire        mem_err,
    input  wire [31:0] mem_rdata,
    output reg         trap,
    output reg  [3:0]  trap_cause,
    output reg         trace_valid,
    output reg  [31:0] trace_pc,
    output reg  [31:0] trace_insn,
    output reg  [31:0] trace_next_pc,
    output reg  [31:0] trace_rd_data,
    output reg  [4:0]  trace_rd
);

    // -------------------------------------------------------------------------
    // Opcodes and trap causes
    // -------------------------------------------------------------------------
    localparam [6:0] OP_LUI      = 7'b0110111;
    localparam [6:0] OP_AUIPC    = 7'b0010111;
    localparam [6:0] OP_JAL      = 7'b1101111;
    localparam [6:0] OP_JALR     = 7'b1100111;
    localparam [6:0] OP_BRANCH   = 7'b1100011;
    localparam [6:0] OP_LOAD     = 7'b0000011;
    localparam [6:0] OP_STORE    = 7'b0100011;
    localparam [6:0] OP_IMM      = 7'b0010011;
    localparam [6:0] OP_REG      = 7'b0110011;
    localparam [6:0] OP_MISC_MEM = 7'b0001111;
    localparam [6:0] OP_SYSTEM   = 7'b1110011;

    localparam [3:0] CAUSE_FETCH_MISALIGN = 4'd0;
    localparam [3:0] CAUSE_FETCH_FAULT    = 4'd1;
    localparam [3:0] CAUSE_ILLEGAL        = 4'd2;
    localparam [3:0] CAUSE_BREAKPOINT     = 4'd3;
    localparam [3:0] CAUSE_LOAD_MISALIGN  = 4'd4;
    localparam [3:0] CAUSE_LOAD_FAULT     = 4'd5;
    localparam [3:0] CAUSE_STORE_MISALIGN = 4'd6;
    localparam [3:0] CAUSE_STORE_FAULT    = 4'd7;
    localparam [3:0] CAUSE_ECALL          = 4'd11;

    // -------------------------------------------------------------------------
    // FSM states
    // -------------------------------------------------------------------------
    localparam [3:0] S_INIT       = 4'd0;
    localparam [3:0] S_FETCH_REQ  = 4'd1;
    localparam [3:0] S_FETCH_WAIT = 4'd2;
    localparam [3:0] S_DECODE     = 4'd3;
    localparam [3:0] S_READ2      = 4'd4;
    localparam [3:0] S_EXEC       = 4'd5;
    localparam [3:0] S_SHIFT      = 4'd6;
    localparam [3:0] S_LOAD_WAIT  = 4'd7;
    localparam [3:0] S_STORE_WAIT = 4'd8;
    localparam [3:0] S_MEM_HI_REQ = 4'd9;
    localparam [3:0] S_RETIRE     = 4'd10;
    localparam [3:0] S_TRAP       = 4'd11;

    // -------------------------------------------------------------------------
    // Architectural and microarchitectural registers
    // -------------------------------------------------------------------------
    reg [3:0]  state;
    reg [4:0]  init_idx;
    reg [31:0] pc;
    reg [31:0] insn;
    reg [31:0] rs1_val;
    reg [31:0] alu_res;
    reg [31:0] next_pc_reg;
    reg [31:0] lsu_addr;
    reg [31:0] store_data;
    reg [4:0]  shift_cnt;
    reg        shift_left;
    reg        shift_arith;
    reg        lsu_need_hi;
    reg        lsu_beat;
    reg        wb_en;

    // -------------------------------------------------------------------------
    // Instruction field extraction
    // -------------------------------------------------------------------------
    wire [6:0] opcode = insn[6:0];
    wire [4:0] rd     = insn[11:7];
    wire [2:0] funct3 = insn[14:12];
    wire [4:0] rs1    = insn[19:15];
    wire [4:0] rs2    = insn[24:20];
    wire [6:0] funct7 = insn[31:25];

    wire [31:0] imm_i = {{20{insn[31]}}, insn[31:20]};
    wire [31:0] imm_s = {{20{insn[31]}}, insn[31:25], insn[11:7]};
    wire [31:0] imm_b = {{19{insn[31]}}, insn[31], insn[7], insn[30:25], insn[11:8], 1'b0};
    wire [31:0] imm_u = {insn[31:12], 12'd0};
    wire [31:0] imm_j = {{11{insn[31]}}, insn[31], insn[19:12], insn[20], insn[30:21], 1'b0};

    wire [31:0] pc_plus4 = {pc[31:2] + 30'd1, 2'b00};

    // -------------------------------------------------------------------------
    // Synchronous BRAM register file (1R1W, no async/sync reset on memory)
    // Read and write never occur in the same cycle.
    // -------------------------------------------------------------------------
    (* ram_style = "block", no_rw_check *)
    reg [31:0] regs [0:31];
    reg [31:0] rf_rdata;

    wire       rf_we    = (!rst) && ((state == S_INIT) || ((state == S_RETIRE) && wb_en && (rd != 5'd0)));
    wire       rf_re    = (!rst) && ((state == S_DECODE) || (state == S_READ2));
    wire [4:0] rf_waddr = (state == S_INIT) ? init_idx : rd;
    wire [31:0] rf_wdata = (state == S_INIT) ? 32'd0 : alu_res;
    wire [4:0] rf_raddr = (state == S_DECODE) ? rs1 : rs2;

    always @(posedge clk) begin
        if (rf_we)
            regs[rf_waddr] <= rf_wdata;
        if (rf_re)
            rf_rdata <= regs[rf_raddr];
    end

    wire [31:0] rs2_cur = (rs2 == 5'd0) ? 32'd0 : rf_rdata;

    // -------------------------------------------------------------------------
    // Instruction decoder (combinational from registered insn)
    // -------------------------------------------------------------------------
    reg dec_illegal;
    reg dec_ecall;
    reg dec_ebreak;
    reg dec_fence;
    reg dec_is_lui;
    reg dec_is_auipc;
    reg dec_is_jal;
    reg dec_is_jalr;
    reg dec_is_branch;
    reg dec_is_load;
    reg dec_is_store;
    reg dec_is_imm;
    reg dec_is_reg;
    reg dec_is_shift;
    reg dec_shift_left;
    reg dec_shift_arith;

    always @(*) begin
        dec_illegal     = 1'b0;
        dec_ecall       = 1'b0;
        dec_ebreak      = 1'b0;
        dec_fence       = 1'b0;
        dec_is_lui      = 1'b0;
        dec_is_auipc    = 1'b0;
        dec_is_jal      = 1'b0;
        dec_is_jalr     = 1'b0;
        dec_is_branch   = 1'b0;
        dec_is_load     = 1'b0;
        dec_is_store    = 1'b0;
        dec_is_imm      = 1'b0;
        dec_is_reg      = 1'b0;
        dec_is_shift    = 1'b0;
        dec_shift_left  = 1'b0;
        dec_shift_arith = 1'b0;

        case (opcode)
            OP_LUI: begin
                dec_is_lui = 1'b1;
            end
            OP_AUIPC: begin
                dec_is_auipc = 1'b1;
            end
            OP_JAL: begin
                dec_is_jal = 1'b1;
            end
            OP_JALR: begin
                if (funct3 == 3'b000)
                    dec_is_jalr = 1'b1;
                else
                    dec_illegal = 1'b1;
            end
            OP_BRANCH: begin
                if ((funct3 == 3'b010) || (funct3 == 3'b011))
                    dec_illegal = 1'b1;
                else
                    dec_is_branch = 1'b1;
            end
            OP_LOAD: begin
                case (funct3)
                    3'b000, 3'b001, 3'b010, 3'b100, 3'b101: dec_is_load = 1'b1;
                    default: dec_illegal = 1'b1;
                endcase
            end
            OP_STORE: begin
                case (funct3)
                    3'b000, 3'b001, 3'b010: dec_is_store = 1'b1;
                    default: dec_illegal = 1'b1;
                endcase
            end
            OP_IMM: begin
                dec_is_imm = 1'b1;
                case (funct3)
                    3'b001: begin // SLLI
                        if (funct7 == 7'b0000000) begin
                            dec_is_shift   = 1'b1;
                            dec_shift_left = 1'b1;
                        end else begin
                            dec_illegal = 1'b1;
                        end
                    end
                    3'b101: begin // SRLI / SRAI
                        if (funct7 == 7'b0000000) begin
                            dec_is_shift    = 1'b1;
                            dec_shift_arith = 1'b0;
                        end else if (funct7 == 7'b0100000) begin
                            dec_is_shift    = 1'b1;
                            dec_shift_arith = 1'b1;
                        end else begin
                            dec_illegal = 1'b1;
                        end
                    end
                    default: begin
                        // ADDI, SLTI, SLTIU, XORI, ORI, ANDI: all immediate bits valid
                    end
                endcase
            end
            OP_REG: begin
                dec_is_reg = 1'b1;
                if (funct7 == 7'b0000000) begin
                    if (funct3 == 3'b001) begin
                        dec_is_shift   = 1'b1;
                        dec_shift_left = 1'b1;
                    end else if (funct3 == 3'b101) begin
                        dec_is_shift    = 1'b1;
                        dec_shift_arith = 1'b0;
                    end
                end else if (funct7 == 7'b0100000) begin
                    if (funct3 == 3'b000) begin
                        // SUB
                    end else if (funct3 == 3'b101) begin
                        dec_is_shift    = 1'b1;
                        dec_shift_arith = 1'b1;
                    end else begin
                        dec_illegal = 1'b1;
                    end
                end else begin
                    dec_illegal = 1'b1;
                end
            end
            OP_MISC_MEM: begin
                if ((funct3 == 3'b000) || (funct3 == 3'b001))
                    dec_fence = 1'b1;
                else
                    dec_illegal = 1'b1;
            end
            OP_SYSTEM: begin
                if (insn == 32'h0000_0073)
                    dec_ecall = 1'b1;
                else if (insn == 32'h0010_0073)
                    dec_ebreak = 1'b1;
                else
                    dec_illegal = 1'b1;
            end
            default: begin
                dec_illegal = 1'b1;
            end
        endcase
    end

    // -------------------------------------------------------------------------
    // Shared 32-bit adder (AUIPC, JAL, BRANCH target, JALR, ADD/ADDI, LSU addr)
    // -------------------------------------------------------------------------
    reg [31:0] add_a;
    reg [31:0] add_b;

    always @(*) begin
        add_a = rs1_val;
        add_b = imm_i;
        if (state == S_DECODE) begin
            add_a = pc;
            add_b = dec_is_jal ? imm_j : imm_u;
        end else if (dec_is_branch) begin
            add_a = pc;
            add_b = imm_b;
        end else if (dec_is_store) begin
            add_a = rs1_val;
            add_b = imm_s;
        end else if (dec_is_reg) begin
            add_a = rs1_val;
            add_b = rs2_cur;
        end
    end

    wire [31:0] add_res = add_a + add_b;

    // -------------------------------------------------------------------------
    // Shared 33-bit subtractor / comparator (SUB, SLT/U, SLTI/U, all BRANCHes)
    // -------------------------------------------------------------------------
    wire [31:0] cmp_b = dec_is_imm ? imm_i : rs2_cur;
    wire        cmp_signed = dec_is_branch ? (!funct3[1]) : (funct3 == 3'b010);
    wire [32:0] sub_res = {cmp_signed ? rs1_val[31] : 1'b0, rs1_val}
                        - {cmp_signed ? cmp_b[31]   : 1'b0, cmp_b};
    wire        cmp_eq = (sub_res[31:0] == 32'd0);
    wire        cmp_lt = sub_res[32];

    reg br_taken;
    always @(*) begin
        case (funct3)
            3'b000:  br_taken = cmp_eq;      // BEQ
            3'b001:  br_taken = !cmp_eq;     // BNE
            3'b100:  br_taken = cmp_lt;      // BLT
            3'b101:  br_taken = !cmp_lt;     // BGE
            3'b110:  br_taken = cmp_lt;      // BLTU
            3'b111:  br_taken = !cmp_lt;     // BGEU
            default: br_taken = 1'b0;
        endcase
    end

    // Non-shift ALU result for OP_IMM and OP_REG
    reg [31:0] alu_comb;
    always @(*) begin
        case (funct3)
            3'b000:  alu_comb = (dec_is_reg && funct7[5]) ? sub_res[31:0] : add_res; // ADD/ADDI/SUB
            3'b010:  alu_comb = {31'd0, cmp_lt};                                     // SLT/SLTI
            3'b011:  alu_comb = {31'd0, cmp_lt};                                     // SLTU/SLTIU
            3'b100:  alu_comb = rs1_val ^ cmp_b;                                     // XOR/XORI
            3'b110:  alu_comb = rs1_val | cmp_b;                                     // OR/ORI
            3'b111:  alu_comb = rs1_val & cmp_b;                                     // AND/ANDI
            default: alu_comb = rs1_val;
        endcase
    end

    wire [4:0] shamt = dec_is_imm ? insn[24:20] : rs2_cur[4:0];

    // -------------------------------------------------------------------------
    // Load / Store alignment, byte-enable, and data packing logic
    // -------------------------------------------------------------------------
    wire [1:0] eff_off = add_res[1:0];
    wire       lsu_is_half = (funct3[1:0] == 2'b01);
    wire       lsu_is_word = (funct3[1:0] == 2'b10);
    wire       lsu_unaligned = (lsu_is_half && eff_off[0]) || (lsu_is_word && (eff_off != 2'b00));
    wire       lsu_crossing  = (lsu_is_half && (eff_off == 2'b11)) || (lsu_is_word && (eff_off != 2'b00));

    // Store beat 0 wstrb and wdata (from eff_off and rs2_cur in S_EXEC)
    wire [3:0] st_base_mask = lsu_is_word ? 4'b1111 : (lsu_is_half ? 4'b0011 : 4'b0001);
    wire [7:0] st_mask_b0   = {4'b0000, st_base_mask} << eff_off;
    wire [3:0] st_b0_wstrb  = st_mask_b0[3:0];

    reg [31:0] st_b0_raw;
    always @(*) begin
        case (eff_off)
            2'b00:   st_b0_raw = rs2_cur;
            2'b01:   st_b0_raw = {rs2_cur[23:0], 8'd0};
            2'b10:   st_b0_raw = {rs2_cur[15:0], 16'd0};
            default: st_b0_raw = {rs2_cur[7:0],  24'd0};
        endcase
    end

    wire [31:0] st_b0_wdata = {
        st_b0_wstrb[3] ? st_b0_raw[31:24] : 8'd0,
        st_b0_wstrb[2] ? st_b0_raw[23:16] : 8'd0,
        st_b0_wstrb[1] ? st_b0_raw[15:8]  : 8'd0,
        st_b0_wstrb[0] ? st_b0_raw[7:0]   : 8'd0
    };

    // Store beat 1 wstrb and wdata (from lsu_addr[1:0] and store_data in S_MEM_HI_REQ)
    wire [7:0] st_mask_b1  = {4'b0000, st_base_mask} << lsu_addr[1:0];
    wire [3:0] st_b1_wstrb = st_mask_b1[7:4];

    reg [31:0] st_b1_raw;
    always @(*) begin
        case (lsu_addr[1:0])
            2'b01:   st_b1_raw = {24'd0, store_data[31:24]};
            2'b10:   st_b1_raw = {16'd0, store_data[31:16]};
            default: st_b1_raw = {8'd0,  store_data[31:8]}; // 2'b11
        endcase
    end

    wire [31:0] st_b1_wdata = {
        st_b1_wstrb[3] ? st_b1_raw[31:24] : 8'd0,
        st_b1_wstrb[2] ? st_b1_raw[23:16] : 8'd0,
        st_b1_wstrb[1] ? st_b1_raw[15:8]  : 8'd0,
        st_b1_wstrb[0] ? st_b1_raw[7:0]   : 8'd0
    };

    // Load extraction: single-beat
    reg [7:0]  load_byte;
    reg [15:0] load_half_single;
    reg [31:0] load_single_res;

    always @(*) begin
        case (lsu_addr[1:0])
            2'b00:   load_byte = mem_rdata[7:0];
            2'b01:   load_byte = mem_rdata[15:8];
            2'b10:   load_byte = mem_rdata[23:16];
            default: load_byte = mem_rdata[31:24];
        endcase

        case (lsu_addr[1:0])
            2'b00:   load_half_single = mem_rdata[15:0];
            2'b01:   load_half_single = mem_rdata[23:8];
            default: load_half_single = mem_rdata[31:16]; // 2'b10
        endcase

        case (funct3)
            3'b000:  load_single_res = {{24{load_byte[7]}}, load_byte};               // LB
            3'b001:  load_single_res = {{16{load_half_single[15]}}, load_half_single}; // LH
            3'b010:  load_single_res = mem_rdata;                                     // LW
            3'b100:  load_single_res = {24'd0, load_byte};                            // LBU
            default: load_single_res = {16'd0, load_half_single};                     // LHU
        endcase
    end

    // Load extraction: split (beat 0 word in alu_res, beat 1 word in mem_rdata)
    reg [31:0] load_split_word;
    reg [31:0] load_split_res;

    always @(*) begin
        case (lsu_addr[1:0])
            2'b01:   load_split_word = {mem_rdata[7:0],  alu_res[31:8]};
            2'b10:   load_split_word = {mem_rdata[15:0], alu_res[31:16]};
            default: load_split_word = {mem_rdata[23:0], alu_res[31:24]}; // 2'b11
        endcase

        case (funct3)
            3'b001:  load_split_res = {{16{load_split_word[15]}}, load_split_word[15:0]}; // LH @ off 3
            3'b101:  load_split_res = {16'd0, load_split_word[15:0]};                     // LHU @ off 3
            default: load_split_res = load_split_word;                                    // LW @ off 1,2,3
        endcase
    end

    wire [31:0] lsu_hi_addr = {lsu_addr[31:2] + 30'd1, 2'b00};

    // -------------------------------------------------------------------------
    // Main multicycle FSM
    // -------------------------------------------------------------------------
    always @(posedge clk) begin
        if (rst) begin
            state         <= S_INIT;
            init_idx      <= 5'd0;
            pc            <= 32'd0;
            insn          <= 32'd0;
            rs1_val       <= 32'd0;
            alu_res       <= 32'd0;
            next_pc_reg   <= 32'd0;
            lsu_addr      <= 32'd0;
            store_data    <= 32'd0;
            shift_cnt     <= 5'd0;
            shift_left    <= 1'b0;
            shift_arith   <= 1'b0;
            lsu_need_hi   <= 1'b0;
            lsu_beat      <= 1'b0;
            wb_en         <= 1'b0;
            mem_valid     <= 1'b0;
            mem_instr     <= 1'b0;
            mem_addr      <= 32'd0;
            mem_wdata     <= 32'd0;
            mem_wstrb     <= 4'b0000;
            trap          <= 1'b0;
            trap_cause    <= 4'd0;
            trace_valid   <= 1'b0;
            trace_pc      <= 32'd0;
            trace_insn    <= 32'd0;
            trace_next_pc <= 32'd0;
            trace_rd_data <= 32'd0;
            trace_rd      <= 5'd0;
        end else begin
            // Default: trace_valid is a single-cycle pulse emitted only on S_RETIRE
            trace_valid <= 1'b0;

            case (state)
                // Sequentially clear all 32 BRAM register entries after reset
                S_INIT: begin
                    if (init_idx == 5'd31) begin
                        state <= S_FETCH_REQ;
                    end else begin
                        init_idx <= init_idx + 5'd1;
                    end
                end

                // Issue instruction fetch (always strictly after prior trace_valid pulse)
                S_FETCH_REQ: begin
                    mem_valid <= 1'b1;
                    mem_instr <= 1'b1;
                    mem_addr  <= {pc[31:2], 2'b00};
                    mem_wdata <= 32'd0;
                    mem_wstrb <= 4'b0000;
                    state     <= S_FETCH_WAIT;
                end

                // Wait for instruction fetch completion
                S_FETCH_WAIT: begin
                    if (mem_ready) begin
                        mem_valid <= 1'b0;
                        mem_instr <= 1'b0;
                        if (mem_err) begin
                            trap       <= 1'b1;
                            trap_cause <= CAUSE_FETCH_FAULT;
                            state      <= S_TRAP;
                        end else begin
                            insn  <= mem_rdata;
                            state <= S_DECODE;
                        end
                    end
                end

                // Decode instruction; BRAM synchronously reads regs[rs1] on this edge
                S_DECODE: begin
                    if (dec_illegal) begin
                        trap       <= 1'b1;
                        trap_cause <= CAUSE_ILLEGAL;
                        state      <= S_TRAP;
                    end else if (dec_ecall) begin
                        trap       <= 1'b1;
                        trap_cause <= CAUSE_ECALL;
                        state      <= S_TRAP;
                    end else if (dec_ebreak) begin
                        trap       <= 1'b1;
                        trap_cause <= CAUSE_BREAKPOINT;
                        state      <= S_TRAP;
                    end else if (dec_fence) begin
                        wb_en       <= 1'b0;
                        next_pc_reg <= pc_plus4;
                        state       <= S_RETIRE;
                    end else if (dec_is_lui) begin
                        alu_res     <= imm_u;
                        wb_en       <= 1'b1;
                        next_pc_reg <= pc_plus4;
                        state       <= S_RETIRE;
                    end else if (dec_is_auipc) begin
                        alu_res     <= add_res;
                        wb_en       <= 1'b1;
                        next_pc_reg <= pc_plus4;
                        state       <= S_RETIRE;
                    end else if (dec_is_jal) begin
                        if (add_res[1]) begin
                            trap       <= 1'b1;
                            trap_cause <= CAUSE_FETCH_MISALIGN;
                            state      <= S_TRAP;
                        end else begin
                            alu_res     <= pc_plus4;
                            wb_en       <= 1'b1;
                            next_pc_reg <= add_res;
                            state       <= S_RETIRE;
                        end
                    end else begin
                        state <= S_READ2;
                    end
                end

                // Latch rs1 value (x0 forced to 0); BRAM synchronously reads regs[rs2] on this edge
                S_READ2: begin
                    rs1_val <= (rs1 == 5'd0) ? 32'd0 : rf_rdata;
                    state   <= S_EXEC;
                end

                // Execute ALU / branch / JALR / load-store address generation
                S_EXEC: begin
                    if (dec_is_jalr) begin
                        if (add_res[1]) begin
                            trap       <= 1'b1;
                            trap_cause <= CAUSE_FETCH_MISALIGN;
                            state      <= S_TRAP;
                        end else begin
                            alu_res     <= pc_plus4;
                            wb_en       <= 1'b1;
                            next_pc_reg <= {add_res[31:1], 1'b0};
                            state       <= S_RETIRE;
                        end
                    end else if (dec_is_branch) begin
                        if (br_taken && add_res[1]) begin
                            trap       <= 1'b1;
                            trap_cause <= CAUSE_FETCH_MISALIGN;
                            state      <= S_TRAP;
                        end else begin
                            wb_en       <= 1'b0;
                            next_pc_reg <= br_taken ? add_res : pc_plus4;
                            state       <= S_RETIRE;
                        end
                    end else if (dec_is_load || dec_is_store) begin
                        if (lsu_unaligned && add_res[31]) begin
                            trap       <= 1'b1;
                            trap_cause <= dec_is_store ? CAUSE_STORE_MISALIGN : CAUSE_LOAD_MISALIGN;
                            state      <= S_TRAP;
                        end else begin
                            lsu_addr    <= add_res;
                            lsu_need_hi <= lsu_crossing;
                            lsu_beat    <= 1'b0;
                            store_data  <= rs2_cur;
                            mem_valid   <= 1'b1;
                            mem_instr   <= 1'b0;
                            mem_addr    <= {add_res[31:2], 2'b00};
                            if (dec_is_load) begin
                                mem_wstrb <= 4'b0000;
                                mem_wdata <= 32'd0;
                                state     <= S_LOAD_WAIT;
                            end else begin
                                mem_wstrb <= st_b0_wstrb;
                                mem_wdata <= st_b0_wdata;
                                state     <= S_STORE_WAIT;
                            end
                        end
                    end else if (dec_is_shift) begin
                        alu_res     <= rs1_val;
                        wb_en       <= 1'b1;
                        next_pc_reg <= pc_plus4;
                        shift_left  <= dec_shift_left;
                        shift_arith <= dec_shift_arith;
                        if (shamt == 5'd0) begin
                            state <= S_RETIRE;
                        end else begin
                            shift_cnt <= shamt;
                            state     <= S_SHIFT;
                        end
                    end else begin
                        // Non-shift OP_IMM and OP_REG
                        alu_res     <= alu_comb;
                        wb_en       <= 1'b1;
                        next_pc_reg <= pc_plus4;
                        state       <= S_RETIRE;
                    end
                end

                // Iterative 1-bit-per-cycle shifter
                S_SHIFT: begin
                    if (shift_left)
                        alu_res <= {alu_res[30:0], 1'b0};
                    else
                        alu_res <= {shift_arith ? alu_res[31] : 1'b0, alu_res[31:1]};

                    if (shift_cnt == 5'd1) begin
                        shift_cnt <= 5'd0;
                        state     <= S_RETIRE;
                    end else begin
                        shift_cnt <= shift_cnt - 5'd1;
                    end
                end

                // Wait for data load beat (low aligned word, then optional high aligned word)
                S_LOAD_WAIT: begin
                    if (mem_ready) begin
                        mem_valid <= 1'b0;
                        if (mem_err) begin
                            trap       <= 1'b1;
                            trap_cause <= CAUSE_LOAD_FAULT;
                            state      <= S_TRAP;
                        end else if ((!lsu_beat) && lsu_need_hi) begin
                            alu_res  <= mem_rdata;
                            lsu_beat <= 1'b1;
                            state    <= S_MEM_HI_REQ;
                        end else begin
                            alu_res     <= lsu_beat ? load_split_res : load_single_res;
                            wb_en       <= 1'b1;
                            next_pc_reg <= pc_plus4;
                            state       <= S_RETIRE;
                        end
                    end
                end

                // Wait for data store beat (low aligned word, then optional high aligned word)
                S_STORE_WAIT: begin
                    if (mem_ready) begin
                        mem_valid <= 1'b0;
                        mem_wstrb <= 4'b0000;
                        if (mem_err) begin
                            trap       <= 1'b1;
                            trap_cause <= CAUSE_STORE_FAULT;
                            state      <= S_TRAP;
                        end else if ((!lsu_beat) && lsu_need_hi) begin
                            lsu_beat <= 1'b1;
                            state    <= S_MEM_HI_REQ;
                        end else begin
                            wb_en       <= 1'b0;
                            next_pc_reg <= pc_plus4;
                            state       <= S_RETIRE;
                        end
                    end
                end

                // Issue second (high aligned word) beat of a crossing misaligned load/store
                S_MEM_HI_REQ: begin
                    mem_valid <= 1'b1;
                    mem_instr <= 1'b0;
                    mem_addr  <= lsu_hi_addr;
                    if (dec_is_load) begin
                        mem_wstrb <= 4'b0000;
                        mem_wdata <= 32'd0;
                        state     <= S_LOAD_WAIT;
                    end else begin
                        mem_wstrb <= st_b1_wstrb;
                        mem_wdata <= st_b1_wdata;
                        state     <= S_STORE_WAIT;
                    end
                end

                // Retire instruction: commit GPR (via rf_we), advance PC, emit trace pulse
                S_RETIRE: begin
                    pc            <= next_pc_reg;
                    trace_valid   <= 1'b1;
                    trace_pc      <= pc;
                    trace_insn    <= insn;
                    trace_next_pc <= next_pc_reg;
                    trace_rd      <= (wb_en && (rd != 5'd0)) ? rd : 5'd0;
                    trace_rd_data <= (wb_en && (rd != 5'd0)) ? alu_res : 32'd0;
                    state         <= S_FETCH_REQ;
                end

                // Sticky terminal trap state; no bus requests, exit only on synchronous reset
                S_TRAP: begin
                    mem_valid <= 1'b0;
                    mem_instr <= 1'b0;
                    mem_wstrb <= 4'b0000;
                end

                default: begin
                    trap       <= 1'b1;
                    trap_cause <= CAUSE_ILLEGAL;
                    mem_valid  <= 1'b0;
                    mem_instr  <= 1'b0;
                    mem_wstrb  <= 4'b0000;
                    state      <= S_TRAP;
                end
            endcase
        end
    end

endmodule
