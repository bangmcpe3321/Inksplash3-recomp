#include "../../runtime/nvn/vulkan/spirv_cache.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    uint32_t words[] = {0x07230203,0x10000,0,2,0,(4u<<16)|15,5,1,0};
    assert(spirv_cache_valid(words,9,5));
    assert(!spirv_cache_valid(words,9,0));
    assert(!spirv_cache_valid(words,9,4));
    assert(!spirv_cache_valid(words,8,5));
    words[5] = 15; assert(!spirv_cache_valid(words,9,5)); // zero instruction length
    words[5] = (0xffffu<<16)|15; assert(!spirv_cache_valid(words,9,5));
    words[5] = (4u<<16)|15; words[6]=4; assert(spirv_cache_valid(words,9,4));
    words[4] = 1; assert(!spirv_cache_valid(words,9,4));
    assert(!spirv_cache_valid(NULL,0,-1));
    puts("SPIR-V cache structure and execution-model checks passed");
}
