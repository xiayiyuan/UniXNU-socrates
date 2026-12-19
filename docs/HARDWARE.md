# socrates hardware reference

Every value here comes from a source that names itself. Nothing is inferred from
another phone. `[src: …]` marks where a value came from; all device-tree quotes
are from `LineageOS/android_kernel_xiaomi_sm8550-devicetrees` at `lineage-24.0`,
cached under `refs/socrates-dts/`.

## Board identity

```dts
model = "Qualcomm Technologies, Inc. 8550 socrates";
compatible = "xiaomi,socrates", "qcom,kalama", "qcom,sm8550";
qcom,msm-id = <519 0x10000>, <536 0x10000>, <519 0x20000>, <536 0x20000>,
              <600 0x20000>, <601 0x20000>, <604 0x20000>;
qcom,board-id = <0x10008 0>;
```

[src: `socrates-sm8550-overlay.dts`]

`519` = 0x207 is SM8550 and matches `/sys/devices/soc0/soc_id` on the running unit
[src: device]. The extra msm-id entries cover the SM8550 variants (536 = 0x218,
600/601/604) that share this board package.

## Touch — Goodix GT9916S

```dts
&qupv3_se4_spi {
    status = "ok";
    qcom,rt;
    goodix@0 {
        compatible = "goodix,gt9916S";
        reg = <0>;
        spi-max-frequency = <15000000>;
        interrupt-parent = <&tlmm>;
        interrupts = <25 IRQ_TYPE_LEVEL_LOW>;
        pinctrl-0 = <&mi_ts_active>;
        pinctrl-1 = <&ts_int_suspend &ts_reset_suspend>;
        avdd-supply  = <&L14B>;
        vdd-supply   = <&L12B>;
        goodix,irq-gpio   = <&tlmm 25 GPIO_TRANSITORY>;
        goodix,reset-gpio = <&tlmm 24 GPIO_ACTIVE_HIGH>;
        goodix,irq-flags  = <IRQ_TYPE_EDGE_FALLING>;
        goodix,panel-max-x = <14400>;
        goodix,panel-max-y = <32000>;
        goodix,panel-max-w = <255>;
        goodix,panel-max-p = <4096>;
        goodix,firmware-name = "goodix_firmware_m11.bin";
        goodix,config-name   = "goodix_cfg_group_m11.bin";
        goodix,support-thp-fw;
    };
};
```

[src: `socrates-sm8550.dtsi` lines 124–158]

Consequences for the port:

- The controller is **SPI on QUPv3 SE4**, not fuxi's FTS SPI part. `QcomGeniSpi`
  is already in the component catalog; the protocol layer is not.
- Report range is **14400 × 32000**, so the panel's raw coordinates are the
  native 1440p space, not the 1080p scaled space. Scale accordingly or the
  pointer lands in the wrong place at 1080×2400.
- `panel-max-p = 4096` means 10-finger tracking is advertised.
- The touch FOD (under-display fingerprint) is a separate node:
  `goodix,fingerprint`, IRQ `tlmm 40`, reset `tlmm 41`, `L9B` at 3.3 V
  [src: `socrates-sm8550.dtsi` lines 12–18].

## Panel

| property | value | source |
| --- | --- | --- |
| command-line select | `msm_drm.dsi_display0=qcom,mdss_dsi_m11_42_02_0a_dsc_cmd` | device kernel cmdline |
| panel id | `oled_wp=01f4020909030105` | device kernel cmdline |
| native | 1440 × 3200 | `sdm_display_resolution_extn.xml` |
| scaling mode | 1080 × 2400 (density 405 vs 540) | `displayconfig.xml` |
| compression | DSC, command mode | cmdline token `_dsc_cmd` |
| backlight | `panel0-backlight` | `/sys/class/backlight` (path visible, value denied) |
| brightness curve | 2 nits @0.00085, 500 @0.4999, 1000 @1.0, HBM > 0.4999 | `displayconfig.xml` |

## Audio

| part | role | source |
| --- | --- | --- |
| `wcd939x` (+ `_slave`, `wcd9xxx`) | primary codec | `modules.load.vendor_dlkm` |
| `cs35l41` ×2 | speaker amplifiers | `socrates-sm8550.dtsi` lines 197, 218 |
| `tas5805m` | alternate amp (module present) | `modules.load.vendor_dlkm` |

fuxi's `FuxiCs35l41` and `ShengAudio` work is directly relevant: same amplifier
family, same SoC audio topology.

## Storage

