# Goya HL-1000 Register Map

## Register Access

All configuration registers are accessed via PCIe BAR0. BAR0 maps a 256MB region
covering both SRAM and CFG space:

```
BAR0 base (mmap offset 0x00000000) → SRAM at physical 0x7FF0000000
BAR0 + 0x0C000000                  → CFG  at physical 0x7FFC000000
```

To convert a CFG register offset to a BAR0 mmap offset, add `0xC000000`:
```
BAR0_offset = 0xC000000 + CFG_offset
```

From Python:
```python
import mmap, os, struct

fd = os.open("/sys/bus/pci/devices/0000:03:00.0/resource0", os.O_RDONLY | os.O_SYNC)
mm = mmap.mmap(fd, 0x10000000, mmap.MAP_SHARED, mmap.PROT_READ)

def read_cfg(cfg_offset):
    return struct.unpack_from("<I", mm, 0xC000000 + cfg_offset)[0]

boot_status = read_cfg(0xC4B300)  # WARM_REBOOT register
```

## PSOC SPI Controller (DW_apb_ssi)

Synopsys DesignWare DW_apb_ssi — drives the QSPI NOR flash on the PSOC.

| CFG Offset | BAR0 Offset | Name | R/W | Description |
|-----------|-------------|------|-----|-------------|
| 0xC43000 | 0xCC43000 | CTRLR0 | RW | Control register 0 (see below) |
| 0xC43004 | 0xCC43004 | CTRLR1 | RW | Number of data frames (NDF) for RX modes |
| 0xC43008 | 0xCC43008 | SSIENR | RW | SSI Enable: 0=disabled, 1=enabled |
| 0xC4300C | 0xCC4300C | MWCR | RW | Microwire control |
| 0xC43010 | 0xCC43010 | SER | RW | Slave Enable Register (bit per CS line) |
| 0xC43014 | 0xCC43014 | BAUDR | RW | Baud rate divisor (even, min 2) |
| 0xC43018 | 0xCC43018 | TXFTLR | RW | TX FIFO threshold |
| 0xC4301C | 0xCC4301C | RXFTLR | RW | RX FIFO threshold |
| 0xC43020 | 0xCC43020 | TXFLR | R | TX FIFO level (entries used) |
| 0xC43024 | 0xCC43024 | RXFLR | R | RX FIFO level (entries available) |
| 0xC43028 | 0xCC43028 | SR | R | Status register (see below) |
| 0xC4302C | 0xCC4302C | IMR | RW | Interrupt mask |
| 0xC43030 | 0xCC43030 | ISR | R | Interrupt status |
| 0xC43034 | 0xCC43034 | RISR | R | Raw interrupt status |
| 0xC43038 | 0xCC43038 | TXOICR | R | TX overflow interrupt clear (read to clear) |
| 0xC4303C | 0xCC4303C | RXOICR | R | RX overflow interrupt clear |
| 0xC43040 | 0xCC43040 | RXUICR | R | RX underflow interrupt clear |
| 0xC43044 | 0xCC43044 | MSTICR | R | Multi-master interrupt clear |
| 0xC43048 | 0xCC43048 | ICR | R | Combined interrupt clear |
| 0xC43058 | 0xCC43058 | IDR | R | Identification register |
| 0xC4305C | 0xCC4305C | SSI_VERSION_ID | R | Component version (e.g. 0x3430322A) |
| 0xC43060 | 0xCC43060 | DR0 | RW | Data register (TX/RX FIFO access) |
| 0xC430F0 | 0xCC430F0 | RX_SAMPLE_DLY | RW | RX sample delay |

### CTRLR0 Bit Fields

| Bits | Field | Description |
|------|-------|-------------|
| [3:0] | DFS | Data Frame Size: 0x7 = 8-bit |
| [5:4] | FRF | Frame Format: 0 = Motorola SPI |
| [6] | SCPH | SPI Clock Phase |
| [7] | SCPOL | SPI Clock Polarity |
| [9:8] | TMOD | Transfer Mode |
| [10] | SLV_OE | Slave Output Enable |
| [11] | SRL | Shift Register Loop (test) |
| [15:12] | CFS | Control Frame Size |

