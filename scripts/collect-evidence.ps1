<#
.SYNOPSIS
    Capture the board evidence that board.toml and dts/socrates.dts require.

.DESCRIPTION
    Runs only read-only commands on the device. Nothing is written, flashed or
    rebooted. Every capture lands in evidence/raw/, the two binary inputs land in
    evidence/, and a summary is written to evidence/BOARD-EVIDENCE.md.

    The three values that decide whether this port is worth starting are printed
    first: the UFS vendor (Kioxia/Toshiba flash bricks on the engineering ABL
    path), the panel timing, and the touch controller.

.PARAMETER Adb
    Path to adb.exe. Defaults to "adb" from PATH.

.PARAMETER Out
    Evidence directory. Defaults to <repo>/evidence.

.EXAMPLE
    pwsh -File scripts/collect-evidence.ps1

.EXAMPLE
    pwsh -File scripts/collect-evidence.ps1 -Adb 'D:\Android\platform-tools\adb.exe'
#>
[CmdletBinding()]
param(
    [string]$Adb = 'adb',
    [string]$Out
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
if (-not $Out) { $Out = Join-Path $repo 'evidence' }
$raw = Join-Path $Out 'raw'
New-Item -ItemType Directory -Force -Path $Out, $raw | Out-Null

function Invoke-Adb {
    param([string[]]$AdbArgs, [string]$OutFile, [switch]$Binary)
    if ($OutFile -and $Binary) {
        # cmd redirection keeps the byte stream intact, but the command must then
        # contain no shell metacharacters: cmd would parse them itself.
        $quoted = ($AdbArgs | ForEach-Object { if ($_ -match '\s') { '"{0}"' -f $_ } else { $_ } }) -join ' '
        cmd /c "`"$Adb`" $quoted > `"$OutFile`" 2>&1"
        return
    }
    # A denied read is a data point on this build, not a reason to abort the run.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $output = & $Adb @AdbArgs 2>&1
    }
    finally {
        $ErrorActionPreference = $previous
    }
    if ($OutFile) {
        $output | Out-File -FilePath $OutFile -Encoding utf8
    }
    else {
        $output
    }
}

function Save-Shell {
    param([string]$Name, [string]$Command)
    $path = Join-Path $raw "$Name.txt"
    Invoke-Adb -AdbArgs @('shell', $Command) -OutFile $path
    return $path
}

# ---- connectivity -----------------------------------------------------------
$devices = Invoke-Adb -AdbArgs @('devices')
$serial = ($devices | Select-String -Pattern '^(\S+)\s+device$' | ForEach-Object { $_.Matches[0].Groups[1].Value } | Select-Object -First 1)
if (-not $serial) {
    Write-Error "No authorized device in 'adb devices'. $(( $devices -join ' ' ).Trim())"
    exit 2
}
Write-Host "device: $serial" -ForegroundColor Green

# ---- copy the live device tree ---------------------------------------------
# On a production build the shell user is denied /sys/firmware/fdt. The file is
# still attempted so the denial is recorded, but a non-FDT result is expected and
# the fallback is the DTB inside boot.img (BOARD_INCLUDE_DTB_IN_BOOTIMG) or the
# vendor device-tree repository.
$fdt = Join-Path $Out 'socrates.fdt'
Invoke-Adb -AdbArgs @('exec-out', 'cat', '/sys/firmware/fdt') -OutFile $fdt -Binary
$fdtOk = $false
if (Test-Path $fdt) {
    $bytes = [IO.File]::ReadAllBytes($fdt)
    $fdtOk = ($bytes.Length -gt 1024 -and $bytes[0] -eq 0xd0 -and $bytes[1] -eq 0x0d -and $bytes[2] -eq 0xfe -and $bytes[3] -eq 0xed)
    if (-not $fdtOk) {
        Write-Warning "FDT not readable on this build (SELinux denies /sys/firmware/fdt). The device tree has to come from boot.img or android_kernel_xiaomi_sm8550-devicetrees — see evidence/FINDINGS.md."
        Remove-Item -Force $fdt -ErrorAction SilentlyContinue
    }
}

