"""
Habana Goya HL-1000 Register Definitions

Extracted from habanalabs-dkms-1.1.1-94 kernel driver source headers:
  - include/goya/asic_reg/psoc_spi_regs.h
  - include/goya/asic_reg/psoc_global_conf_regs.h
  - include/goya/goya.h
  - include/goya/goya_fw_if.h
  - include/goya/goya_reg_map.h

All CFG offsets are relative to CFG_BASE (0x7FFC000000).
BAR0 offsets add 0xC000000 (the gap between SRAM_BASE and CFG_BASE).

License: MIT (register offsets are factual hardware data)
"""

# === BAR Layout ===

SRAM_CFG_BAR_ID = 0       # BAR0: SRAM + CFG (256 MB)
MSIX_BAR_ID = 2           # BAR2: MSI-X (4 KB)
DDR_BAR_ID = 4            # BAR4: DDR

CFG_BAR_SIZE = 0x10000000  # 256 MB

SRAM_BASE_ADDR = 0x7FF0000000
SRAM_SIZE = 0x32A0000      # 50.625 MB

CFG_BASE = 0x7FFC000000
CFG_SIZE = 0x4000000       # 64 MB (32 MB CFG + 32 MB DBG)

DRAM_PHYS_BASE = 0x0
HOST_PHYS_BASE = 0x8000000000

# Offset from BAR0 base to CFG register space
# CFG_BASE - SRAM_BASE_ADDR = 0xC000000
BAR0_TO_CFG_OFFSET = CFG_BASE - SRAM_BASE_ADDR  # 0xC000000


# === PSOC SPI Controller (Synopsys DW_apb_ssi) ===
# CFG-relative offsets from psoc_spi_regs.h

class SPI:
    """PSOC SPI controller registers (DW_apb_ssi)."""

    # CFG-relative offsets
    CTRLR0          = 0xC43000  # Control Register 0
    CTRLR1          = 0xC43004  # Control Register 1 (NDF for RX-only/EEPROM)
    SSIENR          = 0xC43008  # SSI Enable (0=disabled, 1=enabled)
    MWCR            = 0xC4300C  # Microwire Control
    SER             = 0xC43010  # Slave Enable Register
    BAUDR           = 0xC43014  # Baud Rate Select
    TXFTLR          = 0xC43018  # TX FIFO Threshold Level
    RXFTLR          = 0xC4301C  # RX FIFO Threshold Level
    TXFLR           = 0xC43020  # TX FIFO Level Register
    RXFLR           = 0xC43024  # RX FIFO Level Register
    SR              = 0xC43028  # Status Register
    IMR             = 0xC4302C  # Interrupt Mask Register
    ISR             = 0xC43030  # Interrupt Status Register
    RISR            = 0xC43034  # Raw Interrupt Status Register
    TXOICR          = 0xC43038  # TX FIFO Overflow Interrupt Clear
    RXOICR          = 0xC4303C  # RX FIFO Overflow Interrupt Clear
    RXUICR          = 0xC43040  # RX FIFO Underflow Interrupt Clear
    MSTICR          = 0xC43044  # Multi-Master Interrupt Clear
    ICR             = 0xC43048  # Interrupt Clear Register
    IDR             = 0xC43058  # Identification Register
    SSI_VERSION_ID  = 0xC4305C  # Component Version (e.g. 0x3430322A)
    DR0             = 0xC43060  # Data Register (TX/RX FIFO access)
    # DR1..DR35 at 0xC43064..0xC430EC (each +4)
    RX_SAMPLE_DLY   = 0xC430F0  # RX Sample Delay

    # CTRLR0 bit fields
    class CTRLR0_BITS:
        DFS_MASK    = 0xF       # Bits [3:0]: Data Frame Size (0-15 → 1-16 bits)
        DFS_8BIT    = 0x7       # 8-bit frames
        FRF_SHIFT   = 4         # Bits [5:4]: Frame Format
        FRF_MOTOROLA = 0x0      # Motorola SPI
        SCPH_BIT    = 6         # SPI Clock Phase
        SCPOL_BIT   = 7         # SPI Clock Polarity
        TMOD_SHIFT  = 8         # Bits [9:8]: Transfer Mode
        TMOD_TX_RX  = 0x0       # Transmit & Receive
        TMOD_TX     = 0x1       # Transmit Only
        TMOD_RX     = 0x2       # Receive Only
        TMOD_EEPROM = 0x3       # EEPROM Read (TX cmd+addr, then RX data)
        SLV_OE_BIT  = 10        # Slave Output Enable
        SRL_BIT     = 11        # Shift Register Loop (test mode)
        CFS_SHIFT   = 12        # Bits [15:12]: Control Frame Size

    # SR (Status Register) bit fields
    class SR_BITS:
        BUSY = (1 << 0)  # SSI Busy Flag
        TFNF = (1 << 1)  # TX FIFO Not Full
        TFE  = (1 << 2)  # TX FIFO Empty
        RFNE = (1 << 3)  # RX FIFO Not Empty
        RFF  = (1 << 4)  # RX FIFO Full
        TXE  = (1 << 5)  # Transmission Error
        DCOL = (1 << 6)  # Data Collision Error


