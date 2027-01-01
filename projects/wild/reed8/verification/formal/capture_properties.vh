// A reference automaton in elapsed samples, independent of pre/post countdowns.
// Checks apply to all pin sequences after the first sampled reset. No fairness.
reg m_valid = 0;
reg m_running, m_hit, m_done;
reg [16:0] m_period, m_left, m_n, m_p, m_count;
reg [15:0] m_pos;
reg [7:0] m_stage1, m_sample, m_prev, m_mask, m_value;
reg m_edge, m_have;
reg m_read_q;
reg [15:0] m_last_address;
wire m_allowed = ({1'b0, pre} < {1'b0, count_m1} + 17'd1)
                 && (!edge_mode || (|mask));
wire m_sample_now = m_running && m_left == 17'd1;
wire m_write = m_sample_now && !rst && !abort;
wire m_match = (m_sample & m_mask) == (m_value & m_mask);
wire m_prev_match = (m_prev & m_mask) == (m_value & m_mask);
wire m_trigger = m_count >= m_p && m_match &&
                 (!m_edge || (m_have && !m_prev_match));
wire [15:0] m_origin = m_pos - m_count[15:0];
wire [15:0] m_address = m_origin + rd_index;

always @(posedge clk) begin
    m_read_q <= m_valid && m_done && !rst;
    m_last_address <= m_address;
    if (rst) begin
        m_valid <= 1;
        m_running <= 0;
        m_hit <= 0;
        m_done <= 0;
        m_stage1 <= 0;
        m_sample <= 0;
    end else begin
        m_stage1 <= probes;
        m_sample <= m_stage1;
        if (abort) begin
            m_running <= 0;
            m_hit <= 0;
            m_done <= 0;
        end else if (arm && !m_running && m_allowed) begin
            m_running <= 1;
            m_hit <= 0;
            m_done <= 0;
            m_n <= {1'b0,count_m1} + 17'd1;
            m_period <= {1'b0,div_m1} + 17'd1;
            m_left <= {1'b0,div_m1} + 17'd1;
            m_p <= {1'b0,pre};
            m_count <= 0;
            m_pos <= 0;
            m_have <= 0;
            m_edge <= edge_mode;
            m_mask <= mask;
            m_value <= value;
        end else if (m_running) begin
            if (m_sample_now) begin
                m_pos <= m_pos + 16'd1;
                m_have <= 1;
                m_prev <= m_sample;
                m_left <= m_period;
                // Before the trigger retain only the newest P samples.
                // From trigger onwards count forwards up to N.
                if (m_hit || m_trigger) begin
                    m_hit <= 1;
                    m_count <= m_count + 17'd1;
                    if (m_count + 17'd1 == m_n) begin
                        m_running <= 0;
                        m_done <= 1;
                    end
                end else if (m_count < m_p) begin
                    m_count <= m_count + 17'd1;
                end
            end else begin
                m_left <= m_left - 17'd1;
            end
        end
    end
end

always @* begin
    if (m_valid) begin
        assert({busy,triggered,done} == {m_running,m_hit,m_done});
        assert(!(m_done && m_running));
        assert(!m_done || m_hit);
        assert(!m_hit || m_done || m_running);
        assert(probe_sync1 == m_stage1 && probe_sync2 == m_sample);
        assert(mem_wr_en == m_write);
        assert((bank0_wren || bank1_wren) == m_write);
        assert(!(bank0_wren && bank1_wren));
        if (m_write) begin
            assert(bank1_wren == m_pos[15]);
            assert(mem_addr == m_pos[14:1]);
            assert(mem_maskwren == (m_pos[0] ? 4'd12 : 4'd3));
            assert(mem_wdata == {m_sample,m_sample});
        end
        if (m_read_q) begin
            assert(rd_bank_q == m_last_address[15]);
            assert(rd_byte_q == m_last_address[0]);
        end
        if (m_done) begin
            assert(mem_addr == m_address[14:1]);
            assert(rd_phys_addr == m_address);
        end
        if (m_running || m_done) begin
            assert(m_period >= 1 && m_period <= 65536);
            assert(m_left >= 1 && m_left <= m_period);
            assert(m_p < m_n && m_n <= 65536);
            assert(m_count <= m_n);
            assert(m_done == (m_count == m_n));
            assert(m_hit == (m_count > m_p));
            assert(m_have || m_count == 0);
            assert(m_pos == wr_ptr);
            assert(m_have == have_prev);
            if (m_have) assert(m_prev_match == prev_match);
            assert(m_edge == cfg_edge);
            assert(m_mask == cfg_mask && m_value == cfg_value);
            assert(m_period == {1'b0,cfg_div_m1} + 17'd1);
            assert(m_left == {1'b0,div_cnt} + 17'd1);
            assert(m_p == {1'b0,cfg_pre});
            if (m_hit) begin
                assert(pre_rem == 0);
                assert({1'b0,post_rem} + m_count == m_n);
                assert(start_addr == m_origin);
            end else begin
                assert({1'b0,pre_rem} + m_count == m_p);
                assert({1'b0,post_rem} + m_p + 17'd1 == m_n);
            end
        end
    end
end
