// SPDX-License-Identifier: BSD-2-Clause-Patent
// Pure C Tap-to-Wake state machine shared by FuxiTouchProbe.cpp and host ASan/UBSan tests.
// Suppresses raw digitizer reports while the display is asleep and emits a single debounced
// wake pulse ONLY on a completed single-finger tap (press + lift within duration, slop, and
// interior-region bounds), rejecting swipes, long holds, palm/multi-finger touches, and bezel grips.
#ifndef FUXI_TAP_TO_WAKE_CORE_H
#define FUXI_TAP_TO_WAKE_CORE_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define FUXI_TTW_GRACE_NS     600000000ULL   // 600 ms post-sleep grace (ignore lift/brush at lock)
#define FUXI_TTW_DEBOUNCE_NS  1200000000ULL  // 1200 ms cooldown (double-tap cannot re-lock screen)
#define FUXI_TTW_MIN_TAP_NS   15000000ULL    // 15 ms min hold (ignore 1-frame brush/noise)
#define FUXI_TTW_MAX_TAP_NS   300000000ULL   // 300 ms max hold (ignore long-press / pocket press)

// Coordinates are normalized HID touch units in [0, 30480) x [0, 20320) (FuxiTouchProbe kHidXMax/YMax).
// ~5% axis slop (~3-5 mm) cancels any swipe; ~3.5% bezel margin rejects accidental side/palm grips.
#define FUXI_TTW_X_MAX        30480
#define FUXI_TTW_Y_MAX        20320
#define FUXI_TTW_MAX_DX       1500
#define FUXI_TTW_MAX_DY       1000
#define FUXI_TTW_EDGE_X       1100
#define FUXI_TTW_EDGE_Y       700

typedef struct {
    uint8_t enabled;
    uint8_t asleep;
    uint8_t had_contacts_at_sleep;
    uint8_t tap_active;
    uint8_t tap_invalid;
    int32_t tap_down_x;
    int32_t tap_down_y;
    uint64_t tap_down_ns;
    uint64_t sleep_entered_ns;
    uint64_t last_wake_ns;
    uint32_t wake_pulses;
    uint32_t suppressed_reports;
} fuxi_ttw_state_t;

typedef enum {
    FUXI_TTW_PASS_THROUGH = 0,  // Display awake: forward normal multitouch HID report
    FUXI_TTW_SUPPRESS = 1,      // Display asleep: drop digitizer report, do not wake
    FUXI_TTW_WAKE = 2,          // Display asleep: drop digitizer report AND emit wake pulse
} fuxi_ttw_action_t;

static inline int32_t fuxi_ttw_abs32(int32_t v) {
    return (v < 0) ? -v : v;
}

static inline void fuxi_ttw_reset_candidate(fuxi_ttw_state_t *st) {
    st->tap_active = 0u;
    st->tap_invalid = 0u;
    st->tap_down_x = 0;
    st->tap_down_y = 0;
    st->tap_down_ns = 0u;
}

static inline void fuxi_ttw_init(fuxi_ttw_state_t *st, uint8_t enabled) {
    if (!st) return;
    st->enabled = enabled ? 1u : 0u;
    st->asleep = 0u;
    st->had_contacts_at_sleep = 0u;
    fuxi_ttw_reset_candidate(st);
    st->sleep_entered_ns = 0u;
    st->last_wake_ns = 0u;
    st->wake_pulses = 0u;
    st->suppressed_reports = 0u;
}

static inline void fuxi_ttw_on_display_power(fuxi_ttw_state_t *st, uint8_t on, uint64_t now_ns, uint32_t current_contacts) {
    if (!st) return;
    if (on) {
        st->asleep = 0u;
        st->had_contacts_at_sleep = 0u;
        fuxi_ttw_reset_candidate(st);
    } else {
        if (!st->asleep) {
            st->asleep = 1u;
            st->sleep_entered_ns = now_ns;
            st->had_contacts_at_sleep = current_contacts ? 1u : 0u;
            fuxi_ttw_reset_candidate(st);
        }
    }
}

static inline int fuxi_ttw_point_in_interior(int32_t x, int32_t y) {
    return (x >= FUXI_TTW_EDGE_X && x <= (FUXI_TTW_X_MAX - FUXI_TTW_EDGE_X) &&
            y >= FUXI_TTW_EDGE_Y && y <= (FUXI_TTW_Y_MAX - FUXI_TTW_EDGE_Y));
}

