// Synthetic memory only. Never opens a game, save or real launcher session.
#include "../../runtime/achievements.h"
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
static unsigned char main_ram[256],heap_ram[256];
extern "C" { uint64_t g_rt_heap_base=(uint64_t)heap_ram; }
extern "C" uint64_t kernel_heap_size(){return sizeof heap_ram;}
bool rt_readable(uint64_t a,uint64_t n) {
    return (a>=(uint64_t)main_ram&&a+n<=(uint64_t)(main_ram+sizeof main_ram))||
           (a>=(uint64_t)heap_ram&&a+n<=(uint64_t)(heap_ram+sizeof heap_ram));
}
int main() {
    main_ram[0x10]=1;heap_ram[0x20]=0x7b;
    main_ram[0x21]=77;
    _putenv_s("TOTK_TEST_INPUT_ONLY","1");
    inksplash_ach_init((uint64_t)main_ram,sizeof main_ram);
    char line[80];
    while(fgets(line,sizeof line,stdin)) {
        if(!strncmp(line,"quit",4))break;
        if(!strncmp(line,"value",5))main_ram[0x10]=(unsigned char)atoi(line+5);
        if(!strncmp(line,"board",5))main_ram[0x20]=(unsigned char)atoi(line+5);
        if(!strncmp(line,"presence",8))for(int i=0;i<300;i++)inksplash_ach_frame();
        if(!strncmp(line,"save",4))inksplash_ach_save_loaded();
        inksplash_ach_frame();puts("ok");fflush(stdout);
    }
}
