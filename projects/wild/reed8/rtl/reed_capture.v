`default_nettype none

// Reed 8 eight-channel logic analyzer capture engine.
//
// Cycle timing:
//   - All 8 probe bits pass through a two-stage rising-edge synchronizer
//     (probe_sync1 -> probe_sync2). Control, trigger, and write paths sample
//     probe_sync2 exclusively; probes never feeds control logic directly.
//   - On a rising edge with arm=1 (when rst=0, abort=0, busy=0, and the
//     configuration is legal: pre <= count_m1 and (!edge_mode || mask != 0)),
//     configuration is latched, old status is cleared, busy is asserted, and
//     div_cnt is loaded with div_m1.
//   - The first synchronized octet (probe_sync2) is captured D = div_m1 + 1
//     rising clock edges after arm, and every D clocks thereafter.
//   - On each sample beat, probe_sync2 is written directly to physical byte
//     address wr_ptr in the 64 KiB SPRAM ring buffer. Trigger evaluation is
//     inhibited until P = pre real samples have been stored (pre_rem == 0).
//   - In level mode, a match occurs when ((probe_sync2 ^ cfg_value) & cfg_mask) == 0
//     (zero mask triggers unconditionally once prefill completes).
//   - In edge mode, a previous real sampled octet must exist (have_prev=1),
//     the level condition must have been false on that previous sample, and
//     true on the current sample.
//   - On trigger, start_addr <= wr_ptr - cfg_pre (mod 65536) so the trigger
//     octet is at logical index P and the oldest retained octet is at index 0.
//   - When the final sample (N - P - 1 = count_m1 - pre samples after trigger,
//     or the trigger sample itself when count_m1 == pre) is written, done is
//     asserted and busy is cleared on that same rising clock edge.
//   - Readout: when done=1 (busy=0, WREN=0 on both banks), rd_phys_addr =
//     start_addr + rd_index (mod 65536) feeds both SPRAM banks combinationally.
//     One rising clock edge after rd_index (and done) is stable, both banks
//     output DATAOUT and rd_bank_q/rd_byte_q select the target byte onto
//     rd_data (1-cycle latency, well within the 2-edge contract).
//
// Bank and byte address mapping (64 KiB across two 16K x 16-bit SB_SPRAM256KA):
//   - phys_addr[15]   : bank select (0 = u_bank0 [0..32767], 1 = u_bank1 [32768..65535])
//   - phys_addr[14:1] : 14-bit word ADDRESS (0..16383)
//   - phys_addr[0]    : byte lane (0 = DATA[7:0], MASKWREN = 4'b0011;
//                                  1 = DATA[15:8], MASKWREN = 4'b1100)
//   - Power controls  : CHIPSELECT = 1'b1, STANDBY = 1'b0 (active-high),
//                       SLEEP = 1'b0 (active-high), POWEROFF = 1'b1 (active-low).

module reed_capture (
    input  wire        clk,
    input  wire        rst,
    input  wire        arm,
    input  wire        abort,
    input  wire        edge_mode,
    input  wire [7:0]  probes,
    input  wire [7:0]  mask,
    input  wire [7:0]  value,
    input  wire [15:0] div_m1,
    input  wire [15:0] count_m1,
    input  wire [15:0] pre,
    input  wire [15:0] rd_index,
    output wire [7:0]  rd_data,
    output reg         busy,
    output reg         triggered,
    output reg         done
);
    // Two-stage input synchronizer for probes.
    reg [7:0] probe_sync1;
    reg [7:0] probe_sync2;

    always @(posedge clk) begin
        if (rst) begin
            probe_sync1 <= 8'h00;
            probe_sync2 <= 8'h00;
        end else begin
            probe_sync1 <= probes;
            probe_sync2 <= probe_sync1;
        end
    end

    // Latched acquisition configuration.
    reg [15:0] cfg_div_m1;
    reg [15:0] cfg_pre;
    reg [7:0]  cfg_mask;
    reg [7:0]  cfg_value;
    reg        cfg_edge;

    // Acquisition counters and pointers.
    reg [15:0] div_cnt;
    reg [15:0] pre_rem;
    reg [15:0] post_rem;
    reg [15:0] wr_ptr;
    reg [15:0] start_addr;
    reg        have_prev;
    reg        prev_match;

    // Legal configuration:
    //   N = {1'b0, count_m1} + 17'd1 in [1, 65536], P = pre in [0, 65535].
    //   0 <= P < N <= 65536 is identically pre <= count_m1.
    //   Edge mode additionally requires a nonzero mask.
    wire legal_cfg = (pre <= count_m1) && (!edge_mode || (mask != 8'h00));

    // Sample timing and trigger evaluation (using probe_sync2 only).
    wire sample_tick  = busy && (div_cnt == 16'd0);
    wire mem_wr_en    = sample_tick && !rst && !abort;
    wire cur_match    = (((probe_sync2 ^ cfg_value) & cfg_mask) == 8'h00);
    wire trig_cond    = cfg_edge ? (have_prev && !prev_match && cur_match) : cur_match;
    wire post_hi_zero = (post_rem[15:1] == 15'd0);
    wire post_is_zero = post_hi_zero && !post_rem[0];
    wire post_is_one  = post_hi_zero &&  post_rem[0];

    always @(posedge clk) begin
        if (rst) begin
            busy       <= 1'b0;
            triggered  <= 1'b0;
            done       <= 1'b0;
            cfg_div_m1 <= 16'd0;
            cfg_pre    <= 16'd0;
            cfg_mask   <= 8'h00;
            cfg_value  <= 8'h00;
            cfg_edge   <= 1'b0;
            div_cnt    <= 16'd0;
            pre_rem    <= 16'd0;
            post_rem   <= 16'd0;
            wr_ptr     <= 16'd0;
            start_addr <= 16'd0;
            have_prev  <= 1'b0;
            prev_match <= 1'b0;
        end else if (abort) begin
            busy       <= 1'b0;
            triggered  <= 1'b0;
            done       <= 1'b0;
        end else if (arm && !busy && legal_cfg) begin
            busy       <= 1'b1;
            triggered  <= 1'b0;
            done       <= 1'b0;
            cfg_div_m1 <= div_m1;
            cfg_pre    <= pre;
            cfg_mask   <= mask;
            cfg_value  <= value;
            cfg_edge   <= edge_mode;
            div_cnt    <= div_m1;
            pre_rem    <= pre;
            post_rem   <= count_m1 - pre;
            wr_ptr     <= 16'd0;
            have_prev  <= 1'b0;
            prev_match <= 1'b0;
        end else if (busy) begin
            if (div_cnt != 16'd0) begin
                div_cnt <= div_cnt - 16'd1;
            end else begin
                div_cnt    <= cfg_div_m1;
                wr_ptr     <= wr_ptr + 16'd1;
                have_prev  <= 1'b1;
                prev_match <= cur_match;

                if (!triggered) begin
                    if (pre_rem != 16'd0) begin
                        pre_rem <= pre_rem - 16'd1;
                    end else if (trig_cond) begin
                        start_addr <= wr_ptr - cfg_pre;
                        triggered  <= 1'b1;
                        if (post_is_zero) begin
                            done <= 1'b1;
                            busy <= 1'b0;
                        end
                    end
                end else begin
                    if (post_is_one) begin
                        post_rem <= 16'd0;
                        done     <= 1'b1;
                        busy     <= 1'b0;
                    end else begin
                        post_rem <= post_rem - 16'd1;
                    end
                end
            end
        end
    end

    // Physical address mapping and SPRAM control.
    wire [15:0] rd_phys_addr = start_addr + rd_index;
    wire [13:0] mem_addr     = mem_wr_en ? wr_ptr[14:1] : rd_phys_addr[14:1];
    wire [15:0] mem_wdata    = {probe_sync2, probe_sync2};
    wire [3:0]  mem_maskwren = wr_ptr[0] ? 4'b1100 : 4'b0011;
    wire        bank0_wren   = mem_wr_en && !wr_ptr[15];
    wire        bank1_wren   = mem_wr_en &&  wr_ptr[15];

    wire [15:0] bank0_dout;
    wire [15:0] bank1_dout;

    reed_spram_bank u_bank0 (
        .ADDRESS    (mem_addr),
        .DATAIN     (mem_wdata),
        .MASKWREN   (mem_maskwren),
        .WREN       (bank0_wren),
        .CHIPSELECT (1'b1),
        .CLOCK      (clk),
        .STANDBY    (1'b0),
        .SLEEP      (1'b0),
        .POWEROFF   (1'b1),
        .DATAOUT    (bank0_dout)
    );

    reed_spram_bank u_bank1 (
        .ADDRESS    (mem_addr),
        .DATAIN     (mem_wdata),
        .MASKWREN   (mem_maskwren),
        .WREN       (bank1_wren),
        .CHIPSELECT (1'b1),
        .CLOCK      (clk),
        .STANDBY    (1'b0),
        .SLEEP      (1'b0),
        .POWEROFF   (1'b1),
        .DATAOUT    (bank1_dout)
    );

    // Coherent synchronous read path: register bank and byte lane selectors on
    // the same rising clock edge as SPRAM DATAOUT.
    reg rd_bank_q;
    reg rd_byte_q;

    always @(posedge clk) begin
        if (rst) begin
            rd_bank_q <= 1'b0;
            rd_byte_q <= 1'b0;
        end else begin
            rd_bank_q <= rd_phys_addr[15];
            rd_byte_q <= rd_phys_addr[0];
        end
    end

    wire [15:0] rd_word = rd_bank_q ? bank1_dout : bank0_dout;
    assign rd_data = rd_byte_q ? rd_word[15:8] : rd_word[7:0];
endmodule

// Identical wrapper for both real iCE40UP5K hardware / IceStorm cells_sim.v
// and portable REED_SIM simulation.
module reed_spram_bank (
    input  wire [13:0] ADDRESS,
    input  wire [15:0] DATAIN,
    input  wire [3:0]  MASKWREN,
    input  wire        WREN,
    input  wire        CHIPSELECT,
    input  wire        CLOCK,
    input  wire        STANDBY,
    input  wire        SLEEP,
    input  wire        POWEROFF,
    output wire [15:0] DATAOUT
);
`ifdef REED_SIM
    reg [15:0] mem [0:16383];
    reg [15:0] dout_r;
    wire off = SLEEP || !POWEROFF;

    always @(posedge CLOCK) begin
        if (off) begin
            dout_r <= 16'h0000;
        end else if (CHIPSELECT && !STANDBY && !WREN) begin
            dout_r <= mem[ADDRESS];
        end else begin
            if (CHIPSELECT && !STANDBY && WREN) begin
                if (MASKWREN[0]) mem[ADDRESS][3:0]   <= DATAIN[3:0];
                if (MASKWREN[1]) mem[ADDRESS][7:4]   <= DATAIN[7:4];
                if (MASKWREN[2]) mem[ADDRESS][11:8]  <= DATAIN[11:8];
                if (MASKWREN[3]) mem[ADDRESS][15:12] <= DATAIN[15:12];
            end
            dout_r <= 16'hxxxx;
        end
    end

    assign DATAOUT = off ? 16'h0000 : dout_r;
`else
    SB_SPRAM256KA u_spram (
        .ADDRESS    (ADDRESS),
        .DATAIN     (DATAIN),
        .MASKWREN   (MASKWREN),
        .WREN       (WREN),
        .CHIPSELECT (CHIPSELECT),
        .CLOCK      (CLOCK),
        .STANDBY    (STANDBY),
        .SLEEP      (SLEEP),
        .POWEROFF   (POWEROFF),
        .DATAOUT    (DATAOUT)
    );
`endif
endmodule

`default_nettype wire
