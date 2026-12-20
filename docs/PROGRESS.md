# socrates bring-up progress

State as of 2026-12-20 16:15 (Asia/Shanghai).

## Where it stands

The build runs on a GitHub Actions macOS runner and gets all the way to the **XNU
kernel link**. Every configuration, patch and policy problem below is fixed. The
link itself still fails with six unresolved symbols that live in the fuxi board
package, which is the one remaining piece of work.

```
checkout ............ OK
tools (brew) ........ OK
OS profile .......... OK   (UniXNU/profiles/os symlink)
unixnu fetch ........ OK   (XNU + SM8550 SoC layer + submodules)
patch series ........ OK   95 framework + SM8550 + 13 device patches
preflight ........... OK   (root policies present)
component builds .... OK   (ShengUfs, VerifiedRoot, RamBlock, AppleKeyStoreState)
XNU compile ......... OK
XNU link ............ FAIL  6 symbols from the fuxi board probes
```

## The 13 iterations, in order

Each row is a real CI failure and what actually fixed it. The pattern matters:
most of these were configuration and packaging, not kernel code.

| # | symptom | root cause | fix |
| --- | --- | --- | --- |
| 1 | run "succeeded" in 7 min with 0 artifacts | `package.sh ... \| tail -200` made the exit code `tail`'s | `set -o pipefail` in both build steps |
| 2 | `Build inputs missing: tree/scripts/device:scripts/...` | `[kernel] archives` does not accept the `device:` prefix in this framework | dropped those two entries |
| 3 | `Root policy preflight failed: .../OS/verification.json` | device repo carried no `scripts/policies/` | copied the donor policy set from fuxi |
| 4 | same, now `trusted-key.bin` | the push script skipped **binary** files | push through the blob API with base64 |
| 5 | `patch does not apply: osfmk/arm/pmap/pmap.h` | patches were written against `Mrioosts/UniXNU`'s XNU revision, not upstream's | switch the framework checkout to that fork |
| 6 | `patch does not apply: bsd/vfs/vfs_syscalls.c` | `bindfs-vol-uuid` needs sibling context patches we do not carry | series trimmed 20 → 13 boot-path patches |
| 7 | `build-sheng-source-storage.py: BootLog.c not found` | `package/` (SourceStorage runtime) was never copied | added the unit sources |
| 8 | `BootReset.c not found` | same, one file at a time | copied more units |
| 9 | `Undefined symbols: qcom_usb_debug_*` | defconfig linked a library whose builder script is fuxi-only | dropped the USB debug overlay |
| 10 | `Undefined symbols: native_verified_block_*` | `VerifiedRoot` component not selected | added it to `[components] include` |
| 11 | `BootUiTraceProbe.c not found` | the builder wants the whole board package | copied all 142 files of fuxi's `package/` |
| 12 | `test -f "$ADRENO_ARCHIVE" failed` | `soc:configs/sm8550.config` forces `CONFIG_XNU_NATIVE_ADRENO=y` | explicit `# CONFIG_XNU_NATIVE_ADRENO is not set` |
| 13 | `Undefined symbols: armcpu_blackbox, armcpu_sample, fuxi_latch_count, native_adsp_stats, native_gpu_addon_stage, native_ufs_root_diagnostics` | **open** — see below | — |

## The remaining problem

The six missing symbols come from fuxi's board probe modules, which are compiled
into per-board "late" archives by fuxi's own scripts:

```
scripts/build-fuxi-legacy-display-27.py     -> libNativeLegacyDisplay.late.a
scripts/build-fuxi-gpu-addon.py             -> gpu addon
scripts/build-fuxi-usb-debug.py             -> libQcomXnuUsbDebug.a
scripts/build-fuxi-touch-hid-27.py          -> libFuxiTouchHid.a
```

`configs/fuxi_defconfig` force-loads three of them. Our defconfig force-loads
only `libShengSourceStorage.a`, so every symbol those archives define is
undefined at link time.

There are two coupled blockers:

1. **The archives list cannot name device scripts.** `"device:scripts/x.py"`
   resolves to `tree/scripts/device:scripts/x.py`, i.e. the prefix is treated as
   a path. Until that is understood, the per-board builders cannot be wired in
   from the device repo.
2. **The board probes are fuxi's.** `fuxi_latch_count` and friends are fuxi
   internals. Either the socrates port carries them (silly, but fast) or the XNU
   patches that call them are rebuilt without those hooks (correct, slower).

## Two ways forward

**A — mirror fuxi's build orchestration.** Copy the four builder scripts, rename
fuxi → socrates, restore the `device:` entries (needs blocker 1 solved), and let
the archives define the six symbols. Fastest to a linked kernel; carries fuxi
code that will later be replaced.

**B — rebuild the patch set without fuxi hooks.** Take `socrates-ios27-bringup`
and friends, strip the calls into `fuxi_*` / `native_*_probe`, and provide
socrates-side stubs. Cleaner, but the patches are 50 KB of context-sensitive
diffs.

A is the pragmatic next step: a linked, bootable kernel proves the memory window
and the UEFI handoff, which is what the port needs to validate before any of the
probe work matters.

## What is already solid

- `board.toml`, `feeds.toml`, `porting.toml`, `dts/socrates.dts` — measured board
  facts in `docs/HARDWARE.md`
- CI workflow that builds on a macOS runner without any secret
- 13-patch device series that applies cleanly on `Mrioosts/UniXNU`
- Root policy set, OS profile, and the SourceStorage package tree
- Push path that survives a `github.com:443` block (blob API, binary-safe)

## Loose ends

- `[userdata]` first/last LBA still 0 — only matters for the persistent Data image
- memory window is fuxi's 8 GiB guess — a wrong window resets the phone under
  `fastboot boot`, it does not brick it
- `fastboot boot` of an oversized/failed image leaves a one-shot boot command in
  `misc`; clear it with `fastboot erase misc` before rebooting
- the phone is currently on stock Android, booted normally, data intact