| item | value | source |
| --- | --- | --- |
| controller | `1d84000.ufshc` | `ro.boot.bootdevice` |
| PHY | `qcom,ufs-phy-qmp-v4-kalama`, reset `tlmm 210` | `xiaomi-sm8550-common.dtsi` |
| LUN layout | sda LUN0 (main + super + userdata), sdb LUN1, sde LUN4, sdf LUN5 | `/dev/block/by-name` + AVC paths |
| mtdoops storage | `/dev/block/sda16` | kernel cmdline |
| super | 9663676416 B, dynamic groups | `BoardConfigCommon.mk` |
| userdata | `/dev/block/sda32` | `/dev/block/by-name` |

## Reserved memory — the KALAMA platform table

From `kalama.dtsi` (lines ~330–540). These are **platform** values shared with
fuxi, and the Android kernel receives them from XBL. They are not yet the
socrates handoff map: the XNU window must still be derived from the DTB that
boot.img carries.

| region | range |
| --- | --- |
| `hyp_mem` (gunyah) | `0x80000000 + 0xa00000` |
| `cpusys_vm_mem` | `0x80a00000 + 0x400000` |
| `aop_cmd_db` | `0x81c60000 + 0x20000` |
| `aop_config_merged` | `0x81c80000 + 0x74000` |
| `chipinfo` | `0x81cf4000 + 0x1000` |
| `smem` | `0x81d00000 + 0x200000` |
| `adsp_mhi` | `0x81f00000 + 0x20000` |
| `global_sync` | `0x82600000 + 0x100000` |
| `tz_stat` | `0x82700000 + 0x100000` |
| `mpss` | `0x8a800000 + 0x10800000` |
| `q6_mpss_dtb` | `0x9b000000 + 0x80000` |
| `ipa_fw` / `ipa_gsi` | `0x9b080000 + 0x10000` / `0x9b090000 + 0xa000` |
| `gpu_micro_code` | `0x9b09a000 + 0x2000` |
| `spss_region` | `0x9b100000 + 0x180000` |
| `spu_tz_shared` / `spu_modem_shared` | `0x9b280000 + 0x60000` / `0x9b2e0000 + 0x20000` |
| `camera` | `0x9b300000 + 0x800000` |
| `video` | `0x9bb00000 + 0x700000` |
| `cvp` | `0x9c200000 + 0x700000` |
| `cdsp` | `0x9c900000 + 0x2000000` |
| `q6_cdsp_dtb` / `q6_adsp_dtb` | `0x9e900000 + 0x80000` / `0x9e980000 + 0x80000` |
| `adspslpi` | `0x9ea00000 + 0x4680000` |
| `dump_display` | `0xa4a80000 + 0x800` |
| `mpss_dsm` | `0xd4d00000 + 0x3300000` |
| `xbl_sc` | `0xd8100000 + 0x40000` |
| `cpucp_fw` | `0xd8140000 + 0x1c0000` |
| `qtee` | `0xd8300000 + 0x500000` |
| `hwfence_shbuf` | `0xe6440000 + 0x2dd000` |

Also from the board tree: `mtdoops_pmsg@0xa7000000` (4 MiB, console 2 MiB +
pmsg 2 MiB) and `ramoops@0xa7000000` — the same addresses fuxi uses, which is
why the low-DRAM map is treated as platform-level.

**Not in the table and not in any source file:** the real DRAM bank list. The
kernel's `memory` node is the zero placeholder `reg = <0 0 0 0>`; XBL fills it at
boot. That is exactly why the XNU window needs the packed DTB.

## Camera / misc

| part | note |
| --- | --- |
| `wl2866d` | camera PMIC (module `wl2866d.ko`) |
| `cs35l41` I2C | amplifiers, see audio |
| `pm8550b_haptics` | haptics, enabled in `xiaomi-sm8550-common.dtsi` |
| `qcom,sn-nci` | NFC on `qupv3_se0_i2c` |
| `ir-spi-led` @ `qupv3_se9_spi` | IR blaster |
| `gpio_keys` vol_up | `pm8550_gpios 6`, active low |

## What still blocks the build

1. **DRAM banks + handoff window.** Needs the DTB packed into `boot.img`
   (`BOARD_INCLUDE_DTB_IN_BOOTIMG := true`). Then `scripts/make-dts.py`.
2. **GPT geometry** for `[userdata]` LBA bounds — the shell user is denied
   `/proc/partitions`, so this comes from the same image or from a recovery-run
   `sgdisk -p`.
3. **UFS flash vendor** — the brick gate for the 9008 route. Not in any device
   tree; read it with the 澎湃工具箱 app on the phone.
4. **Goodix protocol source** for `ShengHidInput` — the part is known
   (GT9916S), the UniXNU driver is not.
5. **Wi-Fi part number** — `kiwi_v2` is a driver codename. The DTB `wcn` node
   settles it.