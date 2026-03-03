#!/usr/bin/env python3
"""
Goya HL-1000 SPI Flash Programmer

Programs firmware into the SPI flash of Habana Goya engineering samples
via the PSOC's Synopsys DW_apb_ssi SPI controller, accessed through PCIe BAR0.

This tool is designed for Goya cards with empty SPI flash (engineering samples)
that stall at boot status 2 (DRAM_RDY) because there is no preboot firmware.

Subcommands:
    diag        Read-only diagnostics (boot status, SPI controller state)
    flash-id    Read SPI flash JEDEC ID (read-only)
    read        Read flash contents to file (read-only)
    erase       Erase flash sectors or entire chip
    write       Program firmware file into flash
    verify      Verify flash contents against file

Usage:
    sudo python3 goya_spi_flash.py diag
    sudo python3 goya_spi_flash.py flash-id
    sudo python3 goya_spi_flash.py read -o backup.bin --length 0x100000
    sudo python3 goya_spi_flash.py write --firmware goya-boot-fit.itb
    sudo python3 goya_spi_flash.py verify --firmware goya-boot-fit.itb

Requires: root (for BAR0 mmap access)
Dependencies: Python 3.8+ standard library only

WARNING: Writing to SPI flash is a low-level hardware operation.
         Always backup existing flash contents first (even if empty).
         The --dry-run flag is available for all write operations.
"""

import argparse
import glob
import mmap
import os
import struct
import sys
import time

# Allow running from tools/ or repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from reference.register_defs import (
    BAR0_TO_CFG_OFFSET, CFG_BAR_SIZE, SPI, PSOC, bar0_offset,
)
from reference.boot_status_codes import (
    BootStatus, decode_boot_errors, decode_device_status,
)

# --- Constants ---

GOYA_VENDOR_ID = 0x1DA3
GOYA_DEVICE_ID = 0x0001

# SPI Flash Commands (standard JEDEC/SFDP)
SPI_CMD_RDID        = 0x9F  # Read JEDEC ID (3 bytes: MFR, type, capacity)
SPI_CMD_RDSR        = 0x05  # Read Status Register
SPI_CMD_WRSR        = 0x01  # Write Status Register
SPI_CMD_WREN        = 0x06  # Write Enable
SPI_CMD_WRDI        = 0x04  # Write Disable
SPI_CMD_READ        = 0x03  # Read Data (3-byte addr)
SPI_CMD_FAST_READ   = 0x0B  # Fast Read (3-byte addr + dummy)
SPI_CMD_PP          = 0x02  # Page Program (256 bytes max)
SPI_CMD_SE_4K       = 0x20  # Sector Erase 4KB
SPI_CMD_BE_32K      = 0x52  # Block Erase 32KB
SPI_CMD_BE_64K      = 0xD8  # Block Erase 64KB
SPI_CMD_CE          = 0xC7  # Chip Erase
SPI_CMD_RDSFDP      = 0x5A  # Read SFDP

# SPI Flash Status Register bits
SPI_SR_WIP  = 0x01  # Write In Progress
SPI_SR_WEL  = 0x02  # Write Enable Latch

# Page size for programming
PAGE_SIZE = 256

# Timeouts
SPI_BUSY_TIMEOUT_S      = 0.5    # DW_apb_ssi busy timeout
FLASH_WIP_TIMEOUT_S     = 5.0    # Flash WIP polling (program/erase)
FLASH_CHIP_ERASE_TIMEOUT_S = 120.0  # Chip erase can take minutes

# Known JEDEC manufacturers
JEDEC_MANUFACTURERS = {
    0x01: "Spansion/Cypress/Infineon",
    0x20: "Micron/Numonyx/ST",
    0xC2: "Macronix",
    0xEF: "Winbond",
    0x1F: "Atmel/Microchip",
    0xBF: "SST/Microchip",
    0x9D: "ISSI",
    0x68: "Boya",
    0x0B: "XTX",
}

# Known flash capacities (capacity byte → size)
JEDEC_CAPACITIES = {
    0x14: "1 MB",   0x15: "2 MB",   0x16: "4 MB",
    0x17: "8 MB",   0x18: "16 MB",  0x19: "32 MB",
    0x1A: "64 MB",  0x1B: "128 MB", 0x1C: "256 MB",
}


