#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Structural/cache-stage checks, not a replacement for spirv-val. Reject torn
// instructions and a different execution model before accepting a disk entry.
static inline bool spirv_cache_valid(const uint32_t *words, size_t count, int model) {
    if (!words || count < 5 || words[0] != 0x07230203 || !words[3] || words[4]) return false;
    bool entry = false;
    for (size_t at = 5; at < count;) {
        uint32_t size = words[at] >> 16, op = words[at] & 0xffff;
        if (!size || size > count-at) return false;
        if (op == 15) { // OpEntryPoint
            if (size < 4 || (model >= 0 && words[at+1] != (uint32_t)model)) return false;
            entry = true;
        }
        at += size;
    }
    return entry;
}
