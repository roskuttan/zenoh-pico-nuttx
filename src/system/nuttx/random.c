//
// Copyright (c) 2026 ZettaScale Technology
//
// This program and the accompanying materials are made available under the
// terms of the Eclipse Public License 2.0 which is available at
// http://www.eclipse.org/legal/epl-2.0, or the Apache License, Version 2.0
// which is available at https://www.apache.org/licenses/LICENSE-2.0.
//
// SPDX-License-Identifier: EPL-2.0 OR Apache-2.0
//
// Contributors:
//   ZettaScale Zenoh Team, <zenoh@zettascale.tech>
//

#include "zenoh-pico/config.h"

#if defined(ZENOH_NUTTX)

#include <nuttx/config.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#if defined(CONFIG_BOARDCTL_UNIQUEID)
#include <sys/boardctl.h>
#endif

#include "zenoh-pico/system/platform.h"

/*
 * arc4random_buf() uses the best source that the NuttX configuration offers.
 * On boards without a hardware generator that source is often a software
 * generator with a constant seed, so every device would create the same Zenoh
 * ID on every boot. Its output is therefore combined (XOR) with a stream that
 * is seeded from the clocks and, if available, the unique ID of the board.
 *
 * The XOR never weakens a good source, and it doesn't turn a weak source into
 * a cryptographically secure one.
 */

static uint64_t _z_nuttx_mix_state = 0;

#if Z_FEATURE_MULTI_THREAD == 1
static pthread_mutex_t _z_nuttx_mix_mutex = PTHREAD_MUTEX_INITIALIZER;
#endif

// SplitMix64
static uint64_t _z_nuttx_mix_next(uint64_t *state) {
    *state += UINT64_C(0x9E3779B97F4A7C15);
    uint64_t z = *state;
    z = (z ^ (z >> 30)) * UINT64_C(0xBF58476D1CE4E5B9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94D049BB133111EB);
    return z ^ (z >> 31);
}

static void _z_nuttx_mix_absorb(uint64_t *state, uint64_t value) {
    *state ^= value;
    *state = _z_nuttx_mix_next(state);
}

static uint64_t _z_nuttx_mix_seed(void) {
    uint64_t state = 0;
    struct timespec now;

    if (clock_gettime(CLOCK_REALTIME, &now) == 0) {
        _z_nuttx_mix_absorb(&state, (uint64_t)now.tv_sec);
        _z_nuttx_mix_absorb(&state, (uint64_t)now.tv_nsec);
    }
    if (clock_gettime(CLOCK_MONOTONIC, &now) == 0) {
        _z_nuttx_mix_absorb(&state, (uint64_t)now.tv_sec);
        _z_nuttx_mix_absorb(&state, (uint64_t)now.tv_nsec);
    }

#if defined(CONFIG_BOARDCTL_UNIQUEID)
    uint8_t board_id[CONFIG_BOARDCTL_UNIQUEID_SIZE] = {0};
    if (boardctl(BOARDIOC_UNIQUEID, (uintptr_t)board_id) == 0) {
        for (size_t i = 0; i < sizeof(board_id); i++) {
            _z_nuttx_mix_absorb(&state, board_id[i]);
        }
    }
#endif

    return state;
}

void z_random_fill(void *buf, size_t len) {
    uint8_t *out = (uint8_t *)buf;
    arc4random_buf(buf, len);

#if Z_FEATURE_MULTI_THREAD == 1
    (void)pthread_mutex_lock(&_z_nuttx_mix_mutex);
#endif
    static bool seeded = false;
    if (!seeded) {
        _z_nuttx_mix_state = _z_nuttx_mix_seed();
        seeded = true;
    }
    for (size_t i = 0; i < len; i += sizeof(uint64_t)) {
        uint64_t mix = _z_nuttx_mix_next(&_z_nuttx_mix_state);
        for (size_t j = i; (j < len) && (j < i + sizeof(uint64_t)); j++) {
            out[j] ^= (uint8_t)mix;
            mix >>= 8;
        }
    }
#if Z_FEATURE_MULTI_THREAD == 1
    (void)pthread_mutex_unlock(&_z_nuttx_mix_mutex);
#endif
}

uint8_t z_random_u8(void) {
    uint8_t ret;
    z_random_fill(&ret, sizeof(ret));
    return ret;
}

uint16_t z_random_u16(void) {
    uint16_t ret;
    z_random_fill(&ret, sizeof(ret));
    return ret;
}

uint32_t z_random_u32(void) {
    uint32_t ret;
    z_random_fill(&ret, sizeof(ret));
    return ret;
}

uint64_t z_random_u64(void) {
    uint64_t ret;
    z_random_fill(&ret, sizeof(ret));
    return ret;
}

#endif  // defined(ZENOH_NUTTX)