# --- Low-Level BAR0 Access ---

def find_goya_devices() -> list[str]:
    """Find Goya devices on the PCI bus."""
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


class GoyaBAR0:
    """Memory-mapped access to Goya BAR0 registers."""

    def __init__(self, bdf: str, writable: bool = False):
        self.bdf = bdf
        self.writable = writable
        self._mm = None
        self._fd = None

    def open(self):
        resource_path = f"/sys/bus/pci/devices/{self.bdf}/resource0"
        if not os.path.exists(resource_path):
            raise FileNotFoundError(f"BAR0 resource not found: {resource_path}")

        flags = os.O_RDWR | os.O_SYNC if self.writable else os.O_RDONLY | os.O_SYNC
        self._fd = os.open(resource_path, flags)
        try:
            prot = mmap.PROT_READ | (mmap.PROT_WRITE if self.writable else 0)
            self._mm = mmap.mmap(self._fd, CFG_BAR_SIZE, mmap.MAP_SHARED, prot)
        except Exception:
            os.close(self._fd)
            self._fd = None
            raise

    def close(self):
        if self._mm:
            self._mm.close()
            self._mm = None
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *args):
        self.close()

    def read32(self, bar0_offset: int) -> int:
        """Read 32-bit register at BAR0 offset."""
        return struct.unpack_from("<I", self._mm, bar0_offset)[0]

    def write32(self, bar0_offset: int, value: int):
        """Write 32-bit register at BAR0 offset."""
        if not self.writable:
            raise RuntimeError("BAR0 opened read-only")
        struct.pack_into("<I", self._mm, bar0_offset, value & 0xFFFFFFFF)

    def read_cfg(self, cfg_offset: int) -> int:
        """Read register by CFG-relative offset."""
        return self.read32(BAR0_TO_CFG_OFFSET + cfg_offset)

    def write_cfg(self, cfg_offset: int, value: int):
        """Write register by CFG-relative offset."""
        self.write32(BAR0_TO_CFG_OFFSET + cfg_offset, value)


# --- DW_apb_ssi SPI Controller Interface ---

