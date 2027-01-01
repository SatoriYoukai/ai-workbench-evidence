"""Single-site changes to the Reed CPU, pinned to the source under test."""

from dataclasses import dataclass


SOURCE = "e1090327da1ec6a57a81778e066129876e9a4aed34ff6942aa6df7705adb5807"
TB = "268cf39f84daa1a1408220f82babb786e1475a812ce0ba3ea3aad0cc721f4f4e"


@dataclass(frozen=True)
class Mutation:
    name: str
    change: str
    before: str
    after: str
    equivalent: bool = False


CASES = (
    Mutation("RF_RE", "Disable the second synchronous register-file read",
             "((state == S_DECODE) || (state == S_READ2))",
             "(state == S_DECODE)"),
    Mutation("CMP_MSB", "Use the 32-bit sign bit instead of the extended comparison bit",
             "cmp_lt = sub_res[32]", "cmp_lt = sub_res[31]"),
    Mutation("SRA_FILL", "Shift in zero on arithmetic right shifts",
             "shift_arith ? alu_res[31] : 1'b0", "1'b0"),
    Mutation("SHIFT_WIDTH", "Lose bit 4 of register shift amounts",
             "insn[24:20] : rs2_cur[4:0]", "insn[24:20] : {1'b0, rs2_cur[3:0]}"),
    Mutation("BGEU_EQ", "Take BGEU only for strictly greater operands",
             "3'b111:  br_taken = !cmp_lt;", "3'b111:  br_taken = !cmp_lt && !cmp_eq;"),
    Mutation("BR_ALIGN", "Reject a misaligned conditional target even when not taken",
             "if (br_taken && add_res[1])", "if (add_res[1])"),
    Mutation("JAL_BIT11", "Drop the noncontiguous bit 11 of the J immediate",
             "insn[19:12], insn[20], insn[30:21]",
             "insn[19:12], 1'b0, insn[30:21]"),
    Mutation("JALR_ODD", "Keep bit zero of a JALR target",
             "next_pc_reg <= {add_res[31:1], 1'b0};", "next_pc_reg <= add_res;"),
    Mutation("X0_STALE", "Hold the prior rs1 value on an x0 read",
             "rs1_val <= (rs1 == 5'd0) ? 32'd0 : rf_rdata;",
             "rs1_val <= (rs1 == 5'd0) ? rs1_val : rf_rdata;"),
    Mutation("RF_X31", "Suppress physical x31 writes while leaving trace reporting intact",
             "(state == S_RETIRE) && wb_en && (rd != 5'd0)",
             "(state == S_RETIRE) && wb_en && (rd != 5'd0) && (rd != 5'd31)"),
    Mutation("LOAD_X0", "Treat a load into x0 as a no-op before memory access",
             "else if (dec_fence) begin",
             "else if (dec_fence || (dec_is_load && rd == 5'd0)) begin"),
    Mutation("LB_SIGN", "Zero-extend a signed byte load",
             "{{24{load_byte[7]}}, load_byte}", "{24'd0, load_byte}"),
    Mutation("HALF_BEAT", "Split a halfword at offset 1 even though it fits",
             "(lsu_is_half && (eff_off == 2'b11))", "(lsu_is_half && eff_off[0])"),
    Mutation("SW_ORDER", "Swap the two high store bytes at offset 2",
             "st_b1_raw = {16'd0, store_data[31:16]}",
             "st_b1_raw = {16'd0, store_data[23:16], store_data[31:24]}"),
    Mutation("LW_ORDER", "Reverse the two word fragments in a split LW at offset 2",
             "load_split_word = {mem_rdata[15:0], alu_res[31:16]}",
             "load_split_word = {alu_res[31:16], mem_rdata[15:0]}"),
    Mutation("SW_MASK", "Use the wrong four-bit slice for the high store strobes",
             "st_b1_wstrb = st_mask_b1[7:4]", "st_b1_wstrb = st_mask_b1[6:3]"),
    Mutation("STORE_HOLD", "Clear strobes before a stalled store is accepted",
             "S_STORE_WAIT: begin\n                    if (mem_ready)",
             "S_STORE_WAIT: begin\n                    mem_wstrb <= 4'b0000;\n                    if (mem_ready)"),
    Mutation("READY_FIRST", "Suppress fetch valid when the receiver is already ready",
             "S_FETCH_REQ: begin\n                    mem_valid <= 1'b1;",
             "S_FETCH_REQ: begin\n                    mem_valid <= !mem_ready;"),
    Mutation("ERR_AS_ACK", "Allow a low error line to acknowledge a pending load",
             "S_LOAD_WAIT: begin\n                    if (mem_ready)",
             "S_LOAD_WAIT: begin\n                    if (mem_ready || !mem_err)"),
    Mutation("X0_STORAGE", "Allow writes to the unused physical x0 cell",
             "(state == S_RETIRE) && wb_en && (rd != 5'd0)",
             "(state == S_RETIRE) && wb_en", equivalent=True),
)


def substitute(text, old, new):
    if text.count(old) != 1 or old == new:
        raise ValueError(f"expected exactly one site for {old!r}")
    return text.replace(old, new), text[:text.index(old)].count("\n") + 1


def driver(original, name):
    """Only alter the bus stimulus on non-acceptance cycles."""
    if name == "original":
        return original
    if name == "ready_idle":
        return substitute(original, "            mem_ready = 0;",
                          "            mem_ready = !mem_valid;")[0]
    if name == "err_low":
        return substitute(original, "            mem_err = 1;\n            mem_rdata = random_state;",
                          "            mem_err = 0;\n            mem_rdata = random_state;")[0]
    raise ValueError(name)
