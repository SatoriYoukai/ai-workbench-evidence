// f_watch is an arbitrary fixed byte address. The modular distance from
// the oldest retained sample gives its logical index.
wire [15:0] f_distance = f_watch - m_origin;
wire f_in_window = {1'b0,f_distance} < m_count;
wire [15:0] f_selected_word = f_watch[15] ? f_contents1 : f_contents0;
wire [7:0] f_stored = f_watch[0] ? f_selected_word[15:8] : f_selected_word[7:0];
reg f_seen;
reg [7:0] f_golden;
reg f_compare;
reg [7:0] f_expected;
always @(posedge clk) begin
    f_compare <= m_valid && m_done && !rst &&
                 {1'b0,rd_index} < m_n && m_address == f_watch;
    f_expected <= f_golden;
    if (rst || abort || (arm && !m_running && m_allowed))
        f_seen <= 0;
    else if (m_write && m_pos == f_watch) begin
        f_seen <= 1;
        f_golden <= m_sample;
    end
end
always @* begin
    if (m_valid) begin
        if (m_running || m_done) begin
            if (f_in_window)
                assert(f_seen);
            if (f_seen)
                assert(f_golden == f_stored);
            if (m_done && {1'b0,rd_index}<m_n && m_address==f_watch)
                assert(f_in_window);
        end
        if (f_compare)
            assert(rd_data == f_expected);
    end
end
