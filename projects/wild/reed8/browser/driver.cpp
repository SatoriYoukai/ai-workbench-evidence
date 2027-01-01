// Browser bridge for a Yosys-generated simulation of the unmodified top-level RTL.
// Drive pins and sample output pins only. Never read or preload internal memories.
#include "model.cc"
#include <cstdint>

namespace {
cxxrtl_design::p_reed__top dut;
constexpr unsigned clocks_per_bit = 104;
uint8_t buffer[65536 + 32];
unsigned count = 0, cycles = 0, countdown = 0, bit = 0, error = 0;
uint8_t octet = 0;
bool active = false, previous = true;

void observe(bool tx) {
    if (!active) {
        if (previous && !tx) {
            active = true;
            countdown = clocks_per_bit / 2;
            bit = 0;
        }
    } else if (--countdown == 0) {
        if (bit == 0) {
            if (tx) { error = 1; return; }
            octet = 0;
        } else if (bit <= 8) {
            octet |= unsigned(tx) << (bit - 1);
        } else {
            if (!tx) { error = 2; return; }
            if (count >= sizeof(buffer)) { error = 3; return; }
            buffer[count++] = octet;
            active = false;
        }
        ++bit;
        countdown = clocks_per_bit;
    }
    previous = tx;
}
}

extern "C" {
uint32_t rx_pointer() { return reinterpret_cast<uintptr_t>(buffer); }
unsigned rx_size() { return count; }
unsigned cycle_count() { return cycles; }
void consume() { count = 0; }

int advance(unsigned n, unsigned rx, unsigned probes, unsigned reset) {
    dut.p_probes.set<uint32_t>(probes & 255);
    dut.p_uart__rx.set<bool>(rx != 0);
    dut.p_btn__n.set<bool>(reset == 0);
    for (unsigned i = 0; i < n; i++) {
        dut.p_clk.set<bool>(false);
        dut.step();
        dut.p_clk.set<bool>(true);
        dut.step();
        cycles++;
        if (reset) previous = true;
        else {
            observe(dut.p_uart__tx.get<bool>());
            if (cycles > 500 && !dut.p_led__r__n.get<bool>()) error = 4;
        }
        if (error) break;
    }
    return static_cast<int>(error);
}
}