class DWapbSSI:
    """Synopsys DesignWare DW_apb_ssi SPI controller driver.

    Operates the SPI controller via CFG register space to communicate
    with the SPI NOR flash chip on the Goya PSOC.
    """

    def __init__(self, bar: GoyaBAR0):
        self.bar = bar

    def _read(self, reg_offset: int) -> int:
        return self.bar.read_cfg(reg_offset)

    def _write(self, reg_offset: int, value: int):
        self.bar.write_cfg(reg_offset, value)

    def disable(self):
        """Disable the SPI controller (required before configuration changes)."""
        self._write(SPI.SSIENR, 0)

    def enable(self):
        """Enable the SPI controller."""
        self._write(SPI.SSIENR, 1)

    def is_busy(self) -> bool:
        """Check if the SPI controller is busy."""
        return bool(self._read(SPI.SR) & SPI.SR_BITS.BUSY)

    def wait_not_busy(self, timeout: float = SPI_BUSY_TIMEOUT_S):
        """Wait for the SPI controller to become idle."""
        deadline = time.monotonic() + timeout
        while self.is_busy():
            if time.monotonic() > deadline:
                raise TimeoutError("SPI controller busy timeout")
            time.sleep(0.0001)

    def wait_tx_empty(self, timeout: float = SPI_BUSY_TIMEOUT_S):
        """Wait for TX FIFO to drain."""
        deadline = time.monotonic() + timeout
        while not (self._read(SPI.SR) & SPI.SR_BITS.TFE):
            if time.monotonic() > deadline:
                raise TimeoutError("TX FIFO drain timeout")
            time.sleep(0.0001)

    def drain_rx_fifo(self):
        """Read and discard all data in the RX FIFO."""
        while self._read(SPI.SR) & SPI.SR_BITS.RFNE:
            self._read(SPI.DR0)

    def get_version(self) -> int:
        """Read the SSI component version ID."""
        return self._read(SPI.SSI_VERSION_ID)

    def configure_spi_mode0_8bit(self, tmod: int = 0):
        """Configure for standard SPI mode 0, 8-bit frames.

        Args:
            tmod: Transfer mode (0=TX&RX, 1=TX-only, 2=RX-only, 3=EEPROM-read)
        """
        self.disable()
        # DFS=7 (8-bit), FRF=0 (Motorola SPI), SCPH=0, SCPOL=0, TMOD=tmod
        ctrlr0 = (SPI.CTRLR0_BITS.DFS_8BIT |
                   (SPI.CTRLR0_BITS.FRF_MOTOROLA << SPI.CTRLR0_BITS.FRF_SHIFT) |
                   (tmod << SPI.CTRLR0_BITS.TMOD_SHIFT))
        self._write(SPI.CTRLR0, ctrlr0)

    def set_ndf(self, num_data_frames: int):
        """Set Number of Data Frames for RX-only and EEPROM-read modes."""
        self._write(SPI.CTRLR1, num_data_frames - 1)

    def set_baud_rate(self, divisor: int = 8):
        """Set the SPI clock baud rate divisor.

        SPI clock = ssi_clk / divisor. Must be even, minimum 2.
        Driver source uses BAUDR=8 for Goya.
        """
        self._write(SPI.BAUDR, divisor)

    def set_slave_select(self, mask: int = 1):
        """Enable slave select lines. Bit 0 = CS0."""
        self._write(SPI.SER, mask)

    def setup_for_tx_rx(self):
        """Full setup for bidirectional SPI transactions."""
        self.disable()
        self.configure_spi_mode0_8bit(tmod=SPI.CTRLR0_BITS.TMOD_TX_RX)
        self.set_baud_rate(8)
        self.set_slave_select(1)
        self.drain_rx_fifo()

    def setup_for_eeprom_read(self, num_data_bytes: int):
        """Full setup for EEPROM-read mode (TX command+addr, then RX data)."""
        self.disable()
        self.configure_spi_mode0_8bit(tmod=SPI.CTRLR0_BITS.TMOD_EEPROM)
        self.set_ndf(num_data_bytes)
        self.set_baud_rate(8)
        self.set_slave_select(1)
        self.drain_rx_fifo()

    def setup_for_tx_only(self):
        """Full setup for TX-only mode (write commands, no RX)."""
        self.disable()
        self.configure_spi_mode0_8bit(tmod=SPI.CTRLR0_BITS.TMOD_TX)
        self.set_baud_rate(8)
        self.set_slave_select(1)

    def transact_tx_rx(self, tx_bytes: list[int]) -> list[int]:
        """Send bytes and receive the same number of bytes back.

        In TX&RX mode, each byte transmitted produces one byte received.
        For SPI NOR commands like RDID, you send the command byte(s) then
        dummy bytes (0x00) to clock out the response.
        """
        self.setup_for_tx_rx()
        self.enable()

        # Write all TX bytes
        for b in tx_bytes:
            # Wait for TX FIFO space
            deadline = time.monotonic() + SPI_BUSY_TIMEOUT_S
            while not (self._read(SPI.SR) & SPI.SR_BITS.TFNF):
                if time.monotonic() > deadline:
                    raise TimeoutError("TX FIFO full timeout")
                time.sleep(0.0001)
            self._write(SPI.DR0, b & 0xFF)

        # Wait for transfer to complete
        self.wait_tx_empty()
        self.wait_not_busy()

        # Read RX FIFO
        rx = []
        while self._read(SPI.SR) & SPI.SR_BITS.RFNE:
            rx.append(self._read(SPI.DR0) & 0xFF)

        self.disable()
        return rx

    def eeprom_read(self, cmd_bytes: list[int], num_data: int) -> list[int]:
        """EEPROM-read transaction: TX command/address, then RX data.

        The DW_apb_ssi handles CS assertion across the entire transaction.
        CTRLR1 = num_data - 1.
        """
        self.setup_for_eeprom_read(num_data)
        self.enable()

        # Write command + address bytes
        for b in cmd_bytes:
            deadline = time.monotonic() + SPI_BUSY_TIMEOUT_S
            while not (self._read(SPI.SR) & SPI.SR_BITS.TFNF):
                if time.monotonic() > deadline:
                    raise TimeoutError("TX FIFO full timeout")
                time.sleep(0.0001)
            self._write(SPI.DR0, b & 0xFF)

        # Wait for transfer complete
        self.wait_tx_empty()
        self.wait_not_busy()

        # Read response data
        rx = []
        while self._read(SPI.SR) & SPI.SR_BITS.RFNE:
            rx.append(self._read(SPI.DR0) & 0xFF)

        self.disable()
        return rx

    def tx_only(self, tx_bytes: list[int]):
        """TX-only transaction (no received data). Used for WREN, erase, etc."""
        self.setup_for_tx_only()
        self.enable()

        for b in tx_bytes:
            deadline = time.monotonic() + SPI_BUSY_TIMEOUT_S
            while not (self._read(SPI.SR) & SPI.SR_BITS.TFNF):
                if time.monotonic() > deadline:
                    raise TimeoutError("TX FIFO full timeout")
                time.sleep(0.0001)
            self._write(SPI.DR0, b & 0xFF)

        self.wait_tx_empty()
        self.wait_not_busy()
        self.disable()