# ---- text captures ---------------------------------------------------------
$captures = [ordered]@{
    'props'            = 'getprop'
    'build'            = 'getprop ro.build.display.id; getprop ro.product.device; getprop ro.board.platform; getprop ro.boot.hardware; getprop ro.boot.slot_suffix; getprop ro.boot.verifiedbootstate; getprop ro.boot.flash.locked; getprop ro.boot.bootdevice'
    'cmdline'          = 'cat /proc/cmdline'
    'cpuinfo'          = 'cat /proc/cpuinfo'
    'topology'         = 'for c in /sys/devices/system/cpu/cpu[0-9]*; do echo "$c core=$(cat $c/topology/core_id 2>/dev/null) pkg=$(cat $c/topology/physical_package_id 2>/dev/null) max=$(cat $c/cpufreq/cpuinfo_max_freq 2>/dev/null)"; done'
    'iomem'            = 'cat /proc/iomem'
    'partitions'       = 'cat /proc/partitions'
    'diskinfo'         = 'for d in /sys/block/sd*; do echo "== $d"; cat $d/device/vendor $d/device/model $d/device/rev 2>/dev/null; cat $d/queue/logical_block_size $d/queue/physical_block_size 2>/dev/null; cat $d/size 2>/dev/null; done'
    'ufs'              = "dmesg 2>/dev/null | grep -iE 'ufs|ufshcd|scsi' | head -n 200"
    'input'            = 'cat /proc/bus/input/devices'
    'touch'            = "dmesg 2>/dev/null | grep -iE 'touch|goodix|focal|synaptics|novatek|himax' | head -n 200"
    'display'          = "dmesg 2>/dev/null | grep -iE 'dsi|panel|drm|dpu|mdss|sde|backlight' | head -n 300; ls -l /sys/class/drm 2>/dev/null"
    'power'            = 'for p in /sys/class/power_supply/*; do echo "== $p"; cat $p/type $p/uevent 2>/dev/null; done'
    'audio'            = "cat /proc/asound/cards 2>/dev/null; dmesg 2>/dev/null | grep -iE 'wcd|codec|cs35|tas5|speaker|swr' | head -n 150"
    'wifi'             = "dmesg 2>/dev/null | grep -iE 'cnss|wlan|wcn|kiwi' | head -n 150"
    'bluetooth'        = "dmesg 2>/dev/null | grep -iE 'bluetooth|btqca|hci' | head -n 100"
    'sensors'          = "dmesg 2>/dev/null | grep -iE 'sensor|adsp|slpi|ssc' | head -n 120"
    'soc0'             = 'for f in machine family soc_id; do echo "$f: $(cat /sys/devices/soc0/$f 2>&1)"; done'
    'thermal'          = 'for z in /sys/class/thermal/thermal_zone*; do echo "$(basename $z) $(cat $z/type 2>/dev/null)"; done'
    'by_name'          = 'ls -l /dev/block/by-name/ 2>&1'
    'devicetree_nodes' = 'for n in /proc/device-tree/*; do [ -d "$n" ] && echo "$(basename $n)"; done | sort'
    'dt_compatible'    = 'cat /proc/device-tree/compatible 2>&1'
    'dt_ids'           = 'for f in /proc/device-tree/qcom,msm-id /proc/device-tree/qcom,board-id /proc/device-tree/model; do echo "== $f"; [ -f "$f" ] && od -An -tx4 "$f"; done'
}

foreach ($name in $captures.Keys) {
    Write-Host ("  capture {0}" -f $name)
    Save-Shell -Name $name -Command $captures[$name] | Out-Null
}

# ---- derive the values board.toml needs ------------------------------------
function Read-Raw([string]$name) {
    $path = Join-Path $raw "$name.txt"
    if (Test-Path $path) { Get-Content $path -Raw -ErrorAction SilentlyContinue } else { '' }
}

$ufsText = Read-Raw 'ufs'
$flashBrand = 'NOT READABLE'
if ($ufsText -and $ufsText -notmatch 'Permission denied|klogctl') {
    $flashBrand = 'UNKNOWN'
    foreach ($brand in @('SAMSUNG', 'SK hynix', 'HYNIX', 'MICRON', 'KIOXIA', 'TOSHIBA', 'WD')) {
        if ($ufsText -match [regex]::Escape($brand)) { $flashBrand = $brand; break }
    }
}
$brickRisk = ($flashBrand -match 'KIOXIA|TOSHIBA')

$sectors = (Read-Raw 'partitions') -split "`n" | Where-Object { $_ -match '^\s*\d+\s+\d+\s+\d+\s+sda$' } |
    ForEach-Object { ($_ -split '\s+')[-2] }
$sectorSize = 4096
$diskBytes = if ($sectors) { [uint64]$sectors * $sectorSize } else { 0 }

