// Reed 8 top-level SoC: reset sequencer, 8 KiB unified EBR, MMIO interconnect,
// and integration of cpu (reed_cpu), capture (reed_capture), and uart (reed_uart).

module reed_top #(
    parameter MEMFILE = "firmware.hex",
    parameter CLKS_PER_BIT = 104
) (
    input  wire       clk,
    input  wire       btn_n,
    input  wire       uart_rx,
    output wire       uart_tx,
    input  wire [7:0] probes,
    output wire       led_g_n,
    output wire       led_r_n
);

    // -------------------------------------------------------------------------
    // Reset generation: power-up counter + 2-FF synchronized active-low button.
    // All reset-chain flip-flops initialize to 0 (matching native iCE40 SB_DFF
    // power-up state), so rst = ~rst_n_q starts asserted (1) at power-up/t=0.
    // Reset does not clear or reload EBR contents.
    // -------------------------------------------------------------------------
    reg [4:0] por_cnt  = 5'd0;
    reg [1:0] btn_sync = 2'b00;
    reg       rst_n_q  = 1'b0;
    wire      rst;

    always @(posedge clk) begin
        btn_sync <= {btn_sync[0], ~btn_n};
        if (por_cnt != 5'd31) begin
            por_cnt <= por_cnt + 5'd1;
        end
        rst_n_q <= (por_cnt == 5'd31) && !btn_sync[1];
    end

    assign rst = ~rst_n_q;

    // -------------------------------------------------------------------------
    // CPU bus wires and submodule signals
    // -------------------------------------------------------------------------
    wire        mem_valid;
    wire        mem_instr;
    wire [31:0] mem_addr;
    wire [31:0] mem_wdata;
    wire [3:0]  mem_wstrb;
    wire        mem_ready;
    wire        mem_err;
    wire [31:0] mem_rdata;
    wire        cpu_trap;

    reg         uart_tx_valid_q;
    reg  [7:0]  uart_tx_data_q;
    wire        uart_tx_ready;
    wire        uart_rx_valid;
    wire [7:0]  uart_rx_data;
    reg         uart_rx_pop_q;
    wire        uart_rx_error;
    reg         uart_clear_error_q;

    reg         cap_arm_q;
    reg         cap_abort_q;
    reg         cap_edge_mode;
    reg  [7:0]  cap_mask;
    reg  [7:0]  cap_value;
    reg  [15:0] cap_div_m1;
    reg  [15:0] cap_count_m1;
    reg  [15:0] cap_pre;
    reg  [15:0] cap_rd_index;
    wire [7:0]  cap_rd_data;
    wire        cap_busy;
    wire        cap_triggered;
    wire        cap_done;

    // Status LEDs (active low): green while capture busy, red on CPU trap.
    assign led_g_n = ~cap_busy;
    assign led_r_n = ~cpu_trap;

    // -------------------------------------------------------------------------
    // Submodule instantiations (binding instance names: cpu, capture, uart)
    // -------------------------------------------------------------------------
    reed_cpu cpu (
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
        .trap          (cpu_trap),
        .trap_cause    (),
        .trace_valid   (),
        .trace_pc      (),
        .trace_insn    (),
        .trace_next_pc (),
        .trace_rd_data (),
        .trace_rd      ()
    );

    reed_capture capture (
        .clk       (clk),
        .rst       (rst),
        .arm       (cap_arm_q),
        .abort     (cap_abort_q),
        .edge_mode (cap_edge_mode),
        .probes    (probes),
        .mask      (cap_mask),
        .value     (cap_value),
        .div_m1    (cap_div_m1),
        .count_m1  (cap_count_m1),
        .pre       (cap_pre),
        .rd_index  (cap_rd_index),
        .rd_data   (cap_rd_data),
        .busy      (cap_busy),
        .triggered (cap_triggered),
        .done      (cap_done)
    );

    reed_uart #(
        .CLKS_PER_BIT (CLKS_PER_BIT)
    ) uart (
        .clk         (clk),
        .rst         (rst),
        .rx          (uart_rx),
        .tx          (uart_tx),
        .tx_valid    (uart_tx_valid_q),
        .tx_data     (uart_tx_data_q),
        .tx_ready    (uart_tx_ready),
        .rx_valid    (uart_rx_valid),
        .rx_data     (uart_rx_data),
        .rx_pop      (uart_rx_pop_q),
        .rx_error    (uart_rx_error),
        .clear_error (uart_clear_error_q)
    );

    // -------------------------------------------------------------------------
    // Free-running 32-bit cycle counter since reset (MMIO 0x8000_0010)
    // -------------------------------------------------------------------------
    reg [31:0] cycle_cnt;

    always @(posedge clk) begin
        if (rst) begin
            cycle_cnt <= 32'd0;
        end else begin
            cycle_cnt <= cycle_cnt + 32'd1;
        end
    end

    // -------------------------------------------------------------------------
    // Bus FSM and address decode
    // -------------------------------------------------------------------------
    localparam [1:0] BUS_IDLE    = 2'd0;
    localparam [1:0] BUS_RESP    = 2'd1;
    localparam [1:0] BUS_WAIT_TX = 2'd2;

    reg [1:0]  bus_state;
    reg        bus_ready;
    reg        bus_err;
    reg        bus_rdata_from_ram;
    reg [31:0] mmio_rdata;

    wire       addr_aligned  = (mem_addr[1:0] == 2'b00);
    wire       is_read       = (mem_wstrb == 4'b0000);
    wire       is_full_wr    = (mem_wstrb == 4'b1111);

    // Unified 8 KiB EBR: 0x0000_0000 .. 0x0000_1FFF (2048 x 32-bit words)
    wire        ram_addr_hit  = (mem_addr[31:13] == 19'd0) && addr_aligned;
    wire        ram_read_ok   = ram_addr_hit && is_read;
    wire        ram_write_ok  = ram_addr_hit && !mem_instr && !is_read;
    wire [10:0] ram_word_addr = mem_addr[12:2];

    // MMIO region: 0x8000_0000 .. 0x8000_003F (data-only, aligned, 32-bit words)
    wire       mmio_base_hit = (mem_addr[31:6] == 26'h200_0000) && addr_aligned && !mem_instr;
    wire [3:0] mmio_reg      = mem_addr[5:2];
    wire       mmio_rd_ok    = mmio_base_hit && is_read;
    wire       mmio_wr_ok    = mmio_base_hit && is_full_wr;

    wire mmio_uart_stat_rd = mmio_rd_ok && (mmio_reg == 4'h0); // 0x00 R
    wire mmio_uart_rx_rd   = mmio_rd_ok && (mmio_reg == 4'h1); // 0x04 R
    wire mmio_uart_tx_wr   = mmio_wr_ok && (mmio_reg == 4'h2); // 0x08 W
    wire mmio_uart_clr_wr  = mmio_wr_ok && (mmio_reg == 4'h3); // 0x0C W
    wire mmio_cycle_rd     = mmio_rd_ok && (mmio_reg == 4'h4); // 0x10 R
    wire mmio_cap_div_wr   = mmio_wr_ok && (mmio_reg == 4'h8); // 0x20 W
    wire mmio_cap_cnt_wr   = mmio_wr_ok && (mmio_reg == 4'h9); // 0x24 W
    wire mmio_cap_pre_wr   = mmio_wr_ok && (mmio_reg == 4'hA); // 0x28 W
    wire mmio_cap_trig_wr  = mmio_wr_ok && (mmio_reg == 4'hB); // 0x2C W
    wire mmio_cap_cmd_wr   = mmio_wr_ok && (mmio_reg == 4'hC); // 0x30 W
    wire mmio_cap_stat_rd  = mmio_rd_ok && (mmio_reg == 4'hD); // 0x34 R
    wire mmio_cap_ridx_wr  = mmio_wr_ok && (mmio_reg == 4'hE); // 0x38 W
    wire mmio_cap_rdata_rd = mmio_rd_ok && (mmio_reg == 4'hF); // 0x3C R

    // Capture read-latency guard: reed_capture guarantees rd_data is valid
    // within two rising edges of a stable rd_index once done.
    reg  [1:0] cap_rd_wait;
    reg        cap_done_d;
    wire       cap_done_rise   = cap_done && !cap_done_d;
    wire       cap_rd_ready    = (cap_rd_wait == 2'd0) && !cap_done_rise;
    wire       cap_rd_index_wr = (bus_state == BUS_IDLE) && mem_valid && mmio_cap_ridx_wr;

    always @(posedge clk) begin
        if (rst) begin
            cap_done_d  <= 1'b0;
            cap_rd_wait <= 2'd2;
        end else begin
            cap_done_d <= cap_done;
            if (cap_rd_index_wr) begin
                cap_rd_wait <= 2'd2;
            end else if (cap_done_rise) begin
                cap_rd_wait <= 2'd1;
            end else if (cap_rd_wait != 2'd0) begin
                cap_rd_wait <= cap_rd_wait - 2'd1;
            end
        end
    end

    // -------------------------------------------------------------------------
    // Unified 8 KiB writable EBR (2048 x 32-bit, byte write enables, <=16 EBR)
    // ram_re and |ram_we are mutually exclusive and gated by !rst and BUS_IDLE.
    // -------------------------------------------------------------------------
    wire       ram_re = !rst && (bus_state == BUS_IDLE) && mem_valid && ram_read_ok;
    wire [3:0] ram_we = (!rst && (bus_state == BUS_IDLE) && mem_valid && ram_write_ok)
                        ? mem_wstrb : 4'b0000;

    reg [31:0] ram [0:2047];
    reg [31:0] ram_rdata;

    initial begin
        $readmemh(MEMFILE, ram);
    end

    always @(posedge clk) begin
        if (ram_re) begin
            ram_rdata <= ram[ram_word_addr];
        end
        if (ram_we[0]) ram[ram_word_addr][ 7: 0] <= mem_wdata[ 7: 0];
        if (ram_we[1]) ram[ram_word_addr][15: 8] <= mem_wdata[15: 8];
        if (ram_we[2]) ram[ram_word_addr][23:16] <= mem_wdata[23:16];
        if (ram_we[3]) ram[ram_word_addr][31:24] <= mem_wdata[31:24];
    end

    // -------------------------------------------------------------------------
    // Registered bus controller and MMIO state
    // -------------------------------------------------------------------------
    always @(posedge clk) begin
        if (rst) begin
            bus_state          <= BUS_IDLE;
            bus_ready          <= 1'b0;
            bus_err            <= 1'b0;
            bus_rdata_from_ram <= 1'b0;
            mmio_rdata         <= 32'd0;

            uart_tx_valid_q    <= 1'b0;
            uart_tx_data_q     <= 8'd0;
            uart_rx_pop_q      <= 1'b0;
            uart_clear_error_q <= 1'b0;

            cap_arm_q          <= 1'b0;
            cap_abort_q        <= 1'b0;
            cap_edge_mode      <= 1'b0;
            cap_mask           <= 8'd0;
            cap_value          <= 8'd0;
            cap_div_m1         <= 16'd0;
            cap_count_m1       <= 16'd0;
            cap_pre            <= 16'd0;
            cap_rd_index       <= 16'd0;
        end else begin
            // Single-cycle pulse signals default low every cycle.
            uart_rx_pop_q      <= 1'b0;
            uart_clear_error_q <= 1'b0;
            cap_arm_q          <= 1'b0;
            cap_abort_q        <= 1'b0;

            case (bus_state)
                BUS_IDLE: begin
                    bus_ready          <= 1'b0;
                    bus_err            <= 1'b0;
                    bus_rdata_from_ram <= 1'b0;

                    if (mem_valid) begin
                        if (ram_read_ok) begin
                            bus_ready          <= 1'b1;
                            bus_err            <= 1'b0;
                            bus_rdata_from_ram <= 1'b1;
                            bus_state          <= BUS_RESP;
                        end else if (ram_write_ok) begin
                            bus_ready          <= 1'b1;
                            bus_err            <= 1'b0;
                            mmio_rdata         <= 32'd0;
                            bus_state          <= BUS_RESP;
                        end else if (mmio_uart_stat_rd) begin
                            bus_ready  <= 1'b1;
                            bus_err    <= 1'b0;
                            mmio_rdata <= {29'd0, uart_rx_error, uart_tx_ready, uart_rx_valid};
                            bus_state  <= BUS_RESP;
                        end else if (mmio_uart_rx_rd) begin
                            bus_ready     <= 1'b1;
                            bus_err       <= 1'b0;
                            mmio_rdata    <= uart_rx_valid ? {24'd0, uart_rx_data} : 32'd0;
                            uart_rx_pop_q <= uart_rx_valid;
                            bus_state     <= BUS_RESP;
                        end else if (mmio_uart_tx_wr) begin
                            uart_tx_valid_q <= 1'b1;
                            uart_tx_data_q  <= mem_wdata[7:0];
                            bus_state       <= BUS_WAIT_TX;
                        end else if (mmio_uart_clr_wr) begin
                            bus_ready          <= 1'b1;
                            bus_err            <= 1'b0;
                            mmio_rdata         <= 32'd0;
                            uart_clear_error_q <= 1'b1;
                            bus_state          <= BUS_RESP;
                        end else if (mmio_cycle_rd) begin
                            bus_ready  <= 1'b1;
                            bus_err    <= 1'b0;
                            mmio_rdata <= cycle_cnt;
                            bus_state  <= BUS_RESP;
                        end else if (mmio_cap_div_wr) begin
                            bus_ready  <= 1'b1;
                            bus_err    <= 1'b0;
                            mmio_rdata <= 32'd0;
                            cap_div_m1 <= mem_wdata[15:0];
                            bus_state  <= BUS_RESP;
                        end else if (mmio_cap_cnt_wr) begin
                            bus_ready    <= 1'b1;
                            bus_err      <= 1'b0;
                            mmio_rdata   <= 32'd0;
                            cap_count_m1 <= mem_wdata[15:0];
                            bus_state    <= BUS_RESP;
                        end else if (mmio_cap_pre_wr) begin
                            bus_ready  <= 1'b1;
                            bus_err    <= 1'b0;
                            mmio_rdata <= 32'd0;
                            cap_pre    <= mem_wdata[15:0];
                            bus_state  <= BUS_RESP;
                        end else if (mmio_cap_trig_wr) begin
                            bus_ready     <= 1'b1;
                            bus_err       <= 1'b0;
                            mmio_rdata    <= 32'd0;
                            cap_mask      <= mem_wdata[7:0];
                            cap_value     <= mem_wdata[15:8];
                            cap_edge_mode <= mem_wdata[16];
                            bus_state     <= BUS_RESP;
                        end else if (mmio_cap_cmd_wr) begin
                            bus_ready   <= 1'b1;
                            bus_err     <= 1'b0;
                            mmio_rdata  <= 32'd0;
                            cap_arm_q   <= (mem_wdata == 32'd1);
                            cap_abort_q <= (mem_wdata == 32'd2);
                            bus_state   <= BUS_RESP;
                        end else if (mmio_cap_stat_rd) begin
                            bus_ready  <= 1'b1;
                            bus_err    <= 1'b0;
                            mmio_rdata <= {29'd0, cap_done, cap_triggered, cap_busy};
                            bus_state  <= BUS_RESP;
                        end else if (mmio_cap_ridx_wr) begin
                            bus_ready    <= 1'b1;
                            bus_err      <= 1'b0;
                            mmio_rdata   <= 32'd0;
                            cap_rd_index <= mem_wdata[15:0];
                            bus_state    <= BUS_RESP;
                        end else if (mmio_cap_rdata_rd) begin
                            if (cap_rd_ready) begin
                                bus_ready  <= 1'b1;
                                bus_err    <= 1'b0;
                                mmio_rdata <= {24'd0, cap_rd_data};
                                bus_state  <= BUS_RESP;
                            end
                        end else begin
                            // Unsupported transaction: unmapped, misaligned,
                            // instruction fetch from MMIO, wrong direction,
                            // or partial-strobe MMIO write. No side effects.
                            bus_ready  <= 1'b1;
                            bus_err    <= 1'b1;
                            mmio_rdata <= 32'd0;
                            bus_state  <= BUS_RESP;
                        end
                    end
                end

                BUS_WAIT_TX: begin
                    // Hold uart_tx_valid_q and uart_tx_data_q stable until
                    // the single rising edge where uart_tx_ready is asserted.
                    if (uart_tx_ready) begin
                        uart_tx_valid_q <= 1'b0;
                        bus_ready       <= 1'b1;
                        bus_err         <= 1'b0;
                        mmio_rdata      <= 32'd0;
                        bus_state       <= BUS_RESP;
                    end
                end

                BUS_RESP: begin
                    bus_ready          <= 1'b0;
                    bus_err            <= 1'b0;
                    bus_rdata_from_ram <= 1'b0;
                    bus_state          <= BUS_IDLE;
                end

                default: begin
                    bus_state          <= BUS_IDLE;
                    bus_ready          <= 1'b0;
                    bus_err            <= 1'b0;
                    bus_rdata_from_ram <= 1'b0;
                    uart_tx_valid_q    <= 1'b0;
                end
            endcase
        end
    end

    assign mem_ready = bus_ready;
    assign mem_err   = bus_err;
    assign mem_rdata = bus_rdata_from_ram ? ram_rdata : mmio_rdata;

endmodule