# --- SPI Flash Operations ---

class SPIFlash:
    """High-level SPI NOR flash operations via DW_apb_ssi."""

    def __init__(self, ssi: DWapbSSI):
        self.ssi = ssi

    def read_jedec_id(self) -> tuple[int, int, int]:
        """Read JEDEC ID (manufacturer, type, capacity)."""
        # RDID: send 0x9F, then clock out 3 bytes
        rx = self.ssi.transact_tx_rx([SPI_CMD_RDID, 0x00, 0x00, 0x00])
        # First byte is the response to the command byte (garbage), next 3 are the ID
        if len(rx) >= 4:
            return rx[1], rx[2], rx[3]
        raise RuntimeError(f"RDID returned only {len(rx)} bytes: {rx}")

    def read_status_register(self) -> int:
        """Read flash status register (RDSR)."""
        rx = self.ssi.transact_tx_rx([SPI_CMD_RDSR, 0x00])
        if len(rx) >= 2:
            return rx[1]
        raise RuntimeError(f"RDSR returned only {len(rx)} bytes")

    def wait_wip_clear(self, timeout: float = FLASH_WIP_TIMEOUT_S):
        """Poll flash status register until Write-In-Progress clears."""
        deadline = time.monotonic() + timeout
        while True:
            sr = self.read_status_register()
            if not (sr & SPI_SR_WIP):
                return
            if time.monotonic() > deadline:
                raise TimeoutError(f"Flash WIP timeout ({timeout}s)")
            time.sleep(0.001)

    def write_enable(self):
        """Send Write Enable (WREN) command."""
        self.ssi.tx_only([SPI_CMD_WREN])
        # Verify WEL bit is set
        sr = self.read_status_register()
        if not (sr & SPI_SR_WEL):
            raise RuntimeError(f"Write Enable failed, status register: 0x{sr:02X}")

    def read_data(self, address: int, length: int) -> bytes:
        """Read data from flash starting at address.

        Uses EEPROM-read mode for efficient bulk reads.
        Reads in chunks to avoid FIFO overflow.
        """
        CHUNK_SIZE = 32  # Conservative — DW_apb_ssi FIFO is typically 32-256 entries
        result = bytearray()

        remaining = length
        addr = address
        while remaining > 0:
            chunk = min(remaining, CHUNK_SIZE)
            cmd = [SPI_CMD_READ,
                   (addr >> 16) & 0xFF,
                   (addr >> 8) & 0xFF,
                   addr & 0xFF]
            data = self.ssi.eeprom_read(cmd, chunk)
            result.extend(data[:chunk])
            addr += chunk
            remaining -= chunk

        return bytes(result)

    def erase_sector_4k(self, address: int):
        """Erase a 4KB sector containing the given address."""
        self.write_enable()
        self.ssi.tx_only([
            SPI_CMD_SE_4K,
            (address >> 16) & 0xFF,
            (address >> 8) & 0xFF,
            address & 0xFF,
        ])
        self.wait_wip_clear()

    def erase_block_64k(self, address: int):
        """Erase a 64KB block containing the given address."""
        self.write_enable()
        self.ssi.tx_only([
            SPI_CMD_BE_64K,
            (address >> 16) & 0xFF,
            (address >> 8) & 0xFF,
            address & 0xFF,
        ])
        self.wait_wip_clear(timeout=10.0)

    def chip_erase(self):
        """Erase the entire flash chip."""
        self.write_enable()
        self.ssi.tx_only([SPI_CMD_CE])
        self.wait_wip_clear(timeout=FLASH_CHIP_ERASE_TIMEOUT_S)

    def page_program(self, address: int, data: bytes):
        """Program up to 256 bytes starting at address.

        Data must not cross a page boundary (256-byte aligned).
        """
        if len(data) > PAGE_SIZE:
            raise ValueError(f"Page program max {PAGE_SIZE} bytes, got {len(data)}")
        if len(data) == 0:
            return

        self.write_enable()
        cmd = [SPI_CMD_PP,
               (address >> 16) & 0xFF,
               (address >> 8) & 0xFF,
               address & 0xFF]
        cmd.extend(data)
        self.ssi.tx_only(cmd)
        self.wait_wip_clear()

    def program(self, address: int, data: bytes, verify: bool = True,
                progress_cb=None) -> int:
        """Program arbitrary-length data, handling page boundaries.

        Returns number of bytes written.
        """
        total = len(data)
        written = 0
        errors = 0

        while written < total:
            # Calculate page-aligned chunk
            page_offset = (address + written) % PAGE_SIZE
            chunk_size = min(PAGE_SIZE - page_offset, total - written)
            chunk = data[written:written + chunk_size]
            addr = address + written

            self.page_program(addr, chunk)

            if verify:
                readback = self.read_data(addr, chunk_size)
                if readback != chunk:
                    errors += 1
                    # Find first mismatch
                    for i in range(chunk_size):
                        if i < len(readback) and readback[i] != chunk[i]:
                            print(f"  VERIFY FAIL at 0x{addr + i:06X}: "
                                  f"wrote 0x{chunk[i]:02X}, read 0x{readback[i]:02X}")
                            break

            written += chunk_size
            if progress_cb:
                progress_cb(written, total)

        if errors:
            print(f"  WARNING: {errors} page verification failures!")
        return written

    def erase_range(self, address: int, length: int, progress_cb=None):
        """Erase flash covering [address, address+length).

        Uses 64KB blocks where possible, 4KB sectors for edges.
        """
        end = address + length
        pos = address
        total = length

        while pos < end:
            remaining = end - pos
            if pos % 0x10000 == 0 and remaining >= 0x10000:
                # 64KB aligned and enough space — use block erase
                self.erase_block_64k(pos)
                pos += 0x10000
            else:
                # Use 4KB sector erase
                self.erase_sector_4k(pos)
                pos += 0x1000

            if progress_cb:
                progress_cb(pos - address, total)


