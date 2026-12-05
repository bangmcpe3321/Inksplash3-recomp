#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
void inksplash_ach_init(uint64_t main_address,uint64_t main_size);
void inksplash_ach_frame(void);
void inksplash_ach_save_loaded(void);
void inksplash_ach_casual(const char* reason);
#ifdef __cplusplus
}
#endif
