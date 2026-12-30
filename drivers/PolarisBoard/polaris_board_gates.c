#include "polaris_board.h"

/* Freestanding string compare: kernel code must not depend on libc. */
static int polaris_streq(const char *a, const char *b)
{
    if (!a || !b) {
        return 0;
    }
    while (*a && *b) {
        if (*a != *b) {
            return 0;
        }
        ++a;
        ++b;
    }
    return *a == *b;
}

/* Fail-closed board identity gate. Called before any polaris-specific MMIO. */
int polaris_board_match(const struct polaris_board_id *id)
{
    if (!id || !id->model || !id->soc) {
        return POLARIS_GATE_REFUSED;
    }
    if (!polaris_streq(id->model, POLARIS_COMPAT)) {
        return POLARIS_GATE_REFUSED;
    }
    if (!polaris_streq(id->soc, POLARIS_SOC_COMPAT)) {
        return POLARIS_GATE_REFUSED;
    }
    return POLARIS_GATE_ALLOWED;
}

/* Old-chain XNU 0084 probe measured all GCC local vote bits absent and
 * RCG = 0x80000000 (ROOT_OFF), so SE14 MMIO had to be withheld.
 * This gate reproduces that fail-closed condition: all three votes must be
 * present AND the root clock must not be off before MMIO is permitted. */
int polaris_se14_clocks_ready(uint32_t s6_vote, uint32_t m_ahb,
                              uint32_t s_ahb, uint32_t rcg)
{
    if (!(s6_vote & (1u << POLARIS_GCC_S6_VOTE_BIT))) {
        return POLARIS_GATE_REFUSED;
    }
    if (!(m_ahb & (1u << POLARIS_GCC_WRAP1_MAHB_BIT))) {
        return POLARIS_GATE_REFUSED;
    }
    if (!(s_ahb & (1u << POLARIS_GCC_WRAP1_SAHB_BIT))) {
        return POLARIS_GATE_REFUSED;
    }
    if (rcg == POLARIS_GCC_RCG_ROOT_OFF || (rcg & POLARIS_GCC_RCG_ROOT_OFF)) {
        return POLARIS_GATE_REFUSED;
    }
    return POLARIS_GATE_ALLOWED;
}

/* Bounded F12 frame gate (old-chain 0090 used a single contiguous read of
 * up to 80 bytes). The exact F12 Data1 contact layout is NOT proven for
 * Darwin 23 or for a second device, so this function deliberately decodes
 * zero contacts and only validates the transport preconditions; touch is
 * claimed only after on-device register/frame evidence exists. */
int polaris_f12_decode(const uint8_t *frame, size_t len,
                       struct polaris_contact *out, size_t max_contacts)
{
    size_t i;
    uint8_t all_same;

    if (!frame || !out || max_contacts == 0) {
        return POLARIS_GATE_REFUSED;
    }
    if (len < 4u || len > POLARIS_F12_MAX_FRAME) {
        return POLARIS_GATE_REFUSED;
    }
    all_same = 1u;
    for (i = 1u; i < len; ++i) {
        if (frame[i] != frame[0]) {
            all_same = 0u;
            break;
        }
    }
    if (all_same) {
        /* 0089 observed eight consecutive invalid (uniform) frame reads. */
        return POLARIS_GATE_REFUSED;
    }
    return POLARIS_GATE_ALLOWED; /* 0 contacts decoded: layout unproven */
}