**TMOD (Transfer Mode) values:**
| Value | Mode | Description |
|-------|------|-------------|
| 0b00 | TX & RX | Transmit and receive simultaneously |
| 0b01 | TX Only | Transmit only, RX data discarded |
| 0b10 | RX Only | Receive only (after dummy TX) |
| 0b11 | EEPROM Read | TX command+address, then receive data |

### SR (Status Register) Bit Fields

| Bit | Name | Description |
|-----|------|-------------|
| 0 | BUSY | Transfer in progress |
| 1 | TFNF | TX FIFO Not Full |
| 2 | TFE | TX FIFO Empty |
| 3 | RFNE | RX FIFO Not Empty |
| 4 | RFF | RX FIFO Full |
| 5 | TXE | Transmission Error |
| 6 | DCOL | Data Collision Error |

## PSOC Global Configuration

| CFG Offset | BAR0 Offset | Name | Description |
|-----------|-------------|------|-------------|
| 0xC4B000 | 0xCC4B000 | NON_RST_FLOPS_0 | Non-reset flip-flops |
| 0xC4B020 | 0xCC4B020 | PCI_FW_FSM | PCI firmware FSM state |
| 0xC4B024 | 0xCC4B024 | BOOT_SEQ_RE_START | Boot sequence restart |
| 0xC4B028 | 0xCC4B028 | BTM_FSM | Boot Table Machine FSM |
| 0xC4B034 | 0xCC4B034 | SW_BOOT_SEQ_FSM | Software boot sequence FSM |
| 0xC4B038 | 0xCC4B038 | BOOT_SEQ_TIMEOUT | Boot sequence timeout value |
| 0xC4B040 | 0xCC4B040 | SPI_MEM_EN | SPI memory-mapped access enable |
| 0xC4B050 | 0xCC4B050 | SPI_IMG_STS | SPI image status |
| 0xC4B054 | 0xCC4B054 | BOOT_SEQ_FSM | Boot sequence FSM state |
| 0xC4B100 | 0xCC4B100 | SCRATCHPAD_0 | General scratchpad |
| 0xC4B150 | 0xCC4B150 | SCRATCHPAD_20 | **CPU_BOOT_DEV_STS0** |
| 0xC4B160 | 0xCC4B160 | SCRATCHPAD_24 | **CPU_BOOT_ERR0** |
| 0xC4B300 | 0xCC4B300 | WARM_REBOOT | **CPU_BOOT_STATUS** |
| 0xC4B304 | 0xCC4B304 | UBOOT_MAGIC | U-Boot magic / KMD message |
| 0xC4B308 | 0xCC4B308 | SPL_SOURCE | SPL source selection |
| 0xC4B320 | 0xCC4B320 | APP_STATUS | Application status |
| 0xC4B340 | 0xCC4B340 | BTL_STS | Boot Table Loader status |
| 0xC4B430 | 0xCC4B430 | BOOT_STRAP_PINS | Boot strap pin values |
| 0xC4B480 | 0xCC4B480 | UNIT_RST_N | Unit reset control |
| 0xC4B490 | 0xCC4B490 | RST_SRC | Reset source |

## Boot Communication Registers

Used by the flexible FW loading protocol (when `FW_LD_COM_EN` is set):

| Register | Purpose |
|----------|---------|
| SCRATCHPAD_20 (0xC4B150) | Device status bits (see boot_status_codes.py) |
| SCRATCHPAD_24 (0xC4B160) | Error bits |
| WARM_REBOOT (0xC4B300) | Boot status enum value |
| UBOOT_MAGIC (0xC4B304) | KMD-to-FW message / U-Boot detection |

## Semaphore Registers

16 semaphore registers at 0xC4B200–0xC4B27C for mutual exclusion between host and FW.

## PAD Configuration

Large blocks of GPIO pad configuration registers:
- 1V8 pads: 0xC4B500–0xC4B610
- 3V3 pads: 0xC4B640–0xC4B66C
- PAD select: 0xC4B900–0xC4BA44
- PAD defaults: 0xC4B700–0xC4B844