# --- CLI Subcommands ---

def print_header(title: str):
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}")


def progress_bar(current: int, total: int, width: int = 40):
    """Print a progress bar."""
    pct = current / total if total > 0 else 1.0
    filled = int(width * pct)
    bar = "#" * filled + "-" * (width - filled)
    print(f"\r  [{bar}] {pct*100:5.1f}% ({current}/{total})", end="", flush=True)
    if current >= total:
        print()


def cmd_diag(args):
    """Run read-only diagnostics."""
    with GoyaBAR0(args.device, writable=False) as bar:
        print_header(f"Goya Diagnostics — {args.device}")

        boot_status = bar.read_cfg(PSOC.CPU_BOOT_STATUS)
        boot_err0 = bar.read_cfg(PSOC.CPU_BOOT_ERR0)
        dev_sts0 = bar.read_cfg(PSOC.CPU_BOOT_DEV_STS0)

        try:
            status_name = BootStatus(boot_status).name
        except ValueError:
            status_name = "UNKNOWN"

        print(f"  Boot Status:     0x{boot_status:08X} = {status_name}")
        print(f"                   {BootStatus.describe(boot_status)}")
        print(f"  Boot Error0:     0x{boot_err0:08X}")
        for e in decode_boot_errors(boot_err0):
            print(f"                     {e}")
        print(f"  Device Status0:  0x{dev_sts0:08X}")
        for f in decode_device_status(dev_sts0):
            print(f"                     {f}")

        spi_ver = bar.read_cfg(SPI.SSI_VERSION_ID)
        print(f"\n  SPI Version ID:  0x{spi_ver:08X}")
        if spi_ver == 0 or spi_ver == 0xFFFFFFFF:
            print("  WARNING: SPI controller may be clock-gated")

        sr = bar.read_cfg(SPI.SR)
        print(f"  SPI Status:      0x{sr:08X}", end="")
        flags = []
        if sr & SPI.SR_BITS.BUSY: flags.append("BUSY")
        if sr & SPI.SR_BITS.TFE:  flags.append("TFE")
        if sr & SPI.SR_BITS.RFNE: flags.append("RFNE")
        print(f" [{' '.join(flags)}]" if flags else "")

        boot_fsm = bar.read_cfg(PSOC.BOOT_SEQ_FSM)
        spi_img = bar.read_cfg(PSOC.SPI_IMG_STS)
        print(f"  Boot Seq FSM:    0x{boot_fsm:08X}")
        print(f"  SPI Image Sts:   0x{spi_img:08X}")