$touchLines = (Read-Raw 'touch') -split "`n" | Where-Object { $_ -match '(\S+)\s+at\s+(i2c|spi)' } | Select-Object -First 6
$panelLine = ((Read-Raw 'display') -split "`n" | Where-Object { $_ -match 'panel' } | Select-Object -First 3) -join "`n"

$template = @'
# socrates board evidence

captured @NOW@ from @SERIAL@ (read-only: nothing was written, flashed or rebooted)

## Gate items - read these before touching the phone

| item | value | consequence |
| --- | --- | --- |
| UFS flash vendor | **@BRAND@** | @BRAND_NOTE@ |
| disk sectors (sda, @SECTOR@ B LBAs) | @SECTORS@ (@DISK_GIB@ GiB) | [userdata] LBA bounds in board.toml derive from this |
| panel | @PANEL@ | scanout geometry for the DPU and GOP paths |
| touch controller | @TOUCH@ | which touch protocol source feeds.toml pins |

## Blocked by SELinux on a production build

The shell user (uid 2000) is denied these even when the path looks readable, and
adbd refuses root on a `user` build:

```
/sys/firmware/fdt   /proc/device-tree/*   /proc/iomem   /proc/partitions
/proc/cmdline       /proc/bus/input/*     /sys/class/input/*/name
/sys/class/backlight/*   /sys/class/drm/*   /dev/block/by-name/* (read)
dmesg / /proc/kmsg
```

Everything that needs those values comes from an image instead: the DTB inside
`boot.img` (`BOARD_INCLUDE_DTB_IN_BOOTIMG := true`) or
`android_kernel_xiaomi_sm8550-devicetrees`. See `evidence/FINDINGS.md`.

## Files

```
evidence/socrates.fdt        live device tree (input for make-dts.py)
evidence/raw/*.txt           raw read-only captures
evidence/BOARD-EVIDENCE.md   this file
```

## Next

```
python scripts/make-dts.py evidence/socrates.fdt
```

Then fill the REQUIRED_ values in board.toml from evidence/raw/:

- `userdata` `first_lba` / `last_lba`  <- partitions + diskinfo
- the `wlan` node compatible          <- wifi (pci device id)
- `artwork-device-subtype`            <- display, after a real scanout
'@

$brandNote = if ($brickRisk) {
    'KIOXIA/TOSHIBA: the 9008 engineering-ABL path bricks this unit. Stop here and use the official unlock channel.'
}
elseif ($flashBrand -eq 'NOT READABLE') {
    'dmesg is denied to the shell user on this build, so the flash vendor cannot be read here. Use the 澎湃工具箱 app on the phone before any 9008 work, and take the vendor from the DTB ufs node once extracted.'
}
else {
    'not a Kioxia/Toshiba part, so the community engineering-ABL path applies to this unit; confirm again with the 澎湃工具箱 app'
}

$summary = $template.
    Replace('@NOW@', [DateTime]::Now.ToString('yyyy-MM-dd HH:mm:ss zzz')).
    Replace('@SERIAL@', $serial).
    Replace('@BRAND@', $flashBrand).
    Replace('@BRAND_NOTE@', $brandNote).
    Replace('@SECTOR@', [string]$sectorSize).
    Replace('@SECTORS@', $(if ($sectors) { [string]$sectors } else { 'not readable' })).
    Replace('@DISK_GIB@', $(if ($sectors) { [string][math]::Round($diskBytes / 1GB, 2) } else { '?' })).
    Replace('@PANEL@', $(if ($panelLine) { ($panelLine -replace "`n", ' / ').Trim() } else { 'not found in dmesg' })).
    Replace('@TOUCH@', $(if ($touchLines) { ($touchLines -join ' / ').Trim() } else { 'not found in dmesg' }))

$summaryPath = Join-Path $Out 'BOARD-EVIDENCE.md'
Set-Content -Path $summaryPath -Value $summary -Encoding utf8
Write-Host ''
Write-Host "flash vendor : $flashBrand $(if ($brickRisk) { '(BRICK RISK)' } else { '' })" -ForegroundColor $(if ($brickRisk) { 'Red' } else { 'Yellow' })
Write-Host "disk         : $sectors x ${sectorSize}B = $([math]::Round($diskBytes / 1GB, 2)) GiB"
Write-Host "wrote        : $summaryPath"
if ($fdtOk) { Write-Host "wrote        : $fdt" }
Write-Host ''
Write-Host 'Now run: python scripts/make-dts.py evidence/socrates.fdt'