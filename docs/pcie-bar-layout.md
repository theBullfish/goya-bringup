# Goya HL-1000 PCIe BAR Layout

## PCI Identity

| Field | Value |
|-------|-------|
| Vendor ID | `0x1DA3` (Habana Labs) |
| Device ID | `0x0001` (Goya) |
| Class | Processing accelerator (1200) |

## BARs

| BAR | ID | Size | Purpose |
|-----|----|------|---------|
| BAR0 | 0 | 256 MB | SRAM + CFG register space |
| BAR2 | 2 | 4 KB | MSI-X |
| BAR4 | 4 | Variable | DDR (device memory) |

## BAR0 Memory Map (256 MB)

BAR0 provides a window into the device's SRAM and configuration register space:

```
BAR0 Offset    Physical Address      Size        Contents
─────────────────────────────────────────────────────────────
0x00000000     0x7FF0000000          50.625 MB   SRAM
0x032A0000     —                     ~150 MB     (gap / reserved)
0x0C000000     0x7FFC000000          32 MB       CFG registers
0x0E000000     0x7FFE000000          32 MB       DBG registers
─────────────────────────────────────────────────────────────
Total: 256 MB
```

### SRAM Region (BAR0 + 0x00000000)

50.625 MB of on-chip SRAM. Used for:
- Firmware image staging (boot-fit.itb written here by host driver)
- DMA command buffers
- TPC/MME kernel scratchpad

Key offsets within SRAM:
| SRAM Offset | Purpose |
|-------------|---------|
| 0x200000 | `BOOT_FIT_SRAM_OFFSET` — boot-fit.itb landing zone |
| 0x8040000 | `CPU_BOOT_ADDR` — ARC CPU execution start |

### CFG Region (BAR0 + 0x0C000000)

32 MB of memory-mapped configuration registers. All hardware blocks are accessible:

| BAR0 Offset | CFG Offset | Block |
|------------|-----------|-------|
| 0x0C000000+ | 0x000000+ | DMA engines (5 channels) |
| 0x0C400000+ | 0x400000+ | TPC engines (8 cores) |
| 0x0C800000+ | 0x800000+ | MME engine |
| 0x0CC00000+ | 0xC00000+ | PSOC (SPI, GPIO, PLL, boot) |
| 0x0CC43000 | 0xC43000 | PSOC SPI controller |
| 0x0CC4B000 | 0xC4B000 | PSOC global config |

## BAR4 — DDR

Provides access to device DDR memory. Used by the driver to:
- Load the Linux FIT image (goya-fit.itb) at DDR + 0x800000
- Access device memory for tensor operations

The DDR BAR size depends on the DRAM configuration (typically 8-16 GB on production cards).

## Accessing BARs from Linux

### Check BAR sizes
```bash
lspci -vvs 03:00.0 | grep "Region"
# Region 0: Memory at 7800000000 (64-bit, prefetchable) [size=256M]
# Region 2: Memory at 7810000000 (64-bit, prefetchable) [size=4K]
# Region 4: Memory at 7810001000 (64-bit, prefetchable) [size=...]
```

### Memory-map BAR0 (Python)
```python
import mmap, os, struct

BAR0_SIZE = 0x10000000  # 256 MB

fd = os.open("/sys/bus/pci/devices/0000:03:00.0/resource0",
             os.O_RDONLY | os.O_SYNC)
mm = mmap.mmap(fd, BAR0_SIZE, mmap.MAP_SHARED, mmap.PROT_READ)

# Read a CFG register (add 0xC000000 offset)
def read_cfg(offset):
    return struct.unpack_from("<I", mm, 0xC000000 + offset)[0]

# Read boot status
status = read_cfg(0xC4B300)
print(f"Boot status: {status}")
```

### Memory-map BAR0 (C)
```c
#include <fcntl.h>
#include <sys/mman.h>

#define BAR0_SIZE  0x10000000
#define CFG_OFFSET 0x0C000000

int fd = open("/sys/bus/pci/devices/0000:03:00.0/resource0", O_RDONLY | O_SYNC);
void *bar0 = mmap(NULL, BAR0_SIZE, PROT_READ, MAP_SHARED, fd, 0);

volatile uint32_t *cfg = (uint32_t *)((char *)bar0 + CFG_OFFSET);
uint32_t boot_status = cfg[0xC4B300 / 4];  // WARM_REBOOT register
```

## IOMMU Considerations

If the system has IOMMU enabled, direct mmap of BAR resources may fail. Options:
1. Boot with `iommu=off` kernel parameter
2. Use `vfio-pci` driver for managed IOMMU passthrough
3. Unbind the habanalabs driver first: `echo 0000:03:00.0 > /sys/bus/pci/drivers/habanalabs/unbind`

## Device Enable

The PCI device may be disabled after boot. Check and enable:
```bash
cat /sys/bus/pci/devices/0000:03:00.0/enable
# 0 = disabled, 1 = enabled

echo 1 | sudo tee /sys/bus/pci/devices/0000:03:00.0/enable
```
