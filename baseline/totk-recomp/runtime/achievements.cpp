#include "rt.h"
#include "achievements.h"
#include "../third_party/rl-achievements/sdk/include/rl_achievements.h"
#include <atomic>
#include <cstdlib>
#include <cstring>
#include <mutex>

extern "C" u64 g_rt_heap_base;
extern "C" u64 kernel_heap_size();
static u64 main_address,main_size;
static std::atomic<bool> connected{false};
static std::atomic<bool> save_pending{false};
static std::mutex bridge_mutex;
static void shutdown_bridge() {
    std::lock_guard<std::mutex> guard(bridge_mutex);
    connected=false;
    rl_ach_shutdown();
}

// SDK addresses are 32-bit. Expose documented banks instead of truncating Switch
// pointers: [0,0x10000000) = main offset; [0x10000000,2^32) = heap offset.
static uint32_t read_guest(uint32_t address,uint8_t* out,uint32_t size,void*) {
    u64 base=address<0x10000000?main_address:g_rt_heap_base;
    u64 offset=address<0x10000000?address:(u64)address-0x10000000;
    u64 limit=address<0x10000000?main_size:kernel_heap_size();
    if(!base||offset>limit||size>limit-offset||!rt_readable(base+offset,size))return 0;
    memcpy(out,(const void*)(base+offset),size);return size;
}
extern "C" void inksplash_ach_init(uint64_t address,uint64_t size) {
    if(!getenv("RL_SESSION"))return; // Entirely inactive for ordinary standalone play.
    main_address=address;main_size=size;
    connected=rl_ach_init("switch",read_guest,nullptr)!=0;
    if(connected){
        rl_ach_presence("Splatoon 3");
        if(getenv("TOTK_PAD_FILE")||getenv("TOTK_PRESS")||getenv("TOTK_TEST_INPUT_ONLY"))
            rl_ach_casual("scripted_input");
        atexit(shutdown_bridge);
    }
}
extern "C" void inksplash_ach_frame() {
    std::lock_guard<std::mutex> guard(bridge_mutex);
    if(!connected)return;
    if(save_pending.exchange(false))rl_ach_save_loaded();
    rl_ach_frame();
}
extern "C" void inksplash_ach_save_loaded() {if(connected)save_pending=true;}
extern "C" void inksplash_ach_casual(const char* reason) {
    std::lock_guard<std::mutex> guard(bridge_mutex);
    if(connected)rl_ach_casual(reason);
}
