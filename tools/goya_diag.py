#!/usr/bin/env python3
"""
Goya HL-1000 Read-Only Diagnostics Tool

Reads boot status, error registers, SPI controller info, and other
diagnostic data from a Habana Goya card via PCIe BAR0 mmap.

This tool performs NO WRITES — completely safe for inspection.

Usage:
    sudo python3 goya_diag.py
    sudo python3 goya_diag.py --device 0000:03:00.0
    sudo python3 goya_diag.py --verbose

Requires: root (for BAR0 mmap access)
Dependencies: Python 3.8+ standard library only
"""

import argparse
import glob
import mmap
import os
import struct
import sys

# Allow running from tools/ or repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from reference.register_defs import (
    BAR0_TO_CFG_OFFSET, SPI, PSOC, bar0_offset,
    SRAM_BASE_ADDR, CFG_BASE, CFG_BAR_SIZE,
    TPC_MAX_NUM, MME_MAX_NUM, DMA_MAX_NUM,
)
from reference.boot_status_codes import (
    BootStatus, BootError0, DeviceStatus0,
    decode_boot_errors, decode_device_status,
)

GOYA_VENDOR_ID = 0x1DA3
GOYA_DEVICE_ID = 0x0001


def find_goya_devices() -> list[str]:
    """Find Goya devices on the PCI bus by vendor:device ID."""
    devices = []
    for path in sorted(glob.glob("/sys/bus/pci/devices/*")):
        try:
            vendor = open(os.path.join(path, "vendor")).read().strip()
            device = open(os.path.join(path, "device")).read().strip()
            if int(vendor, 16) == GOYA_VENDOR_ID and int(device, 16) == GOYA_DEVICE_ID:
                devices.append(os.path.basename(path))
        except (OSError, ValueError):
            continue
    return devices


def open_bar0(bdf: str) -> mmap.mmap:
    """Memory-map BAR0 of a PCI device."""
    resource_path = f"/sys/bus/pci/devices/{bdf}/resource0"
    if not os.path.exists(resource_path):
        raise FileNotFoundError(f"BAR0 resource not found: {resource_path}")

    fd = os.open(resource_path, os.O_RDONLY | os.O_SYNC)
    try:
        size = os.path.getsize(resource_path)
        if size == 0:
            # resource0 may show 0 size; use known BAR0 size
            size = CFG_BAR_SIZE
        mm = mmap.mmap(fd, size, mmap.MAP_SHARED, mmap.PROT_READ)
    finally:
        os.close(fd)
    return mm


def read_reg32(mm: mmap.mmap, bar0_off: int) -> int:
    """Read a 32-bit register from BAR0 mmap."""
    return struct.unpack_from("<I", mm, bar0_off)[0]


def read_cfg_reg(mm: mmap.mmap, cfg_offset: int) -> int:
    """Read a 32-bit register given its CFG-relative offset."""
    return read_reg32(mm, BAR0_TO_CFG_OFFSET + cfg_offset)


def print_header(title: str):
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}")


def print_field(label: str, value: str, indent: int = 2):
    print(f"{' ' * indent}{label:<32s} {value}")


