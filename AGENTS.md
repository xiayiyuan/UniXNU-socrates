# Device agent guide — socrates

This repository owns the board DTS, peripheral wiring, component selection,
firmware inputs, partition layout and packaging for the Redmi K60 Pro
(`socrates`, SM8550).

## Read first

| Task | Required reading |
| --- | --- |
| Every change | [Porting](https://unixnu.com/porting/), [device repository](https://unixnu.com/porting/device-repository), [component catalog](https://unixnu.com/reference/components) |
| Hardware | [Device tree](https://unixnu.com/porting/device-tree), [matching](https://unixnu.com/drivers/device-tree-matching), `UniXNU-sm8550-common` README, `soc.toml`, `dts/sm8550.dtsi` |
| Kernel | [Source and patches](https://unixnu.com/xnu/source-and-patches), [boot arguments](https://unixnu.com/xnu/boot-arguments) |
| Storage | [UFS guide](https://unixnu.com/porting/ufs) |
| Images | [Prelink](https://unixnu.com/concepts/prelink), [payload](https://unixnu.com/concepts/payload), [UEFI firmware](https://unixnu.com/porting/uefi-firmware) |
| Records | [Porting records](https://unixnu.com/porting/records) |

`refs/UniXNU-fuxi` (Xiaomi 13, same SM8550, verified on hardware) is the primary
reference implementation. Read it before writing new board code: most of
`package/`, `scripts/` and `patches/` has a fuxi twin.

## Rules specific to this port

1. **Never port a fuxi board-specific value without re-deriving it.** The DRAM
   window, the panel timing, the touch controller, the codec and the charger are
   all fuxi-specific. SoC-level values (GIC, UFS windows, CPU affinities, DPU and
   GPU register blocks) do transfer.
2. **Evidence before code.** `scripts/collect-evidence.ps1` is read-only; run it
   and commit the JSON/Markdown summaries under `evidence/` before changing a
   `REQUIRED_` value. Never invent a register address, an I2C address or an LBA.
3. **The flash vendor gates the bootloader route.** Kioxia/Toshiba UFS bricks on
   the 9008 engineering-ABL path. If the capture reports one, the port stops and
   the user is told, in those words.
4. **`example = true` until every `REQUIRED_` is replaced.** A build with
   placeholders must fail loudly rather than produce an image that resets the
   phone silently.
5. **Phase order is a safety property, not a preference.** No GPU, no touch, no
   radio until the panel path is interactive. A failure in the display stage must
   not be masked by a GPU or input failure.
6. **Update `porting.toml` with the code change.** Each area's `findings` gets
   the observation, the cause and the resulting decision, or the record is stale.

## Build

```sh
scripts/package.sh --check --os ios-27.0.1-24A446-v57ap
scripts/package.sh --os ios-27.0.1-24A446-v57ap --uefi ../uefi-socrates
```

`scripts/package.sh` is identical in every device repository; a board change goes
into `board.toml`, never into that file.

The firmware checkout (`uefi-socrates`) is a separate repository and is not
included here. `[payload.adt] unique_chip_id = required`: the identity seed is
supplied at build time and never stored.

## Reporting

Record commands, revisions, output paths, results and unresolved inputs. Report
firmware boot, storage, display, input and GPU results separately — a green bar
on the screen is not proof that XNU is running, and reaching the XNU console is
not proof that launchd started.