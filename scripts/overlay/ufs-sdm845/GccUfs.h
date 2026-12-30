// SPDX-License-Identifier: BSD-2-Clause-Patent
// SDM845 (polaris) GCC registers used by UFS, transcribed as facts from the
// public Linux drivers/clk/qcom/gcc-sdm845.c and
// arch/arm64/boot/dts/qcom/sdm845.dtsi. No write is performed by NativeUfs.
#ifndef NATIVE_UFS_GCC_UFS_H
#define NATIVE_UFS_GCC_UFS_H

// Physical windows from the SDM845 device tree (clock-controller@100000, ufshc@1d84000).
#define GCC_BASE                      0x00100000ULL
#define UFS_HC_BASE                   0x01d84000ULL
#define UFS_HC_SIZE                   0x3000ULL

// gcc_ufs_phy_gdsc.gdscr = 0x77004 (same offset as SM8550).
#define GCC_UFS_PHY_GDSCR             0x77004
// SM8550's GCC_UFS_MEM_PHY_GDSCR (0x9e000) has no SDM845 counterpart.
#define GCC_UFS_PHY_AXI_ENABLE        0x7700c
#define GCC_UFS_PHY_AHB_ENABLE        0x77010
#define GCC_UFS_PHY_TX_SYMBOL0_ENABLE 0x77014
#define GCC_UFS_PHY_RX_SYMBOL0_ENABLE 0x77018
#define GCC_UFS_PHY_RX_SYMBOL1_ENABLE 0x770a8
#define GCC_UFS_PHY_UNIPRO_CORE_ENABLE 0x77054
#define GCC_UFS_PHY_ICE_CORE_ENABLE   0x77058
#define GCC_UFS_PHY_PHY_AUX_ENABLE    0x7708c
// gcc_aggre_ufs_phy_axi_clk (SDM845 0x82024, hwcg bit1).
#define GCC_AGGRE_UFS_PHY_AXI_ENABLE  0x82024

#define GCC_UFS_BRANCH_ENABLE_BIT     0x1U

// hwcg_bit=1 on gcc_ufs_phy_ahb_clk and gcc_aggre_ufs_phy_axi_clk, so CLK_OFF on
// an idle branch is normal. Reset and RPMh/TCSR/QMP-PHY programming remain
// unqualified; NativeUfs must not write them speculatively.
#endif
