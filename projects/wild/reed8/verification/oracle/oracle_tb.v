`timescale 1ns/1ps

// This simulation sees only the public CPU pins. It has the program and the
// initial memory image, but no reference events or expected register values.
module oracle_tb;
    parameter integer WORDS = 4096;
    localparam [31:0] DATA_START = 32'h40000000;
    localparam integer DATA_WORDS = 2048;
    reg [31:0] code [0:WORDS-1];
    reg [31:0] data [0:DATA_WORDS-1];
    reg clk = 0;
    reg rst = 1;
    always #5 clk = ~clk;

    wire mem_valid, mem_instr, trace_valid, trap;
    wire [31:0] mem_addr, mem_wdata, trace_pc, trace_insn;
    wire [31:0] trace_next_pc, trace_rd_data;
    wire [4:0] trace_rd;
    wire [3:0] mem_wstrb, trap_cause;
    reg mem_ready = 0, mem_err = 0;
    reg [31:0] mem_rdata = 0;

    reed_cpu dut (
        .clk(clk), .rst(rst),
        .mem_valid(mem_valid), .mem_instr(mem_instr),
        .mem_addr(mem_addr), .mem_wdata(mem_wdata), .mem_wstrb(mem_wstrb),
        .mem_ready(mem_ready), .mem_err(mem_err), .mem_rdata(mem_rdata),
        .trap(trap), .trap_cause(trap_cause), .trace_valid(trace_valid),
        .trace_pc(trace_pc), .trace_insn(trace_insn), .trace_next_pc(trace_next_pc),
        .trace_rd(trace_rd), .trace_rd_data(trace_rd_data)
    );

    integer fd, wait_max, watchdog, ticks = 0, quiet = 0;
    integer limit, retired = 0;
    integer delay_left = 0, streak = 0, longest = 0, trap_ticks = 0;
    integer wait_fetch = 0, wait_read = 0, wait_write = 0, immediate = 0;
    integer index;
    reg [31:0] random_state;
    reg pending = 0;
    reg [68:0] held;
    wire [68:0] request = {mem_instr, mem_addr, mem_wstrb, mem_wdata};
    wire [31:0] enabled = {{8{mem_wstrb[3]}}, {8{mem_wstrb[2]}},
                           {8{mem_wstrb[1]}}, {8{mem_wstrb[0]}}};
    wire [31:0] selected_write = enabled & mem_wdata;
    wire code_address = mem_addr[31:2] < WORDS;
    wire data_address = mem_addr >= DATA_START && mem_addr < DATA_START + 4*DATA_WORDS;

    initial begin
        if (!$value$plusargs("SEED=%h", random_state) || random_state == 0)
            $fatal(1, "require nonzero +SEED in hex");
        if (!$value$plusargs("WAIT=%d", wait_max) || wait_max < 0)
            $fatal(1, "require +WAIT in decimal");
        if (!$value$plusargs("WATCHDOG=%d", watchdog) || watchdog <= 0)
            $fatal(1, "require positive +WATCHDOG in decimal");
        if (!$value$plusargs("LIMIT=%d", limit) || limit <= 0)
            $fatal(1, "require positive +LIMIT in decimal");
        $readmemh("code.hex", code, 0, WORDS-1);
        $readmemh("data.hex", data, 0, DATA_WORDS-1);
        fd = $fopen("observed.tsv", "w");
        if (!fd) $fatal(1, "cannot open observed.tsv");
        repeat (4) @(posedge clk);
        #1 rst = 0;
    end

    // Drive at the opposite edge. Invalid cycles have changing return data
    // and an error indication. The CPU may only sample them on acceptance.
    always @(negedge clk) begin
        if (!rst) begin
            random_state = random_state ^ (random_state << 13);
            random_state = random_state ^ (random_state >> 17);
            random_state = random_state ^ (random_state << 5);
            mem_ready = 0;
            mem_err = 1;
            mem_rdata = random_state;
            if (mem_valid === 1'b1) begin
                if (pending)
                    delay_left = delay_left - 1;
                else
                    delay_left = random_state % (wait_max + 1);
                if (delay_left == 0) begin
                    mem_ready = 1;
                    mem_err = 0;
                    if (mem_instr && code_address)
                        mem_rdata = code[mem_addr[31:2]];
                    else if (!mem_instr && data_address)
                        mem_rdata = data[(mem_addr-DATA_START) >> 2];
                    else
                        mem_err = 1;
                end
            end
        end
    end

    always @(posedge clk) begin
        if (!rst) begin
            ticks = ticks + 1;
            quiet = quiet + 1;
            if (mem_valid !== 1'b1 && mem_valid !== 1'b0)
                $fatal(1, "cycle %0d unknown mem_valid", ticks);
            if (pending && (!mem_valid || request !== held))
                $fatal(1, "cycle %0d request dropped/changed while stalled held=%h actual=%h valid=%b",
                       ticks, held, request, mem_valid);
            pending = 0;
            if (mem_valid) begin
                if ((^{mem_addr, mem_instr, mem_wstrb, selected_write}) === 1'bx)
                    $fatal(1, "cycle %0d unknown active request field %h", ticks, request);
                if (mem_addr[1:0] != 0)
                    $fatal(1, "cycle %0d unaligned bus address %h", ticks, mem_addr);
                if (mem_instr && mem_wstrb != 0)
                    $fatal(1, "cycle %0d instruction write %h", ticks, mem_addr);
                if (!mem_ready) begin
                    pending = 1;
                    held = request;
                    streak = streak + 1;
                    if (streak > longest) longest = streak;
                    if (mem_instr) wait_fetch = wait_fetch + 1;
                    else if (!mem_wstrb) wait_read = wait_read + 1;
                    else wait_write = wait_write + 1;
                end else begin
                    if (streak == 0) immediate = immediate + 1;
                    streak = 0;
                    if (mem_err || (^mem_rdata) === 1'bx)
                        $fatal(1, "cycle %0d invalid access instr=%b addr=%h mask=%h",
                               ticks, mem_instr, mem_addr, mem_wstrb);
                    if (mem_instr) begin
                        $fdisplay(fd, "%0d\tF\t%08x\t%08x", ticks, mem_addr, mem_rdata);
                    end else begin
                        $fdisplay(fd, "%0d\tD\t%08x\t%01x\t%08x", ticks, mem_addr,
                                  mem_wstrb, mem_wstrb ? selected_write : mem_rdata);
                        if (mem_wstrb) begin
                            index = (mem_addr - DATA_START) >> 2;
                            // Apply writes to the simulation RAM, independently
                            // of the byte-addressed reference implementation.
                            data[index] <= (data[index] & ~enabled) | selected_write;
                        end
                    end
                end
            end

            // Bus acceptance uses pre-edge values. Registered retirement and
            // terminal trap outputs are sampled only after NBA updates.
            #1;
            if ((^{trace_valid, trap}) === 1'bx)
                $fatal(1, "cycle %0d unknown retirement/trap indication", ticks);
            if (trace_valid) begin
                if ((^{trace_pc, trace_insn, trace_next_pc, trace_rd, trace_rd_data}) === 1'bx)
                    $fatal(1, "cycle %0d unknown retirement field", ticks);
                $fdisplay(fd, "%0d\tR\t%08x\t%08x\t%08x\t%02x\t%08x", ticks,
                          trace_pc, trace_insn, trace_next_pc, trace_rd, trace_rd_data);
                retired = retired + 1;
                if (retired > limit)
                    $fatal(1, "cycle %0d retirement limit exceeded", ticks);
                quiet = 0;
            end
            if (trap) begin
                if (trap_ticks == 0)
                    $fdisplay(fd, "%0d\tT\t%01x", ticks, trap_cause);
                if (trap_cause !== 4'd3 || trace_valid || mem_valid !== 1'b0)
                    $fatal(1, "cycle %0d terminal cause=%h trace=%b request=%b",
                           ticks, trap_cause, trace_valid, mem_valid);
                trap_ticks = trap_ticks + 1;
                if (trap_ticks == 8) begin
                    $fdisplay(fd, "%0d\tEND\t%0d\t%0d\t%0d\t%0d\t%0d", ticks,
                              wait_fetch, wait_read, wait_write, longest, immediate);
                    $fclose(fd);
                    $finish;
                end
            end else if (trap_ticks)
                $fatal(1, "cycle %0d terminal trap cleared", ticks);
            if (quiet > watchdog)
                $fatal(1, "cycle %0d no retirement for %0d clocks", ticks, quiet);
        end
    end
endmodule
