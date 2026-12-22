/*
 * socrates Phase 1 link stubs.
 *
 * The XNU patches and the board probes inherited from the fuxi port reference
 * six symbols that only fuxi's late archives define. Until each subsystem is
 * ported, this translation unit provides them so the kernel links and the
 * memory window plus the UEFI hand-off can be validated on hardware.
 *
 * Replace each one as its subsystem lands:
 *   armcpu_blackbox / armcpu_sample  -> ArmCpu telemetry
 *   fuxi_latch_count                 -> display latch counter (DPU)
 *   native_adsp_stats                -> ADSP probe
 *   native_gpu_addon_stage           -> Adreno addon
 *   native_ufs_root_diagnostics      -> ShengUfs root policy patch
 */
#include <stddef.h>
#include <stdint.h>

/* ArmCpu telemetry: a register window and an 8 x 16 sample matrix. */
__attribute__((weak)) volatile uint64_t *volatile armcpu_blackbox;
__attribute__((weak)) volatile uint64_t armcpu_sample[8][16];

/* Display latch counter; nothing increments it until a display driver exists. */
__attribute__((weak)) uint32_t fuxi_latch_count;

/* ADSP statistics: [0] state, [2] irq count, [15] resource count. */
__attribute__((weak)) volatile int32_t native_adsp_stats[16];

/* 0 = addon not ready. WifiFirmware.c and BluetoothFirmware.c return EAGAIN
 * while it is below 1, so the radio firmware readers stay closed. */
__attribute__((weak)) volatile int native_gpu_addon_stage;

/* Root diagnostics formatter: 0 means "no extra detail". */
__attribute__((weak)) int
native_ufs_root_diagnostics(char *buffer, size_t capacity, const char *reason)
{
	(void)buffer;
	(void)capacity;
	(void)reason;
	return 0;
}

/* QcomIris video probe: package/VideoProbe.cpp in fuxi's touch archive defines
 * it; socrates does not build that archive and the legacy display probe calls
 * it only when sheng-video is enabled. */
__attribute__((weak)) void sheng_video_probe(void)
{
}
