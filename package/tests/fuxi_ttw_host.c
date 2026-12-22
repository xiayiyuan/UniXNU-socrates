// SPDX-License-Identifier: BSD-2-Clause-Patent
// Host unit tests for package/FuxiTapToWakeCore.h (native single-finger tap gesture).
#include <assert.h>
#include <stdio.h>
#include "../FuxiTapToWakeCore.h"

int main(void) {
    const int32_t cx = 15000, cy = 10000;
    fuxi_ttw_state_t st;
    fuxi_ttw_init(&st, 1u);

    // 1. Awake touches pass through normally.
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, cx, cy, 1000000000ULL) == FUXI_TTW_PASS_THROUGH);
    assert(st.wake_pulses == 0u);
    assert(st.suppressed_reports == 0u);

    // 2. Display sleeps while a finger is still touching; lifting it does not wake.
    fuxi_ttw_on_display_power(&st, 0u, 2000000000ULL, 1u);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 1u, cx, cy, 2100000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 0u, 0, 0, 2200000000ULL) == FUXI_TTW_SUPPRESS);
    assert(st.wake_pulses == 0u);

    // 3. Tap inside 600 ms grace period after sleep is suppressed.
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, cx, cy, 2500000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 0u, 0, 0, 2560000000ULL) == FUXI_TTW_SUPPRESS);
    assert(st.wake_pulses == 0u);

    // 4. Swipe across screen is rejected (must NOT wake).
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, cx, cy, 2700000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 1u, cx + 2500, cy, 2750000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 0u, 0, 0, 2800000000ULL) == FUXI_TTW_SUPPRESS);
    assert(st.wake_pulses == 0u);

    // 5. Long press (> 300 ms) is rejected (must NOT wake).
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, cx, cy, 3000000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 1u, cx, cy, 3200000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 0u, 0, 0, 3400000000ULL) == FUXI_TTW_SUPPRESS);
    assert(st.wake_pulses == 0u);

    // 6. Bezel/edge touch is rejected (must NOT wake).
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, 400, cy, 3600000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 0u, 0, 0, 3660000000ULL) == FUXI_TTW_SUPPRESS);
    assert(st.wake_pulses == 0u);

    // 7. Multi-finger / palm touch (0->1->2->1->0) is rejected (must NOT wake).
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, cx, cy, 3800000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 2u, cx, cy, 3830000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 2u, 1u, cx, cy, 3860000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 0u, 0, 0, 3890000000ULL) == FUXI_TTW_SUPPRESS);
    assert(st.wake_pulses == 0u);

    // 8. Ultra-brief 5 ms EMI/brush is rejected (< 15 ms).
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, cx, cy, 4000000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 0u, 0, 0, 4005000000ULL) == FUXI_TTW_SUPPRESS);
    assert(st.wake_pulses == 0u);

    // 9. Clean stationary single-finger tap (70 ms, tiny jitter) wakes ONLY on finger lift!
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, cx, cy, 4200000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 1u, cx + 150, cy - 100, 4235000000ULL) == FUXI_TTW_SUPPRESS);
    assert(st.wake_pulses == 0u);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 0u, 0, 0, 4270000000ULL) == FUXI_TTW_WAKE);
    assert(st.wake_pulses == 1u);

    // 10. Second tap inside 1200 ms debounce does NOT double-wake.
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, cx, cy, 4600000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 0u, 0, 0, 4660000000ULL) == FUXI_TTW_SUPPRESS);
    assert(st.wake_pulses == 1u);

    // 11. After 1200 ms cooldown (if display stayed off), a fresh tap wakes again.
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, cx, cy, 5600000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 0u, 0, 0, 5680000000ULL) == FUXI_TTW_WAKE);
    assert(st.wake_pulses == 2u);

    // 12. Display wakes -> normal multitouch resumes immediately.
    fuxi_ttw_on_display_power(&st, 1u, 5700000000ULL, 0u);
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, cx, cy, 5800000000ULL) == FUXI_TTW_PASS_THROUGH);

    // 13. Disabled mode suppresses asleep touches without waking.
    fuxi_ttw_init(&st, 0u);
    fuxi_ttw_on_display_power(&st, 0u, 1000000000ULL, 0u);
    assert(fuxi_ttw_on_touch_xy(&st, 0u, 1u, cx, cy, 3000000000ULL) == FUXI_TTW_SUPPRESS);
    assert(fuxi_ttw_on_touch_xy(&st, 1u, 0u, 0, 0, 3080000000ULL) == FUXI_TTW_SUPPRESS);
    assert(st.wake_pulses == 0u);

    printf("fuxi_ttw_host: PASS\n");
    return 0;
}
