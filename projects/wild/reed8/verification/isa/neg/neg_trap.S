/* Negative control 3: unimplemented CSR/illegal instruction must trap and fail. */
#include "riscv_test.h"
#include "test_macros.h"

RVTEST_RV32U
RVTEST_CODE_BEGIN

    li TESTNUM, 9
    /* csrr a0, mstatus (unimplemented CSR on RV32I-only core -> illegal trap cause 2) */
    .word 0x30002573

    RVTEST_PASS

RVTEST_CODE_END

    .data
RVTEST_DATA_BEGIN
    TEST_DATA
RVTEST_DATA_END
