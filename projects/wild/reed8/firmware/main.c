/* Reed 8 freestanding RV32I control and protocol firmware. */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

/* Compile-time ILP32 type-size checks without external headers. */
extern char reed_check_u8[sizeof(u8) == 1u ? 1 : -1];
extern char reed_check_u16[sizeof(u16) == 2u ? 1 : -1];
extern char reed_check_u32[sizeof(u32) == 4u ? 1 : -1];
extern char reed_check_ptr[sizeof(void *) == 4u ? 1 : -1];

/* MMIO register map (full 32-bit accesses only). */
#define MMIO_BASE           0x80000000u
#define REG_UART_STATUS     0x00u
#define REG_UART_RX         0x04u
#define REG_UART_TX         0x08u
#define REG_UART_CLR_ERR    0x0cu
#define REG_CYCLE           0x10u
#define REG_CAP_DIV_M1      0x20u
#define REG_CAP_COUNT_M1    0x24u
#define REG_CAP_PRE         0x28u
#define REG_CAP_TRIG        0x2cu
#define REG_CAP_CTRL        0x30u
#define REG_CAP_STATUS      0x34u
#define REG_CAP_RD_INDEX    0x38u
#define REG_CAP_RD_DATA     0x3cu

/* UART status bits. */
#define UART_RX_VALID       (1u << 0)
#define UART_TX_READY       (1u << 1)
#define UART_RX_ERROR       (1u << 2)

/* Capture status and control bits. */
#define CAP_BUSY            (1u << 0)
#define CAP_TRIGGERED       (1u << 1)
#define CAP_DONE            (1u << 2)
#define CAP_CTRL_ARM        1u
#define CAP_CTRL_ABORT      2u

/* Wire protocol constants. */
#define MAGIC_0             0x52u
#define MAGIC_1             0x38u
#define REQ_FRAME_LEN       13u

#define STATUS_OK            0u
#define STATUS_BAD_CHECKSUM  1u
#define STATUS_UNKNOWN_OP    2u
#define STATUS_INVALID_PARAM 3u
#define STATUS_BUSY          4u
#define STATUS_NOT_READY     5u

/* 100 ms inter-byte timeout at 12 MHz. */
#define INTER_BYTE_TIMEOUT_CYCLES 1200000u

/* Upper bound on RX FIFO drain iterations on error recovery. */
#define RX_ERROR_DRAIN_LIMIT 64u

/* Read-only identification payload (22 bytes, no newline or NUL on wire). */
static const char IDENT_STR[] = "REED8/1 12000000 65536";

/* Accepted sample count N = count_m1 + 1 for the active/last capture (.bss). */
static u32 g_armed_count;

/* Incoming 13-byte request buffer (.bss, zeroed at boot). */
static u8 g_frame[REQ_FRAME_LEN];

typedef struct {
    u8 a;
    u8 b;
} checksum_t;

static inline u32 mmio_read(u32 offset) {
    return *(volatile u32 *)(MMIO_BASE + offset);
}

static inline void mmio_write(u32 offset, u32 value) {
    *(volatile u32 *)(MMIO_BASE + offset) = value;
}

static u16 read_le16(const u8 *p) {
    return (u16)((u32)p[0] | ((u32)p[1] << 8));
}

static void uart_putc(u8 byte) {
    while ((mmio_read(REG_UART_STATUS) & UART_TX_READY) == 0u) {
    }
    mmio_write(REG_UART_TX, (u32)byte);
}

static void tx_byte(checksum_t *ck, u8 byte) {
    u8 a = (u8)(ck->a + byte);
    u8 b = (u8)(ck->b + a);
    ck->a = a;
    ck->b = b;
    uart_putc(byte);
}

static void tx_header(checksum_t *ck, u8 op, u8 status, u32 length) {
    ck->a = 0u;
    ck->b = 0u;
    tx_byte(ck, MAGIC_0);
    tx_byte(ck, MAGIC_1);
    tx_byte(ck, op);
    tx_byte(ck, status);
    tx_byte(ck, (u8)(length & 0xffu));
    tx_byte(ck, (u8)((length >> 8) & 0xffu));
    tx_byte(ck, (u8)((length >> 16) & 0xffu));
    tx_byte(ck, (u8)((length >> 24) & 0xffu));
}

static void tx_trailer(const checksum_t *ck) {
    uart_putc(ck->a);
    uart_putc(ck->b);
}

static void send_empty_response(u8 op, u8 status) {
    checksum_t ck;
    tx_header(&ck, op, status, 0u);
    tx_trailer(&ck);
}

static void handle_identify(u8 op) {
    checksum_t ck;
    u32 len = (u32)(sizeof(IDENT_STR) - 1u);
    tx_header(&ck, op, STATUS_OK, len);
    for (u32 i = 0u; i < len; i++) {
        tx_byte(&ck, (u8)IDENT_STR[i]);
    }
    tx_trailer(&ck);
}

