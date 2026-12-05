#include "../../runtime/mouse_aim.h"
#include <cassert>
#include <cstdio>

int main() {
    MouseAim aim;
    int x = 9000, y = -8000;
    assert(!aim.update(0, 0, .001, 2, x, y));
    assert(x == 9000 && y == -8000); // idle mouse preserves controller input
    assert(aim.update(8, 4, .016, 2, x, y));
    assert(x > 0 && y < 0);
    aim.update(100000, -100000, .001, 2, x, y);
    assert(x == 32767 && y == 32767);
    for (int i = 0; i < 250; i++) aim.update(0, 0, .001, 2, x, y);
    assert(!aim.update(0, 0, .001, 2, x, y)); // no persistent turn after a sweep
    aim.update(10, 10, .016, 2, x, y);
    aim.reset(); x = 4; y = 5;
    assert(!aim.update(0, 0, .001, 2, x, y));
    assert(x == 4 && y == 5); // releasing capture clears residual motion
    aim.update(1, 0, .016, NAN, x, y);
    assert(x > 0 && x <= 32767);
    puts("Mouse aim: direction, limits, idle controller and capture reset passed");
}
