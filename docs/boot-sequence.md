# Habana Goya HL-1000 — ARC CPU Boot Sequence

## Overview

The Goya ASIC contains an ARC HS38 CPU (the "PSOC") that manages device initialization,
firmware loading, thermal monitoring, and host communication. The boot sequence is a
multi-stage process that requires both on-chip SPI flash firmware and host-provided
firmware images.

## Boot Stages

```
 Power On
    |
    v
 ARC Boot ROM (mask ROM in silicon)
    |
    v
 Read SPI Flash ──────────────── If empty: STALL (status stays at 2)
    |
    v
 Preboot Firmware (from SPI)
    |  - Security initialization
    |  - PLL configuration
    |  - Sets status = IN_PREBOOT (5)
    v
 DRAM Initialization
    |  - Trains DDR4 interface
    |  - Sets status = DRAM_RDY (2)
    v
 Preboot continues
    |  - iATU configuration (PCIe address translation)
    |  - Sets status = WAITING_FOR_BOOT_FIT (16)
    v
 Host Driver: sends goya-boot-fit.itb to SRAM
    |  - Written to SRAM at offset 0x200000 (BOOT_FIT_SRAM_OFFSET)
    |  - Driver signals KMD_MSG_FIT_RDY
    v
 U-Boot (from boot-fit.itb)
    |  - Sets status = IN_UBOOT (7)
    |  - DRAM init verification
    |  - Requests Linux FIT image
    v
 Host Driver: sends goya-fit.itb to DDR
    |  - Written to DDR at offset 0x800000 (LINUX_FW_OFFSET)
    v
 Linux (from fit.itb)
    |  - Full ARC Linux boots
    |  - Thermal monitoring
    |  - Communication protocol init
    |  - Sets status = READY_TO_BOOT (15)
    v
 Device Operational
    - /dev/hl0 appears
    - Host driver creates command queues
    - TPC/MME/DMA engines available
```

## Engineering Sample Problem

Engineering sample cards have **empty SPI flash** — the flash chip is present but was never
programmed at the factory. This means:

1. ARC boot ROM starts
2. Reads SPI flash → finds nothing (all 0xFF)
3. Some minimal HW init still runs (PLLs, DRAM controller basics)
4. Boot status register gets set to **2 (DRAM_RDY)**
5. ARC has nowhere to go — no preboot code to execute
6. **Card stalls here permanently**

The host-side `habanalabs` driver waits for status to reach 16 (`WAITING_FOR_BOOT_FIT`),
but it never does. After a timeout (typically 10 seconds), the driver gives up with:

```
habanalabs 0000:03:00.0: CPU boot ready timeout (status = 2)
```

## The Fix

Program the preboot firmware (`goya-boot-fit.itb`) into the SPI flash. The PSOC's SPI
controller is accessible via PCIe BAR0, so this can be done entirely from the host using
the `goya_spi_flash.py` tool.

Once the SPI flash contains valid preboot firmware, the next power cycle / driver reload
will see the ARC boot all the way to status 16, and the driver can complete initialization.

## Boot Status Register

The boot status is read from the PSOC `WARM_REBOOT` register at CFG offset `0xC4B300`
(BAR0 offset `0xCC4B300`).

| Value | Name | Meaning |
|-------|------|---------|
| 0 | NA | Default after reset — ARC hasn't started |
| 1 | IN_WFE | ARC in Wait-For-Event (low power) |
| 2 | DRAM_RDY | DRAM initialized — **ES cards stall here** |
| 3 | SRAM_AVAIL | SRAM available |
| 4 | IN_BTL | Hardware Boot Table Loader active |
| 5 | IN_PREBOOT | Preboot firmware running from SPI |
| 7 | IN_UBOOT | U-Boot running (from boot-fit) |
| 10 | UBOOT_NOT_READY | U-Boot console active, not processing |
| 11 | NIC_FW_RDY | NIC firmware ready |
| 15 | READY_TO_BOOT | Fully operational, accepting commands |
| 16 | WAITING_FOR_BOOT_FIT | Waiting for host to provide boot-fit |
| 17 | SECURITY_READY | Security subsystem initialized |

## Firmware Loading Protocol

The `habanalabs` driver supports two firmware loading protocols:

### Legacy Protocol (Goya v1.1.x)
1. Wait for `WAITING_FOR_BOOT_FIT` (status 16)
2. Write `goya-boot-fit.itb` to SRAM (base + `BOOT_FIT_SRAM_OFFSET`)
3. Signal `KMD_MSG_FIT_RDY` via UBOOT_MAGIC register
4. Wait for `IN_UBOOT` (status 7)
5. Write `goya-fit.itb` to DDR (base + `LINUX_FW_OFFSET`)
6. Wait for `READY_TO_BOOT` (status 15)

### Flexible Protocol (newer FW with `FW_LD_COM_EN` bit)
Uses the `comms_cmd` / `comms_sts` registers for a more robust handshake
with CRC verification and descriptor-based communication.

Goya engineering samples won't use either protocol until SPI flash is programmed,
since the card never reaches the stage where these protocols activate.

## Key Memory Addresses

| Address | Size | Purpose |
|---------|------|---------|
| `0x7FF0000000` | 50.625 MB | SRAM base (BAR0 maps this) |
| `0x7FFC000000` | 64 MB | CFG register space (BAR0 offset +0xC000000) |
| `0x7FF8040000` | — | ARC CPU boot address |
| SRAM+`0x200000` | ~800 KB | boot-fit.itb landing zone |
| DDR+`0x800000` | ~10 MB | fit.itb landing zone |
