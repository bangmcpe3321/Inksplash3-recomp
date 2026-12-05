#pragma once
#include <cmath>

struct MouseAim {
    float x = 0, y = 0;
    void reset() { x = y = 0; }
    bool update(int dx, int dy, double seconds, float sensitivity, int& rx, int& ry) {
        if (!(sensitivity > 0) || !std::isfinite(sensitivity)) sensitivity = 2;
        float decay = std::exp(-(float)(seconds > 0 ? seconds : .001) / .025f);
        x = x * decay + dx * 1024.f * sensitivity;
        y = y * decay - dy * 1024.f * sensitivity;
        if (std::fabs(x) < 128) x = 0;
        if (std::fabs(y) < 128) y = 0;
        auto clamp = [](float v) { return v < -32767 ? -32767 : v > 32767 ? 32767 : (int)v; };
        // Bound the integrator too: a fast sweep must not leave seconds of residual turn.
        x = (float)clamp(x); y = (float)clamp(y);
        if (x == 0 && y == 0) return false; // preserve a physical gamepad's right stick
        rx = clamp(x); ry = clamp(y);
        return true;
    }
};
