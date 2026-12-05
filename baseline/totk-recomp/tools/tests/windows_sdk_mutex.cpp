// Exercise the real HLE handlers without loading guest code or assets.
#include "../../runtime/hle_os_thread.cpp"
#include <cassert>

HleReg::HleReg(const char*, GuestFn) {}
[[noreturn]] void rt_trap(Ctx*, u64, const char* why) { fprintf(stderr, "%s\n", why); abort(); }

int main() {
    alignas(8) unsigned char object[64];
    memset(object, 0xa5, sizeof object);
    u64 address = (u64)(object + 8);
    Ctx main_ctx{}; main_ctx.x[0] = address;
    hle_os_SdkMutexLock(&main_ctx);
    std::atomic<bool> attempting{false}, entered{false};
    std::thread waiter([&] {
        Ctx ctx{}; ctx.x[0] = address;
        attempting = true;
        hle_os_SdkMutexLock(&ctx);
        entered = true;
        hle_os_SdkMutexUnlock(&ctx);
    });
    while (!attempting) std::this_thread::yield();
    std::this_thread::sleep_for(std::chrono::milliseconds(20));
    assert(!entered);
    Ctx other{}; other.x[0] = (u64)(object + 32);
    hle_os_SdkMutexLock(&other); // distinct objects can be held independently
    hle_os_SdkMutexUnlock(&other);
    hle_os_SdkMutexUnlock(&main_ctx);
    waiter.join();
    assert(entered);

    std::atomic<int> active{0}, overlaps{0};
    int total = 0;
    auto work = [&] {
        Ctx ctx{}; ctx.x[0] = address;
        for (int i = 0; i < 5000; i++) {
            hle_os_SdkMutexLock(&ctx);
            if (active.fetch_add(1) != 0) overlaps++;
            std::this_thread::yield();
            total++;
            active--;
            hle_os_SdkMutexUnlock(&ctx);
        }
    };
    std::thread a(work), b(work), c(work), d(work);
    a.join(); b.join(); c.join(); d.join();
    assert(total == 20000 && overlaps == 0);
    for (unsigned char byte : object) assert(byte == 0xa5);
    puts("SdkMutex HLE: blocking, independent locks, contention and guest guards passed");
}
