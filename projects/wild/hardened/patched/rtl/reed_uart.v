// Reed 8 UART: one clock domain, 8N1, voting receiver and a 16-octet FIFO.
// CLKS_PER_BIT is an integer >= 8. At 12 MHz the default gives 115384.6 baud.
module reed_uart #(parameter integer CLKS_PER_BIT=104) (
    input wire clk, rst, rx,
    output wire tx,
    input wire tx_valid,
    input wire [7:0] tx_data,
    output wire tx_ready,
    output wire rx_valid,
    output wire [7:0] rx_data,
    input wire rx_pop,
    output reg rx_error,
    input wire clear_error
);
    localparam integer CW = $clog2(CLKS_PER_BIT);
    localparam [CW-1:0] PERIOD = CLKS_PER_BIT-1;
    localparam [CW-1:0] CENTER = CLKS_PER_BIT/2;

    // The final stop clock can also accept the next byte.
    reg [9:0] tx_frame;
    reg [3:0] tx_left;
    reg [CW-1:0] tx_timer;
    assign tx_ready = !rst && (tx_left == 0 || (tx_left == 1 && tx_timer == 0));
    assign tx = tx_left == 0 || tx_frame[0];
    always @(posedge clk) begin
        if (rst) begin
            tx_left <= 0;
            tx_frame <= 10'h3ff;
            tx_timer <= 0;
        end else if (tx_valid && tx_ready) begin
            tx_left <= 10;
            tx_frame <= {1'b1,tx_data,1'b0};
            tx_timer <= PERIOD;
        end else if (tx_left != 0) begin
            if (tx_timer == 0) begin
                tx_left <= tx_left - 1'b1;
                tx_frame <= {1'b1,tx_frame[9:1]};
                tx_timer <= PERIOD;
            end else tx_timer <= tx_timer - 1'b1;
        end
    end

    (* async_reg="true" *) reg rx_meta, rx_line;
    reg older, previous;
    wire voted = (older & previous) | (older & rx_line) | (previous & rx_line);
    always @(posedge clk) begin
        if (rst) begin
            // Do not manufacture an idle level when reset ends mid-break.
            // The receiver waits for the first synchronized high level.
            rx_meta <= 0;
            rx_line <= 0;
            previous <= 1;
            older <= 1;
        end else begin
            rx_meta <= rx;
            rx_line <= rx_meta;
            previous <= rx_line;
            older <= previous;
        end
    end

    // Vote on three consecutive clocks around each expected bit midpoint.
    // The extra tick in the initial timer includes the last of the three.
    reg receiving, wait_high;
    reg [3:0] rx_bit;
    reg [CW-1:0] rx_timer;
    reg [7:0] shift;
    wire stopping = receiving && rx_timer == 0 && rx_bit == 9;
    wire push = stopping && voted;
    wire bad_stop = stopping && !voted;
    always @(posedge clk) begin
        if (rst) begin
            receiving <= 0;
            wait_high <= 1;
            rx_bit <= 0;
            rx_timer <= 0;
            shift <= 0;
        end else if (!receiving) begin
            if (rx_line) wait_high <= 0;
            else if (!wait_high) begin
                receiving <= 1;
                rx_timer <= CENTER;
                rx_bit <= 0;
            end
        end else if (rx_bit == 0 && rx_timer != 0 && rx_timer != CENTER && voted) begin
            // A short low pulse before the real start must not set the phase;
            // voting after the first start clock rejects 1-clock high glitches.
            receiving <= 0;
        end else if (rx_timer != 0) begin
            rx_timer <= rx_timer - 1'b1;
        end else if (rx_bit == 0 && voted) begin
            receiving <= 0;
        end else if (rx_bit == 9) begin
            receiving <= 0;
            wait_high <= !voted;
        end else begin
            if (rx_bit != 0) shift <= {voted,shift[7:1]};
            rx_bit <= rx_bit + 1'b1;
            rx_timer <= PERIOD;
        end
    end

    // Empty pops are ignored. A simultaneous pop makes space even when full.
    reg [7:0] fifo [0:15];
    reg [3:0] wr, rd;
    reg [4:0] count;
    wire full = count == 16;
    assign rx_valid = count != 0;
    assign rx_data = fifo[rd];
    wire pop = rx_pop && rx_valid;
    wire accept = push && (!full || pop);
    always @(posedge clk) begin
        if (rst) begin
            count <= 0;
            wr <= 0;
            rd <= 0;
            rx_error <= 0;
        end else begin
            if (clear_error) rx_error <= 0;
            if (bad_stop || (push && !accept)) rx_error <= 1;
            if (accept) begin
                fifo[wr] <= shift;
                wr <= wr + 1'b1;
            end
            if (pop) rd <= rd + 1'b1;
            case ({accept,pop})
                2'b10: count <= count + 1'b1;
                2'b01: count <= count - 1'b1;
                default: count <= count;
            endcase
        end
    end
endmodule
