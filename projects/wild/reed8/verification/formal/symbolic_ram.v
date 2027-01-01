// One arbitrary physical word from each synchronous bank.
// Every unobserved read can be arbitrary. No initial memory assumption.
module SB_SPRAM256KA (
    input [13:0] ADDRESS,
    input [15:0] DATAIN,
    input [3:0] MASKWREN,
    input WREN, CHIPSELECT, CLOCK, STANDBY, SLEEP, POWEROFF,
    input [13:0] f_word,
    output reg [15:0] f_contents,
    output reg [15:0] DATAOUT
);
    (* anyseq *) wire [15:0] other_word;
    (* anyseq *) wire [15:0] lost_word;
    always @(posedge CLOCK) begin
        DATAOUT <= other_word;
        if (SLEEP || !POWEROFF)
            f_contents <= lost_word;
        else if (CHIPSELECT && !STANDBY && ADDRESS == f_word) begin
            if (WREN) begin
                if (MASKWREN[0]) f_contents[3:0]   <= DATAIN[3:0];
                if (MASKWREN[1]) f_contents[7:4]   <= DATAIN[7:4];
                if (MASKWREN[2]) f_contents[11:8]  <= DATAIN[11:8];
                if (MASKWREN[3]) f_contents[15:12] <= DATAIN[15:12];
            end else DATAOUT <= f_contents;
        end
    end
endmodule
