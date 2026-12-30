/* Polaris (SDM845, Mi MIX 2S) board constants and fail-closed gates.
 * Hardware facts transcribed from the retired ios16_on_polaris_mix2s chain
 * and docs/HISTORY.md; ABI-independent so it can be compiled both as an
 * ARM64/iOS 17 kernel object and as a host-side test binary.
 *
 * OFFLINE / HOST-VERIFIED ONLY. No hardware probe has been executed.
 */
#ifndef POLARIS_BOARD_H
#define POLARIS_BOARD_H

#include <stddef.h>
#include <stdint.h>

#define POLARIS_COMPAT "xiaomi,polaris"
#define POLARIS_SOC_COMPAT "qcom,sdm845"

/* Touch: Synaptics S3330 at I2C 0x20 on QUPv3 SE14, 400 kHz */
#define POLARIS_TOUCH_I2C_ADDR 0x20u
#define POLARIS_SE14_MMIO 0x0000000000a98000ULL
#define POLARIS_TOUCH_GPIO_SDA 33u
#define POLARIS_TOUCH_GPIO_SCL 34u
#define POLARIS_TOUCH_GPIO_RESET 99u
#define POLARIS_TOUCH_GPIO_VIO 23u
#define POLARIS_TOUCH_IRQ 125u
#define POLARIS_RMI4_F01_DATA_BASE 0x06u
#define POLARIS_RMI4_PDT_ID 0x23AFu
#define POLARIS_RMI4_F12_QUERY8_LEN 1u
#define POLARIS_F12_MAX_FRAME 80u

/* TLMM tiles are not flat on SDM845 */
#define POLARIS_TLMM_NORTH_OFFSET 0x500000u /* GPIO 33/34/99 */
#define POLARIS_TLMM_SOUTH_OFFSET 0x900000u /* GPIO 23 */
#define POLARIS_TLMM_EAST_OFFSET 0x100000u  /* IRQ 125 */

/* GCC SE14 clock registers; old-chain XNU probe measured votes absent
 * and RCG = 0x80000000 (ROOT_OFF), so SE14 MMIO was withheld. */
#define POLARIS_GCC_S6_VOTE 0x000000000018734ULL
#define POLARIS_GCC_S6_VOTE_BIT 28u
#define POLARIS_GCC_WRAP1_MAHB 0x00000000001800cULL
#define POLARIS_GCC_WRAP1_MAHB_BIT 20u
#define POLARIS_GCC_WRAP1_SAHB 0x000000000018010ULL
#define POLARIS_GCC_WRAP1_SAHB_BIT 21u
#define POLARIS_GCC_SE14_RCG 0x000000000018738ULL
#define POLARIS_GCC_RCG_ROOT_OFF 0x80000000u

/* Platform ADT constants (identical to scripts/make-polaris-adt.py) */
#define POLARIS_GICD 0x17a00000ULL
#define POLARIS_GICR 0x17a60000ULL
#define POLARIS_TIMEBASE_HZ 19200000u
#define POLARIS_TIMER_INTID 19u

/* Hardware identity gate */
struct polaris_board_id {
    const char *model;      /* must equal "xiaomi,polaris" */
    const char *soc;        /* must equal "qcom,sdm845" */
    uint64_t mmio_base;     /* TLMM base, for reference only */
};

/* Result codes; fail-closed by default */
enum polaris_gate {
    POLARIS_GATE_REFUSED = 0,
    POLARIS_GATE_ALLOWED = 1
};

/* One decoded contact from a contiguous F12 frame */
struct polaris_contact {
    uint16_t x;
    uint16_t y;
    uint8_t finger_id;
};

int polaris_board_match(const struct polaris_board_id *id);
int polaris_se14_clocks_ready(uint32_t s6_vote, uint32_t m_ahb,
                              uint32_t s_ahb, uint32_t rcg);
int polaris_f12_decode(const uint8_t *frame, size_t len,
                       struct polaris_contact *out, size_t max_contacts);

#endif /* POLARIS_BOARD_H */
