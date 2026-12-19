# socrates — verified board facts

Captured 2026-12-19 from the connected unit. Everything below is **measured**,
not inferred from another phone. Source is named for each row.

## Identity

| item | value | source |
| --- | --- | --- |
| codename / model | `socrates` / `22127RK46C` | `ro.product.device`, `ro.product.model` |
| SoC | `kalama`, soc_id 519 = SM8550 | `/sys/devices/soc0/{machine,family,soc_id}` |
| platform level | `MP` | `ro.boot.hwlevel` |
| build | `OS3.0.304.0.WMKCNXM`, Android 16, `BP2A.250605.031.A3`, `user` | `ro.build.fingerprint` |
| bootloader | **locked**, verified-boot `green`, `secureboot=1` | `ro.boot.flash.locked`, `ro.boot.verifiedbootstate`, `androidboot.secureboot` |
| adb | `ae93e0af`, uid 2000 shell, adbd **cannot** run as root (production build) | `adb devices`, `adb root` |

## Display — this changes the plan

| item | value | source |
| --- | --- | --- |
| panel | `qcom,mdss_dsi_m11_42_02_0a_dsc_cmd` | kernel `Command line:` |
| mode | **DSC compressed, command mode** | same |
| native resolution | 1440 × 3200 | `configs/display/sdm_display_resolution_extn.xml` |
| scaled resolution | 1080 × 2400 (density 405 vs 540) | `configs/display/displayconfig.xml` |
| panel ID | `oled_wp=01f4020909030105` | kernel cmdline |
| brightness mapping | 2 nits @ 0.00085 → 500 @ 0.4999 → 1000 @ 1.0, HBM above 0.4999 | displayconfig.xml |

**Consequence:** the panel is DSC-compressed command mode, the same class as
fuxi's, and it publishes a 1080×2400 scaling mode. Phase 3 can therefore run
1440p120 through DSC, and Phase 1 can start at 1080×2400 — pixel-identical to
fuxi's proven GOP path — instead of fighting 1440p bandwidth on day one.

## Input

| item | value | source |
| --- | --- | --- |
| touch | **Goodix**, driver `xiaomi_touch` + `goodix_core` | `modules.load.vendor_dlkm`, `irq/321-xiaomi_tpgoodix_ts` in bugreport |
| fingerprint | `goodix_fod` (under-display, FOD) | `board BoardConfig.mk` module list |
| touch IRQ | 321 (`xiaomi_tpgoodix_ts`) | bugreport process list |

Not fuxi's STM FingerTip FTS part. A Goodix protocol source is needed; several
exist in the UniXNU tree for other devices but none is pinned here yet.

## Audio, radios, storage

| item | value | source |
| --- | --- | --- |
| codec | `wcd939x` (+ `wcd939x_slave`, `wcd9xxx`) | `modules.load.vendor_dlkm` |
| speaker amps | `cs35l41` **and** `tas5805m` | same |
| Wi-Fi/BT | `qca_cld3_kiwi_v2`, `cnss2`, `cnss_utils`, `btpower` | same |
| Wi-Fi node | `wcn7850` compatible is plausible but **unconfirmed** | — |
| UFS controller | `1d84000.ufshc` (matches SM8550 SoC layer) | `ro.boot.bootdevice` |
| UFS PHY | `phy-qcom-ufs-qmp-v4*` (UFS 4.0) | modules |
| UFS LUNs | sdb = LUN1, sde = LUN4, sdf = LUN5 (multi-LUN, not a single disk) | AVC paths in bugreport |
| mtdoops backing | `/dev/block/sda16` | kernel cmdline |
| USB controller | `a600000.dwc3` | `androidboot.usbcontroller` |
| DMA32 | disabled (`disable_dma32=on`) | kernel cmdline |

## Partition geometry (from the LineageOS socrates/sm8550-common trees)

| partition | size |
| --- | --- |
| boot | 192 MiB |
| dtbo | 24 MiB |
| init_boot | 8 MiB |
| vendor_boot | 96 MiB |
| recovery | 100 MiB |
| super | 9663676416 B (9 GiB), dynamic groups |
| block size | 4096, flash block 262144 |
| DTB location | **inside boot.img** (`BOARD_INCLUDE_DTB_IN_BOOTIMG := true`), plus a separate dtbo |

## What the shell user cannot read

Verified denials (SELinux, `u:r:shell:s0`, no root path on a production build):

```
/sys/firmware/fdt             denied    (proc:file)
/proc/device-tree/model       denied
/proc/iomem                   denied    (proc_iomem)
/proc/partitions              denied
/proc/cmdline                 denied
/proc/bus/input/devices       denied
/sys/block/sda/device/vendor  denied    (sysfs_memory)
/sys/class/input/*/name       denied
/sys/class/backlight/*        denied
/dev/block/by-name/*          denied    (read; the directory listing works)
dmesg / /proc/kmsg            denied    (klogctl)
adb root                      refused   (production build)
```

Readable and captured: `getprop` (66 KB), `/sys/devices/soc0/*`,
`/proc/cpuinfo`, `/sys/class/power_supply/*/type`, `/dev/block/by-name` symlinks,
`/sys/class/thermal/*` names.

**Therefore the device tree and the memory map must come from an image, not from
the running phone:**

1. `boot.img` from the OS3.0.304.0.WMKCNXM factory package (`BOARD_INCLUDE_DTB_IN_BOOTIMG`),
   or
2. the vendor device-tree repository `android_kernel_xiaomi_sm8550-devicetrees`.

The `dmesg` ring buffer in the bugreport only reaches back ~28 minutes
(`log_buf_len=2M`), so the boot-time memory printout is gone.

## Open items this capture did not settle

- Physical DRAM banks and the reserved-memory list → needs the DTB from boot.img.
- Exact Goodix controller part and its bus address → needs the DTB or the vendor DT.
- Wi-Fi part number (`kiwi_v2` is a driver codename, not a chip name).
- UFS flash vendor (the brick gate) → `ro.boot.bootdevice` proves the controller,
  not the NAND vendor; the 澎湃工具箱 app or a DTB `ufs` node is needed.
- `[userdata]` LBA bounds → needs `/proc/partitions` or a GPT dump, both denied.