def cmd_flash_id(args):
    """Read and decode SPI flash JEDEC ID."""
    with GoyaBAR0(args.device, writable=True) as bar:
        ssi = DWapbSSI(bar)

        # Check SPI controller is accessible
        ver = ssi.get_version()
        print(f"SPI Controller Version: 0x{ver:08X}")
        if ver == 0 or ver == 0xFFFFFFFF:
            print("ERROR: SPI controller appears inaccessible (clock-gated?)")
            print("Try toggling SPI_MEM_EN at BAR0 offset 0xCC4B040")
            return

        flash = SPIFlash(ssi)
        mfr, dev_type, capacity = flash.read_jedec_id()

        print(f"\nJEDEC ID: {mfr:02X} {dev_type:02X} {capacity:02X}")
        print(f"  Manufacturer:  0x{mfr:02X} = {JEDEC_MANUFACTURERS.get(mfr, 'Unknown')}")
        print(f"  Device Type:   0x{dev_type:02X}")
        print(f"  Capacity:      0x{capacity:02X} = {JEDEC_CAPACITIES.get(capacity, 'Unknown')}")

        if mfr == 0xFF and dev_type == 0xFF and capacity == 0xFF:
            print("\n  WARNING: All 0xFF — no flash chip detected or CS not connected")
        elif mfr == 0x00 and dev_type == 0x00 and capacity == 0x00:
            print("\n  WARNING: All 0x00 — SPI controller may not be operating")


def cmd_read(args):
    """Read flash contents to file."""
    with GoyaBAR0(args.device, writable=True) as bar:
        ssi = DWapbSSI(bar)
        flash = SPIFlash(ssi)

        address = args.offset
        length = args.length
        output = args.output

        print(f"Reading {length} bytes from flash offset 0x{address:06X}...")

        data = flash.read_data(address, length)

        with open(output, "wb") as f:
            f.write(data)

        print(f"Wrote {len(data)} bytes to {output}")

        # Quick analysis
        all_ff = all(b == 0xFF for b in data)
        all_00 = all(b == 0x00 for b in data)
        if all_ff:
            print("Content: all 0xFF (erased/empty flash)")
        elif all_00:
            print("Content: all 0x00")
        else:
            non_ff = sum(1 for b in data if b != 0xFF)
            print(f"Content: {non_ff}/{len(data)} non-0xFF bytes ({non_ff*100/len(data):.1f}% used)")


def cmd_erase(args):
    """Erase flash sectors."""
    if args.dry_run:
        print("[DRY RUN] Would erase:")
        if args.chip:
            print("  Entire flash chip")
        else:
            print(f"  {args.length} bytes starting at 0x{args.offset:06X}")
        return

    if args.chip:
        msg = "ERASE ENTIRE FLASH CHIP"
    else:
        msg = f"erase {args.length} bytes at offset 0x{args.offset:06X}"

    print(f"About to {msg}.")
    confirm = input("Type 'YES' to confirm: ")
    if confirm != "YES":
        print("Aborted.")
        return

    with GoyaBAR0(args.device, writable=True) as bar:
        ssi = DWapbSSI(bar)
        flash = SPIFlash(ssi)

        if args.chip:
            print("Erasing entire chip (this may take several minutes)...")
            flash.chip_erase()
            print("Chip erase complete.")
        else:
            print(f"Erasing {args.length} bytes at 0x{args.offset:06X}...")
            flash.erase_range(args.offset, args.length, progress_cb=progress_bar)
            print("Erase complete.")