def run_diagnostics(bdf: str, verbose: bool = False):
    """Run full read-only diagnostics on a Goya device."""

    sysfs = f"/sys/bus/pci/devices/{bdf}"

    # --- PCI Info ---
    print_header(f"Goya HL-1000 Diagnostics — {bdf}")

    enabled = "unknown"
    try:
        enabled = open(os.path.join(sysfs, "enable")).read().strip()
    except OSError:
        pass
    print_field("PCI BDF", bdf)
    print_field("PCI Enabled", enabled)

    # Check if driver is bound
    driver_path = os.path.join(sysfs, "driver")
    if os.path.islink(driver_path):
        driver = os.path.basename(os.readlink(driver_path))
        print_field("Bound Driver", driver)
    else:
        print_field("Bound Driver", "(none)")

    # Check device node
    if os.path.exists("/dev/hl0"):
        print_field("Device Node", "/dev/hl0 exists")
    else:
        print_field("Device Node", "/dev/hl0 NOT found")

    # --- BAR0 Access ---
    print_header("BAR0 Register Dump")

    try:
        mm = open_bar0(bdf)
    except Exception as e:
        print(f"  ERROR: Cannot open BAR0: {e}")
        print(f"  Ensure device is enabled: echo 1 | sudo tee {sysfs}/enable")
        print(f"  Ensure habanalabs driver is NOT bound (or use vfio)")
        return

    try:
        # --- Boot Status ---
        boot_status_raw = read_cfg_reg(mm, PSOC.CPU_BOOT_STATUS)
        try:
            boot_status = BootStatus(boot_status_raw)
            status_name = boot_status.name
        except ValueError:
            status_name = "UNKNOWN"

        print_field("Boot Status (raw)", f"0x{boot_status_raw:08X} ({boot_status_raw})")
        print_field("Boot Status (decoded)", f"{status_name}")
        print_field("Meaning", BootStatus.describe(boot_status_raw))

        # --- Boot Errors ---
        boot_err0 = read_cfg_reg(mm, PSOC.CPU_BOOT_ERR0)
        print_field("Boot Error0 (raw)", f"0x{boot_err0:08X}")
        for err_str in decode_boot_errors(boot_err0):
            print_field("", f"  {err_str}")

        # --- Device Status ---
        dev_sts0 = read_cfg_reg(mm, PSOC.CPU_BOOT_DEV_STS0)
        print_field("Device Status0 (raw)", f"0x{dev_sts0:08X}")
        for feat_str in decode_device_status(dev_sts0):
            print_field("", f"  {feat_str}")

        # --- Boot FSM ---
        boot_fsm = read_cfg_reg(mm, PSOC.BOOT_SEQ_FSM)
        print_field("Boot Seq FSM", f"0x{boot_fsm:08X}")

        spi_img_sts = read_cfg_reg(mm, PSOC.SPI_IMG_STS)
        print_field("SPI Image Status", f"0x{spi_img_sts:08X}")

        spi_mem_en = read_cfg_reg(mm, PSOC.SPI_MEM_EN)
        print_field("SPI Mem Enable", f"0x{spi_mem_en:08X}")

        pci_fw_fsm = read_cfg_reg(mm, PSOC.PCI_FW_FSM)
        print_field("PCI FW FSM", f"0x{pci_fw_fsm:08X}")

        # --- Boot Strap ---
        if verbose:
            boot_strap = read_cfg_reg(mm, PSOC.BOOT_STRAP_PINS)
            print_field("Boot Strap Pins", f"0x{boot_strap:08X}")

            uboot_magic = read_cfg_reg(mm, PSOC.UBOOT_MAGIC)
            print_field("U-Boot Magic", f"0x{uboot_magic:08X}")

            app_status = read_cfg_reg(mm, PSOC.APP_STATUS)
            print_field("App Status", f"0x{app_status:08X}")

            btl_sts = read_cfg_reg(mm, PSOC.BTL_STS)
            print_field("BTL Status", f"0x{btl_sts:08X}")

        # --- SPI Controller ---
        print_header("SPI Controller (DW_apb_ssi)")

        ssi_version = read_cfg_reg(mm, SPI.SSI_VERSION_ID)
        print_field("SSI Version ID", f"0x{ssi_version:08X}")
        if ssi_version == 0x00000000 or ssi_version == 0xFFFFFFFF:
            print_field("WARNING", "SPI controller may be clock-gated or inaccessible")

        ssi_idr = read_cfg_reg(mm, SPI.IDR)
        print_field("SSI IDR", f"0x{ssi_idr:08X}")

        ssienr = read_cfg_reg(mm, SPI.SSIENR)
        print_field("SSIENR (enable)", f"0x{ssienr:08X} ({'enabled' if ssienr & 1 else 'disabled'})")

        ctrlr0 = read_cfg_reg(mm, SPI.CTRLR0)
        print_field("CTRLR0", f"0x{ctrlr0:08X}")
        dfs = ctrlr0 & 0xF
        tmod = (ctrlr0 >> 8) & 0x3
        tmod_names = {0: "TX&RX", 1: "TX-only", 2: "RX-only", 3: "EEPROM-read"}
        print_field("  Data Frame Size", f"{dfs + 1} bits")
        print_field("  Transfer Mode", tmod_names.get(tmod, f"unknown({tmod})"))

        baudr = read_cfg_reg(mm, SPI.BAUDR)
        print_field("BAUDR (clock div)", f"{baudr}")

        sr = read_cfg_reg(mm, SPI.SR)
        print_field("SR (status)", f"0x{sr:08X}")
        sr_flags = []
        if sr & SPI.SR_BITS.BUSY: sr_flags.append("BUSY")
        if sr & SPI.SR_BITS.TFNF: sr_flags.append("TFNF")
        if sr & SPI.SR_BITS.TFE:  sr_flags.append("TFE")
        if sr & SPI.SR_BITS.RFNE: sr_flags.append("RFNE")
        if sr & SPI.SR_BITS.RFF:  sr_flags.append("RFF")
        print_field("  Flags", " | ".join(sr_flags) if sr_flags else "(none)")

        txflr = read_cfg_reg(mm, SPI.TXFLR)
        rxflr = read_cfg_reg(mm, SPI.RXFLR)
        print_field("TX FIFO Level", str(txflr))
        print_field("RX FIFO Level", str(rxflr))

        if verbose:
            ctrlr1 = read_cfg_reg(mm, SPI.CTRLR1)
            print_field("CTRLR1 (NDF)", f"0x{ctrlr1:08X}")
            ser = read_cfg_reg(mm, SPI.SER)
            print_field("SER (slave sel)", f"0x{ser:08X}")
            imr = read_cfg_reg(mm, SPI.IMR)
            print_field("IMR (int mask)", f"0x{imr:08X}")
            rx_sample_dly = read_cfg_reg(mm, SPI.RX_SAMPLE_DLY)
            print_field("RX Sample Delay", f"0x{rx_sample_dly:08X}")

        # --- SRAM Probe ---
        if verbose:
            print_header("SRAM Probe (first 16 bytes)")
            for i in range(0, 16, 4):
                val = read_reg32(mm, i)
                print_field(f"SRAM+0x{i:04X}", f"0x{val:08X}")

        # --- Summary ---
        print_header("Summary")
        if boot_status_raw == BootStatus.DRAM_RDY:
            print("  Card is stuck at DRAM_RDY (status 2).")
            print("  This is typical for engineering samples with empty SPI flash.")
            print("  The ARC CPU completed DRAM init but has no preboot firmware.")
            print("")
            print("  Next step: Use goya_spi_flash.py to program the SPI flash")
            print("  with goya-boot-fit.itb firmware.")
        elif boot_status_raw == BootStatus.WAITING_FOR_BOOT_FIT:
            print("  Card reached WAITING_FOR_BOOT_FIT (status 16).")
            print("  SPI flash has valid preboot. Load the habanalabs driver")
            print("  and it should proceed with firmware loading.")
        elif boot_status_raw == BootStatus.READY_TO_BOOT:
            print("  Card is READY_TO_BOOT (status 15). Fully operational.")
        elif boot_status_raw == BootStatus.NA:
            print("  Boot status is NA (0). Card may not be powered or enabled.")
            print(f"  Try: echo 1 | sudo tee {sysfs}/enable")
        else:
            print(f"  Boot status: {boot_status_raw} ({status_name})")
            print("  Check dmesg for more details: dmesg | grep habanalabs")

    finally:
        mm.close()


def main():
    parser = argparse.ArgumentParser(
        description="Goya HL-1000 Read-Only Diagnostics",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  sudo python3 goya_diag.py                    # Auto-detect device
  sudo python3 goya_diag.py -d 0000:03:00.0    # Specific device
  sudo python3 goya_diag.py -v                  # Verbose output
        """,
    )
    parser.add_argument(
        "-d", "--device",
        help="PCI BDF address (e.g. 0000:03:00.0). Auto-detected if omitted.",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Show additional registers and SRAM probe",
    )
    args = parser.parse_args()

    if os.geteuid() != 0:
        print("ERROR: This tool requires root access for BAR0 mmap.")
        print("Run with: sudo python3 goya_diag.py")
        sys.exit(1)

    if args.device:
        bdf = args.device
    else:
        devices = find_goya_devices()
        if not devices:
            print("No Goya devices found (vendor 1DA3).")
            print("Check: lspci -d 1da3:")
            sys.exit(1)
        if len(devices) > 1:
            print(f"Multiple Goya devices found: {', '.join(devices)}")
            print("Use --device to select one.")
        bdf = devices[0]

    run_diagnostics(bdf, verbose=args.verbose)


if __name__ == "__main__":
    main()
