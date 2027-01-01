/* Negative control 1: explicit test failure must be caught with exact TESTNUM. */
#include "riscv_test.h"
#include "test_macros.h"

RVTEST_RV32U
RVTEST_CODE_BEGIN

    TEST_CASE( 42, x14, 0x12345678,
        li x14, 0xdeadbeef;
    )

    TEST_PASSFAIL

RVTEST_CODE_END

    .data
RVTEST_DATA_BEGIN
    TEST_DATA
RVTEST_DATA_END