def cmd_write(args):
    """Program firmware file into flash."""
    firmware_path = args.firmware
    if not os.path.exists(firmware_path):
        print(f"ERROR: Firmware file not found: {firmware_path}")
        sys.exit(1)

    with open(firmware_path, "rb") as f:
        firmware_data = f.read()

    fw_size = len(firmware_data)
    address = args.offset

    print(f"Firmware: {firmware_path}")
    print(f"Size:     {fw_size} bytes ({fw_size / 1024:.1f} KB)")
    print(f"Address:  0x{address:06X}")

    if args.dry_run:
        # Calculate erase size (round up to 4KB sectors)
        erase_size = ((fw_size + 0xFFF) // 0x1000) * 0x1000
        print(f"\n[DRY RUN] Would:")
        print(f"  1. Erase {erase_size} bytes at 0x{address:06X}")
        print(f"  2. Program {fw_size} bytes")
        print(f"  3. Verify read-back")
        return

    print(f"\nThis will ERASE and PROGRAM flash at 0x{address:06X}-0x{address + fw_size - 1:06X}")
    confirm = input("Type 'YES' to confirm: ")
    if confirm != "YES":
        print("Aborted.")
        return

    with GoyaBAR0(args.device, writable=True) as bar:
        ssi = DWapbSSI(bar)
        flash = SPIFlash(ssi)

        # Step 1: Backup existing contents
        if not args.skip_backup:
            print("\nStep 1: Backing up existing flash contents...")
            backup_path = firmware_path + ".flash_backup"
            existing = flash.read_data(address, fw_size)
            with open(backup_path, "wb") as f:
                f.write(existing)
            print(f"  Backup saved to {backup_path}")
        else:
            print("\nStep 1: Backup skipped (--skip-backup)")

        # Step 2: Erase
        erase_size = ((fw_size + 0xFFF) // 0x1000) * 0x1000
        print(f"\nStep 2: Erasing {erase_size} bytes...")
        flash.erase_range(address, erase_size, progress_cb=progress_bar)

        # Step 3: Program
        print(f"\nStep 3: Programming {fw_size} bytes...")
        written = flash.program(address, firmware_data, verify=True,
                                progress_cb=progress_bar)
        print(f"  Programmed {written} bytes")

        # Step 4: Final verification
        print(f"\nStep 4: Full verification...")
        readback = flash.read_data(address, fw_size)
        if readback == firmware_data:
            print("  VERIFIED OK — flash contents match firmware file")
        else:
            mismatches = sum(1 for a, b in zip(readback, firmware_data) if a != b)
            print(f"  VERIFICATION FAILED — {mismatches} byte mismatches!")
            sys.exit(1)

    print("\nFlash programming complete.")
    print("Reload the habanalabs driver to test:")
    print("  sudo rmmod habanalabs && sudo modprobe habanalabs")
    print("  dmesg | grep habanalabs")


def cmd_verify(args):
    """Verify flash contents against file."""
    firmware_path = args.firmware
    if not os.path.exists(firmware_path):
        print(f"ERROR: Firmware file not found: {firmware_path}")
        sys.exit(1)

    with open(firmware_path, "rb") as f:
        firmware_data = f.read()

    address = args.offset
    fw_size = len(firmware_data)

    print(f"Verifying {fw_size} bytes at flash offset 0x{address:06X}...")

    with GoyaBAR0(args.device, writable=True) as bar:
        ssi = DWapbSSI(bar)
        flash = SPIFlash(ssi)

        readback = flash.read_data(address, fw_size)

    if readback == firmware_data:
        print(f"VERIFIED OK — all {fw_size} bytes match")
    else:
        mismatches = 0
        first_mismatch = None
        for i in range(min(len(readback), fw_size)):
            if readback[i] != firmware_data[i]:
                mismatches += 1
                if first_mismatch is None:
                    first_mismatch = i
        if len(readback) != fw_size:
            print(f"  Length mismatch: read {len(readback)}, expected {fw_size}")

        print(f"VERIFICATION FAILED — {mismatches} mismatches")
        if first_mismatch is not None:
            addr = address + first_mismatch
            print(f"  First mismatch at 0x{addr:06X}: "
                  f"flash=0x{readback[first_mismatch]:02X}, "
                  f"file=0x{firmware_data[first_mismatch]:02X}")
        sys.exit(1)


# --- Main ---

def main():
    parser = argparse.ArgumentParser(
        description="Goya HL-1000 SPI Flash Programmer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  sudo python3 goya_spi_flash.py diag
  sudo python3 goya_spi_flash.py flash-id
  sudo python3 goya_spi_flash.py read -o backup.bin --length 0x100000
  sudo python3 goya_spi_flash.py write --firmware goya-boot-fit.itb
  sudo python3 goya_spi_flash.py write --firmware goya-boot-fit.itb --dry-run
  sudo python3 goya_spi_flash.py verify --firmware goya-boot-fit.itb

Safety: Use --dry-run for write/erase. Always backup first.
        """,
    )
    parser.add_argument(
        "-d", "--device",
        help="PCI BDF address (e.g. 0000:03:00.0). Auto-detected if omitted.",
    )

    subparsers = parser.add_subparsers(dest="command", help="Sub-command")

    # diag
    subparsers.add_parser("diag", help="Read-only diagnostics")

    # flash-id
    subparsers.add_parser("flash-id", help="Read SPI flash JEDEC ID")

    # read
    p_read = subparsers.add_parser("read", help="Read flash contents to file")
    p_read.add_argument("-o", "--output", required=True, help="Output file path")
    p_read.add_argument("--offset", type=lambda x: int(x, 0), default=0,
                        help="Flash start address (default: 0)")
    p_read.add_argument("--length", type=lambda x: int(x, 0), default=0x1000,
                        help="Number of bytes to read (default: 4096)")

    # erase
    p_erase = subparsers.add_parser("erase", help="Erase flash sectors")
    p_erase.add_argument("--offset", type=lambda x: int(x, 0), default=0,
                         help="Start address for erase")
    p_erase.add_argument("--length", type=lambda x: int(x, 0), default=0x1000,
                         help="Number of bytes to erase")
    p_erase.add_argument("--chip", action="store_true",
                         help="Erase entire chip")
    p_erase.add_argument("--dry-run", action="store_true",
                         help="Show what would be done without doing it")

    # write
    p_write = subparsers.add_parser("write", help="Program firmware into flash")
    p_write.add_argument("--firmware", required=True,
                         help="Path to firmware file (e.g. goya-boot-fit.itb)")
    p_write.add_argument("--offset", type=lambda x: int(x, 0), default=0,
                         help="Flash start address (default: 0)")
    p_write.add_argument("--dry-run", action="store_true",
                         help="Show what would be done without doing it")
    p_write.add_argument("--skip-backup", action="store_true",
                         help="Skip backing up existing flash contents")

    # verify
    p_verify = subparsers.add_parser("verify", help="Verify flash against file")
    p_verify.add_argument("--firmware", required=True,
                          help="Path to firmware file to compare against")
    p_verify.add_argument("--offset", type=lambda x: int(x, 0), default=0,
                          help="Flash start address (default: 0)")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    if os.geteuid() != 0:
        print("ERROR: This tool requires root for BAR0 mmap access.")
        print("Run with: sudo python3 goya_spi_flash.py ...")
        sys.exit(1)

    # Auto-detect device if not specified
    if not args.device:
        devices = find_goya_devices()
        if not devices:
            print("No Goya devices found (vendor 1DA3).")
            print("Check: lspci -d 1da3:")
            sys.exit(1)
        if len(devices) > 1:
            print(f"Multiple Goya devices: {', '.join(devices)}")
            print("Use --device to select one.")
        args.device = devices[0]
        print(f"Using device: {args.device}")

    dispatch = {
        "diag": cmd_diag,
        "flash-id": cmd_flash_id,
        "read": cmd_read,
        "erase": cmd_erase,
        "write": cmd_write,
        "verify": cmd_verify,
    }
    dispatch[args.command](args)


if __name__ == "__main__":
    main()
