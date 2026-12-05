// Test real allocator selection against a fake two-heap device. No GPU/device is opened.
#include <assert.h>
#include <stdatomic.h>
#include "../../runtime/nvn/vulkan/shim_vma.c"
#define MB (1024ull * 1024)
static uint32_t allocated_type;
static uint64_t fake_budget = 5000 * MB, fake_usage = 3500 * MB;
VKAPI_ATTR void VKAPI_CALL vkGetPhysicalDeviceMemoryProperties2(VkPhysicalDevice p, VkPhysicalDeviceMemoryProperties2 *out) {
    VkPhysicalDeviceMemoryBudgetPropertiesEXT *budget = out->pNext;
    budget->heapBudget[0] = fake_budget; budget->heapUsage[0] = fake_usage;
}
VKAPI_ATTR VkResult VKAPI_CALL vkAllocateMemory(VkDevice d, const VkMemoryAllocateInfo *info, const VkAllocationCallbacks *a, VkDeviceMemory *out) {
    allocated_type = info->memoryTypeIndex; *out = (VkDeviceMemory)1; return VK_SUCCESS;
}
VKAPI_ATTR void VKAPI_CALL vkFreeMemory(VkDevice d, VkDeviceMemory m, const VkAllocationCallbacks *a) {}
int main(void) {
    struct VmaAllocator_T allocator = {0}; VmaAllocator a = &allocator;
    a->mp.memoryTypeCount = 2; a->mp.memoryHeapCount = 2;
    a->mp.memoryTypes[0] = (VkMemoryType){VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, 0};
    a->mp.memoryTypes[1] = (VkMemoryType){VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT, 1};
    a->budget_supported = true;
    assert(available_budget(5000*MB,3500*MB,2000*MB) == 3244*MB);
    assert(available_budget(5000*MB,9000*MB,2000*MB) == 1);
    assert(available_budget(5000*MB,0,0) == 4744*MB);
    VmaAllocationCreateInfo ci = {.usage = VMA_MEMORY_USAGE_AUTO_PREFER_DEVICE};
    VkMemoryRequirements req = {.size = 64*MB, .alignment = 1, .memoryTypeBits = 3};
    VmaAllocation allocation;
    assert(alloc_for(a,req,&ci,&allocation,NULL) == VK_SUCCESS);
    assert(allocated_type == 0); free_alloc(a,allocation);
    // The app is already beyond its allowance: use a compatible host heap.
    fake_usage = 6000*MB; a->budget_allocations = 0;
    assert(alloc_for(a,req,&ci,&allocation,NULL) == VK_SUCCESS);
    assert(allocated_type == 1); free_alloc(a,allocation);
    // Required device-local memory is never silently demoted by the budget policy.
    ci.requiredFlags = VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT;
    assert(alloc_for(a,req,&ci,&allocation,NULL) == VK_SUCCESS);
    assert(allocated_type == 0); free_alloc(a,allocation);
    // An explicit cap, including zero, retains its existing meaning.
    a->budget_supported = false; a->vram_cap = 0; ci.requiredFlags = 0;
    assert(alloc_for(a,req,&ci,&allocation,NULL) == VK_SUCCESS);
    assert(allocated_type == 0); free_alloc(a,allocation);
    assert(heap_bytes[0] == 0 && heap_bytes[1] == 0);
    puts("VRAM budget: reserve, external usage, compatible heap fallback, required flags and override passed");
}
