#include "polaris_board.h"

#include <stdio.h>

static int failures;

static void check(const char *name, int got, int want)
{
    if (got != want) {
        printf("FAIL %s: got %d want %d\n", name, got, want);
        ++failures;
    } else {
        printf("PASS %s\n", name);
    }
}

int main(void)
{
    struct polaris_board_id good = { POLARIS_COMPAT, POLARIS_SOC_COMPAT, 0 };
    struct polaris_contact contacts[2];
    uint8_t frame[8] = { 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08 };
    uint8_t flat[8] = { 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff };

    check("board: null refused", polaris_board_match(0), POLARIS_GATE_REFUSED);
    check("board: wrong model refused",
          polaris_board_match(&(struct polaris_board_id){ "xiaomi,sweet", POLARIS_SOC_COMPAT, 0 }),
          POLARIS_GATE_REFUSED);
    check("board: wrong soc refused",
          polaris_board_match(&(struct polaris_board_id){ POLARIS_COMPAT, "qcom,sm7150", 0 }),
          POLARIS_GATE_REFUSED);
    check("board: polaris allowed", polaris_board_match(&good), POLARIS_GATE_ALLOWED);

    check("clocks: old-chain measured state refused",
          polaris_se14_clocks_ready(0, 0, 0, POLARIS_GCC_RCG_ROOT_OFF),
          POLARIS_GATE_REFUSED);
    check("clocks: root off refused",
          polaris_se14_clocks_ready(1u << 28, 1u << 20, 1u << 21, POLARIS_GCC_RCG_ROOT_OFF),
          POLARIS_GATE_REFUSED);
    check("clocks: missing S6 vote refused",
          polaris_se14_clocks_ready(0, 1u << 20, 1u << 21, 0),
          POLARIS_GATE_REFUSED);
    check("clocks: all votes present allowed",
          polaris_se14_clocks_ready(1u << 28, 1u << 20, 1u << 21, 0x00000003u),
          POLARIS_GATE_ALLOWED);

    check("f12: null frame refused",
          polaris_f12_decode(0, 8, contacts, 2), POLARIS_GATE_REFUSED);
    check("f12: short frame refused",
          polaris_f12_decode(frame, 3, contacts, 2), POLARIS_GATE_REFUSED);
    check("f12: uniform frame refused",
          polaris_f12_decode(flat, 8, contacts, 2), POLARIS_GATE_REFUSED);
    check("f12: bounded non-uniform frame passes gate",
          polaris_f12_decode(frame, 8, contacts, 2), POLARIS_GATE_ALLOWED);

    printf("%s (%d failures)\n", failures ? "FAILED" : "ALL PASS", failures);
    return failures ? 1 : 0;
}