static inline fuxi_ttw_action_t fuxi_ttw_on_touch_xy(fuxi_ttw_state_t *st,
                                                     uint32_t prev_contacts,
                                                     uint32_t new_contacts,
                                                     int32_t x,
                                                     int32_t y,
                                                     uint64_t now_ns) {
    if (!st || !st->asleep) return FUXI_TTW_PASS_THROUGH;
    st->suppressed_reports++;

    // Wait until any finger held during lock has fully lifted before arming tap-to-wake.
    if (st->had_contacts_at_sleep) {
        if (new_contacts == 0u) {
            st->had_contacts_at_sleep = 0u;
            fuxi_ttw_reset_candidate(st);
        }
        return FUXI_TTW_SUPPRESS;
    }

    if (!st->enabled) {
        if (new_contacts == 0u) fuxi_ttw_reset_candidate(st);
        return FUXI_TTW_SUPPRESS;
    }

    // Any multi-finger / palm touch immediately invalidates the gesture until all contacts lift.
    if (new_contacts > 1u) {
        st->tap_active = 0u;
        st->tap_invalid = 1u;
        return FUXI_TTW_SUPPRESS;
    }

    // Single-finger rising edge (0 -> 1): start tracking candidate tap, NEVER wake on touch-down.
    if (prev_contacts == 0u && new_contacts == 1u) {
        fuxi_ttw_reset_candidate(st);
        if (now_ns < st->sleep_entered_ns || (now_ns - st->sleep_entered_ns) < FUXI_TTW_GRACE_NS) {
            st->tap_invalid = 1u;
            return FUXI_TTW_SUPPRESS;
        }
        if (st->last_wake_ns != 0u && now_ns >= st->last_wake_ns &&
            (now_ns - st->last_wake_ns) < FUXI_TTW_DEBOUNCE_NS) {
            st->tap_invalid = 1u;
            return FUXI_TTW_SUPPRESS;
        }
        if (!fuxi_ttw_point_in_interior(x, y)) {
            st->tap_invalid = 1u;
            return FUXI_TTW_SUPPRESS;
        }
        st->tap_active = 1u;
        st->tap_down_x = x;
        st->tap_down_y = y;
        st->tap_down_ns = now_ns;
        return FUXI_TTW_SUPPRESS;
    }

    // Ongoing single-finger contact (1 -> 1): cancel immediately if finger moves (swipe) or holds too long.
    if (new_contacts == 1u) {
        if (st->tap_active && !st->tap_invalid) {
            if (fuxi_ttw_abs32(x - st->tap_down_x) > FUXI_TTW_MAX_DX ||
                fuxi_ttw_abs32(y - st->tap_down_y) > FUXI_TTW_MAX_DY ||
                now_ns < st->tap_down_ns ||
                (now_ns - st->tap_down_ns) > FUXI_TTW_MAX_TAP_NS) {
                st->tap_active = 0u;
                st->tap_invalid = 1u;
            }
        }
        return FUXI_TTW_SUPPRESS;
    }

    // Finger lifted (new_contacts == 0): commit wake ONLY if candidate tap stayed stationary and brief.
    const uint8_t valid = (st->tap_active && !st->tap_invalid) ? 1u : 0u;
    const uint64_t down_ns = st->tap_down_ns;
    fuxi_ttw_reset_candidate(st);
    if (!valid || now_ns < down_ns) return FUXI_TTW_SUPPRESS;
    const uint64_t dur = now_ns - down_ns;
    if (dur < FUXI_TTW_MIN_TAP_NS || dur > FUXI_TTW_MAX_TAP_NS) {
        return FUXI_TTW_SUPPRESS;
    }
    if (st->last_wake_ns != 0u && now_ns >= st->last_wake_ns &&
        (now_ns - st->last_wake_ns) < FUXI_TTW_DEBOUNCE_NS) {
        return FUXI_TTW_SUPPRESS;
    }
    st->last_wake_ns = now_ns;
    st->wake_pulses++;
    return FUXI_TTW_WAKE;
}

#ifdef __cplusplus
}
#endif

#endif  // FUXI_TAP_TO_WAKE_CORE_H