static void handle_arm(const u8 *frame, u32 edge_mode) {
    u8 op = frame[2];
    if ((mmio_read(REG_CAP_STATUS) & CAP_BUSY) != 0u) {
        send_empty_response(op, STATUS_BUSY);
        return;
    }

    u16 div_m1 = read_le16(&frame[3]);
    u16 count_m1 = read_le16(&frame[5]);
    u16 pre = read_le16(&frame[7]);
    u8 mask = frame[9];
    u8 value = frame[10];

    if (pre > count_m1 || (edge_mode != 0u && mask == 0u)) {
        send_empty_response(op, STATUS_INVALID_PARAM);
        return;
    }

    mmio_write(REG_CAP_DIV_M1, (u32)div_m1);
    mmio_write(REG_CAP_COUNT_M1, (u32)count_m1);
    mmio_write(REG_CAP_PRE, (u32)pre);
    mmio_write(REG_CAP_TRIG, (u32)mask | ((u32)value << 8) | (edge_mode << 16));
    g_armed_count = (u32)count_m1 + 1u;
    mmio_write(REG_CAP_CTRL, CAP_CTRL_ARM);

    send_empty_response(op, STATUS_OK);
}

static void handle_status(u8 op) {
    checksum_t ck;
    u8 cap_st = (u8)(mmio_read(REG_CAP_STATUS) & 0xffu);
    tx_header(&ck, op, STATUS_OK, 1u);
    tx_byte(&ck, cap_st);
    tx_trailer(&ck);
}

static void handle_abort(u8 op) {
    mmio_write(REG_CAP_CTRL, CAP_CTRL_ABORT);
    g_armed_count = 0u;
    send_empty_response(op, STATUS_OK);
}

static void handle_read(u8 op) {
    u32 cap_st = mmio_read(REG_CAP_STATUS);
    u32 count = g_armed_count;
    if ((cap_st & (CAP_DONE | CAP_BUSY)) != CAP_DONE || count == 0u) {
        send_empty_response(op, STATUS_NOT_READY);
        return;
    }

    /* Pre-issue sample 0 read; header transmission covers the 2-cycle read latency. */
    mmio_write(REG_CAP_RD_INDEX, 0u);

    checksum_t ck;
    tx_header(&ck, op, STATUS_OK, count);

    u8 sum_a = ck.a;
    u8 sum_b = ck.b;
    for (u32 i = 0u; i < count; i++) {
        u8 sample = (u8)mmio_read(REG_CAP_RD_DATA);
        u32 next = i + 1u;
        if (next < count) {
            mmio_write(REG_CAP_RD_INDEX, next);
        }
        sum_a = (u8)(sum_a + sample);
        sum_b = (u8)(sum_b + sum_a);
        uart_putc(sample);
    }

    uart_putc(sum_a);
    uart_putc(sum_b);
}

static void handle_frame(const u8 *frame) {
    u8 op = frame[2];
    u8 a = 0u;
    u8 b = 0u;
    for (u32 i = 0u; i < (REQ_FRAME_LEN - 2u); i++) {
        a = (u8)(a + frame[i]);
        b = (u8)(b + a);
    }
    if (a != frame[11] || b != frame[12]) {
        send_empty_response(op, STATUS_BAD_CHECKSUM);
        return;
    }

    switch (op) {
    case (u8)'I':
        handle_identify(op);
        break;
    case (u8)'A':
        handle_arm(frame, 0u);
        break;
    case (u8)'E':
        handle_arm(frame, 1u);
        break;
    case (u8)'S':
        handle_status(op);
        break;
    case (u8)'X':
        handle_abort(op);
        break;
    case (u8)'R':
        handle_read(op);
        break;
    default:
        send_empty_response(op, STATUS_UNKNOWN_OP);
        break;
    }
}

int main(void) {
    u32 pos = 0u;
    u32 last_rx_cycle = 0u;

    /* Reset local hardware state cleanly without emitting any UART traffic. */
    mmio_write(REG_CAP_CTRL, CAP_CTRL_ABORT);
    mmio_write(REG_UART_CLR_ERR, 1u);

    for (;;) {
        u32 st = mmio_read(REG_UART_STATUS);

        if ((st & UART_RX_ERROR) != 0u) {
            mmio_write(REG_UART_CLR_ERR, 1u);
            for (u32 d = 0u; d < RX_ERROR_DRAIN_LIMIT; d++) {
                if ((mmio_read(REG_UART_STATUS) & UART_RX_VALID) == 0u) {
                    break;
                }
                (void)mmio_read(REG_UART_RX);
            }
            pos = 0u;
            continue;
        }

        if (pos != 0u) {
            u32 now = mmio_read(REG_CYCLE);
            if ((u32)(now - last_rx_cycle) >= INTER_BYTE_TIMEOUT_CYCLES) {
                pos = 0u;
            }
        }

        if ((st & UART_RX_VALID) == 0u) {
            continue;
        }

        u8 byte = (u8)mmio_read(REG_UART_RX);
        u32 rx_now = mmio_read(REG_CYCLE);

        if (pos == 0u) {
            if (byte == MAGIC_0) {
                g_frame[0] = MAGIC_0;
                pos = 1u;
                last_rx_cycle = rx_now;
            }
        } else if (pos == 1u) {
            if (byte == MAGIC_1) {
                g_frame[1] = MAGIC_1;
                pos = 2u;
                last_rx_cycle = rx_now;
            } else if (byte == MAGIC_0) {
                g_frame[0] = MAGIC_0;
                pos = 1u;
                last_rx_cycle = rx_now;
            } else {
                pos = 0u;
            }
        } else {
            g_frame[pos] = byte;
            pos++;
            last_rx_cycle = rx_now;
            if (pos == REQ_FRAME_LEN) {
                pos = 0u;
                handle_frame(g_frame);
            }
        }
    }
}