# === PSOC Global Configuration ===
# CFG-relative offsets from psoc_global_conf_regs.h

class PSOC:
    """PSOC global configuration registers."""

    NON_RST_FLOPS_0     = 0xC4B000
    NON_RST_FLOPS_1     = 0xC4B004
    NON_RST_FLOPS_2     = 0xC4B008
    NON_RST_FLOPS_3     = 0xC4B00C

    PCI_FW_FSM          = 0xC4B020
    BOOT_SEQ_RE_START   = 0xC4B024
    BTM_FSM             = 0xC4B028
    SW_BTM_FSM          = 0xC4B030
    SW_BOOT_SEQ_FSM     = 0xC4B034
    BOOT_SEQ_TIMEOUT    = 0xC4B038

    SPI_MEM_EN          = 0xC4B040  # SPI memory-mapped access enable
    PRSTN               = 0xC4B044
    PCIE_EN             = 0xC4B048
    SPI_IMG_STS         = 0xC4B050  # SPI image status
    BOOT_SEQ_FSM        = 0xC4B054  # Boot sequence FSM state

    # Scratchpad registers (used for FW ↔ host communication)
    SCRATCHPAD_0        = 0xC4B100
    SCRATCHPAD_20       = 0xC4B150  # CPU_BOOT_DEV_STS0
    SCRATCHPAD_24       = 0xC4B160  # CPU_BOOT_ERR0

    # Boot communication registers
    WARM_REBOOT         = 0xC4B300  # CPU boot status
    UBOOT_MAGIC         = 0xC4B304
    SPL_SOURCE          = 0xC4B308
    APP_STATUS          = 0xC4B320
    BTL_STS             = 0xC4B340
    BOOT_STRAP_PINS     = 0xC4B430

    # Reset configuration
    UNIT_RST_N          = 0xC4B480
    RST_SRC             = 0xC4B490

    # Aliases from goya_reg_map.h
    CPU_BOOT_STATUS     = WARM_REBOOT       # 0xC4B300
    CPU_BOOT_DEV_STS0   = SCRATCHPAD_20     # 0xC4B150
    CPU_BOOT_ERR0       = SCRATCHPAD_24     # 0xC4B160


# === Firmware Loading Constants ===
# From goya_fw_if.h

CPU_BOOT_ADDR       = 0x7FF8040000  # ARC CPU boot address
UBOOT_FW_OFFSET     = 0x100000     # 1 MB offset in SRAM for boot-fit
LINUX_FW_OFFSET     = 0x800000     # 8 MB offset in DDR for fit
BOOT_FIT_SRAM_OFFSET = 0x200000    # From hl_boot_if.h


# === Hardware Limits ===

TPC_MAX_NUM = 8
MME_MAX_NUM = 1
DMA_MAX_NUM = 5
GOYA_MSIX_ENTRIES = 8


def bar0_offset(cfg_offset: int) -> int:
    """Convert a CFG-relative register offset to a BAR0 mmap offset.

    Example:
        bar0_offset(SPI.CTRLR0)  # 0xC43000 → 0xCC43000
        bar0_offset(PSOC.WARM_REBOOT)  # 0xC4B300 → 0xCC4B300
    """
    return BAR0_TO_CFG_OFFSET + cfg_offset
