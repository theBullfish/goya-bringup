"""
Habana Goya HL-1000 Boot Status Codes and Error Definitions

Extracted from habanalabs-dkms-1.1.1-94:
  - include/common/hl_boot_if.h

These enums and bit definitions describe the ARC CPU boot sequence
as observed through PCIe BAR0 scratchpad/status registers.

License: MIT (enum values are factual hardware interface data)
"""

from enum import IntEnum, IntFlag


class BootStatus(IntEnum):
    """CPU boot status values read from WARM_REBOOT register (0xC4B300).

    The ARC CPU writes these values as it progresses through boot stages.
    Engineering samples with empty SPI flash typically stall at DRAM_RDY (2).
    """
    NA                      = 0   # Default after chip reset
    IN_WFE                  = 1   # Wait For Event (low power)
    DRAM_RDY                = 2   # DRAM initialized, waiting for preboot
    SRAM_AVAIL              = 3   # SRAM available
    IN_BTL                  = 4   # In Boot Table Loader (H/W FSM)
    IN_PREBOOT              = 5   # Preboot firmware running
    IN_SPL                  = 6   # (deprecated) SPL running
    IN_UBOOT                = 7   # U-Boot running
    DRAM_INIT_FAIL          = 8   # (deprecated) DRAM init failed
    FIT_CORRUPTED           = 9   # (deprecated) FIT image corrupt
    UBOOT_NOT_READY         = 10  # U-Boot console active, not ready
    NIC_FW_RDY              = 11  # NIC firmware ready
    TS_INIT_FAIL            = 12  # (deprecated) Thermal sensor init failed
    DRAM_SKIPPED            = 13  # (deprecated) DRAM init skipped
    BMC_WAITING_SKIPPED     = 14  # (deprecated) BMC wait skipped
    READY_TO_BOOT           = 15  # Ready for host commands
    WAITING_FOR_BOOT_FIT    = 16  # Waiting for host to send boot-fit
    SECURITY_READY          = 17  # Security initialized

    @classmethod
    def describe(cls, value: int) -> str:
        """Return human-readable description of a boot status value."""
        descriptions = {
            0:  "Reset default — ARC hasn't started",
            1:  "Wait For Event — ARC in low-power state",
            2:  "DRAM Ready — stuck here if SPI flash is empty (engineering sample)",
            3:  "SRAM available for use",
            4:  "In Boot Table Loader (hardware FSM)",
            5:  "Preboot firmware is running from SPI flash",
            6:  "(deprecated) SPL stage",
            7:  "U-Boot is running",
            8:  "(deprecated) DRAM initialization failed",
            9:  "(deprecated) FIT image corrupted",
            10: "U-Boot console active but not processing commands",
            11: "NIC firmware ready (after DRAM and NIC init)",
            12: "(deprecated) Thermal sensor init failed",
            13: "(deprecated) DRAM init was skipped",
            14: "(deprecated) BMC wait was skipped",
            15: "Ready to boot — accepting host commands",
            16: "Waiting for host to provide boot-fit image via SRAM",
            17: "Security subsystem initialized, device accessible",
        }
        return descriptions.get(value, f"Unknown status ({value})")


class BootError0(IntFlag):
    """CPU boot error bits from SCRATCHPAD_24 (0xC4B160).

    Only valid when ENABLED bit (31) is set — indicates FW populates these.
    """
    DRAM_INIT_FAIL          = (1 << 0)
    FIT_CORRUPTED           = (1 << 1)
    TS_INIT_FAIL            = (1 << 2)   # Warning, boot continues
    DRAM_SKIPPED            = (1 << 3)
    BMC_WAIT_SKIPPED        = (1 << 4)
    NIC_DATA_NOT_RDY        = (1 << 5)
    NIC_FW_FAIL             = (1 << 6)
    SECURITY_NOT_RDY        = (1 << 7)
    SECURITY_FAIL           = (1 << 8)
    EFUSE_FAIL              = (1 << 9)
    PRI_IMG_VER_FAIL        = (1 << 10)  # Preboot primary image checksum fail
    SEC_IMG_VER_FAIL        = (1 << 11)  # Preboot secondary image checksum fail
    PLL_FAIL                = (1 << 12)
    DEVICE_UNUSABLE_FAIL    = (1 << 13)
    ARC0_HALT_ACK_NOT_RCVD  = (1 << 14)
    ARC1_HALT_ACK_NOT_RCVD  = (1 << 15)
    ARC0_RUN_ACK_NOT_RCVD   = (1 << 16)
    ARC1_RUN_ACK_NOT_RCVD   = (1 << 17)
    ENABLED                 = (1 << 31)  # Error register is populated by FW


