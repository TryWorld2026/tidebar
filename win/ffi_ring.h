#pragma once
// PRD-ID: A-01

// Fixed-size POD ring for mouse/window events crossing C FFI.
// Layout must match src/bridge.blood TbEvent (5 x 32-bit fields = 20 bytes).

#include <cstdint>

struct TbEvent {
    int32_t kind;
    float x;
    float y;
    int32_t wheel;
    int32_t pad;
};

static_assert(sizeof(TbEvent) == 20, "TbEvent ABI size must be 20 bytes");

struct TbEventRing {
    TbEvent slots[256];
    int head = 0;
    int count = 0;

    void push(int32_t kind, float x, float y, int32_t wheel = 0, int32_t pad = 0) {
        if (count >= 256) {
            // Drop oldest when saturated so close/leave transitions never starve new input.
            head = (head + 1) % 256;
            --count;
        }
        int idx = (head + count) % 256;
        slots[idx] = TbEvent{kind, x, y, wheel, pad};
        ++count;
    }

    bool pop(TbEvent* out) {
        if (count == 0 || !out) return false;
        *out = slots[head];
        head = (head + 1) % 256;
        --count;
        return true;
    }

    void clear() { head = 0; count = 0; }
};