class DeviceStatus0(IntFlag):
    """CPU boot device status bits from SCRATCHPAD_20 (0xC4B150).

    Only valid when ENABLED bit (31) is set.
    """
    SECURITY_EN         = (1 << 0)
    DEBUG_EN            = (1 << 1)
    WATCHDOG_EN         = (1 << 2)
    DRAM_INIT_EN        = (1 << 3)
    BMC_WAIT_EN         = (1 << 4)
    E2E_CRED_EN         = (1 << 5)
    HBM_CRED_EN         = (1 << 6)
    RL_EN               = (1 << 7)
    SRAM_SCR_EN         = (1 << 8)
    DRAM_SCR_EN         = (1 << 9)
    FW_HARD_RST_EN      = (1 << 10)
    PLL_INFO_EN         = (1 << 11)
    SP_SRAM_EN          = (1 << 12)
    CLK_GATE_EN         = (1 << 13)
    HBM_ECC_EN          = (1 << 14)
    PKT_PI_ACK_EN       = (1 << 15)
    FW_LD_COM_EN        = (1 << 16)  # Flexible FW loading protocol
    FW_IATU_CONF_EN     = (1 << 17)
    FW_NIC_MAC_EN       = (1 << 18)
    DYN_PLL_EN          = (1 << 19)
    GIC_PRIVILEGED_EN   = (1 << 20)
    EQ_INDEX_EN         = (1 << 21)
    MULTI_IRQ_POLL_EN   = (1 << 22)
    ENABLED             = (1 << 31)  # Status register is populated by FW


class KmdMsg(IntEnum):
    """Messages from kernel-mode driver to firmware."""
    NA          = 0
    GOTO_WFE    = 1
    FIT_RDY     = 2
    SKIP_BMC    = 3
    LOW_PLL_OPP = 4
    RST_DEV     = 5


class CommsCmd(IntEnum):
    """FW loading communication commands (flexible protocol)."""
    NOOP            = 0
    CLR_STS         = 1
    RST_STATE       = 2
    PREP_DESC       = 3
    DATA_RDY        = 4
    EXEC            = 5
    RST_DEV         = 6
    GOTO_WFE        = 7
    SKIP_BMC        = 8
    LOW_PLL_OPP     = 9
    PREP_DESC_ELBI  = 10


class CommsSts(IntEnum):
    """FW loading communication status responses."""
    NOOP        = 0
    ACK         = 1
    OK          = 2
    ERR         = 3
    VALID_ERR   = 4
    TIMEOUT_ERR = 5


# Communication register encoding helpers
COMMS_COMMAND_SIZE_SHIFT = 0
COMMS_COMMAND_SIZE_MASK  = 0x1FFFFFF
COMMS_COMMAND_CMD_SHIFT  = 27
COMMS_COMMAND_CMD_MASK   = 0xF8000000

COMMS_STATUS_OFFSET_SHIFT       = 0
COMMS_STATUS_OFFSET_MASK        = 0x03FFFFFF
COMMS_STATUS_OFFSET_ALIGN_SHIFT = 2
COMMS_STATUS_RAM_TYPE_SHIFT     = 26
COMMS_STATUS_RAM_TYPE_MASK      = 0x0C000000
COMMS_STATUS_STATUS_SHIFT       = 28
COMMS_STATUS_STATUS_MASK        = 0xF0000000


def decode_boot_errors(value: int) -> list[str]:
    """Decode boot error register into list of human-readable error strings."""
    if not (value & BootError0.ENABLED):
        return ["Error register not populated by FW (ENABLED bit not set)"]

    errors = []
    for flag in BootError0:
        if flag == BootError0.ENABLED:
            continue
        if value & flag:
            errors.append(flag.name.replace("_", " ").title())
    return errors if errors else ["No errors"]


def decode_device_status(value: int) -> list[str]:
    """Decode device status register into list of active feature strings."""
    if not (value & DeviceStatus0.ENABLED):
        return ["Status register not populated by FW (ENABLED bit not set)"]

    features = []
    for flag in DeviceStatus0:
        if flag == DeviceStatus0.ENABLED:
            continue
        if value & flag:
            features.append(flag.name.replace("_", " ").title())
    return features if features else ["No features enabled"]
