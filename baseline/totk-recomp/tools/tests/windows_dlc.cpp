// Exercise SDK enumeration, mount replacement, file reads and read-only failures.
#include "hle.h"
#include "dlc_catalog.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <unordered_map>

static auto& imports() { static std::unordered_map<std::string, GuestFn> table; return table; }
HleReg::HleReg(const char* name, GuestFn fn) { imports()[name] = fn; }
extern "C" uint64_t nvn_present_count() { return 0; }
extern "C" void inksplash_ach_save_loaded() {}
static void call(const char* symbol, Ctx& c) { imports().at(symbol)(&c); }

int main(int argc, char** argv) {
    namespace fs = std::filesystem;
    std::string root = std::getenv("TOTK_DLC");
    bool installed = argc == 2 && !std::strcmp(argv[1], "--installed");
    if (!installed) {
        assert(fs::is_empty(root));
        for (int index : {100, 101, 102, 103, 104}) {
            fs::create_directories(fs::path(root) / std::to_string(index) / "romfs");
            if (index != 103) std::ofstream(fs::path(root) / std::to_string(index) / "romfs/version.txt") << index;
        }
        assert(load_dlc_catalog(root).empty()); // Unpublished extraction advertises nothing.
        std::ofstream manifest(fs::path(root) / "installed.tsv");
        manifest << "Inksplash3-DLC-1\n102 0100c2500fc21066 131072\n"
                    "100 0100c2500fc21064 0\n101 0100c2500fc21065 393216\n"
                    "101 0100c2500fc21065 393216\n" // Duplicate.
                    "103 0100c2500fc21067 0\n" // Empty tree.
                    "104 01003bc0000a1065 0\n" // Another game.
                    "105 0100c2500fc21069 0\n" // Missing tree.
                    "bad row\n";
    }
    auto catalog = load_dlc_catalog(root);
    assert(catalog.size() == 3 && catalog[0].index == 100 && catalog[2].index == 102);
    Ctx c{};
    call("_ZN2nn3aoc17CountAddOnContentEv", c); assert(c.x[0] == 3);
    int output[4] = {-1,-1,-1,-1};
    c = {}; c.x[0] = (u64)output; c.x[1] = 1; c.x[2] = 2;
    call("_ZN2nn3aoc16ListAddOnContentEPiii", c);
    assert(c.x[0] == 2 && output[0] == 101 && output[1] == 102 && output[2] == -1);
    for (int offset : {-1, 3, 999}) {
        c = {}; c.x[0] = (u64)output; c.x[1] = offset; c.x[2] = 4;
        call("_ZN2nn3aoc16ListAddOnContentEPiii", c); assert(c.x[0] == 0);
    }
    c = {}; c.x[2] = 4;
    call("_ZN2nn3aoc16ListAddOnContentEPiii", c); assert(c.x[0] == 0);
    c = {}; c.x[0] = (u64)"aoc"; c.x[1] = 999;
    call("_ZN2nn2fs17MountAddOnContentEPKciPvm", c); assert(c.x[0] != 0);
    for (const auto& entry : catalog) {
        u64 cache = ~0ull;
        c = {}; c.x[0] = (u64)&cache; c.x[1] = entry.index;
        call("_ZN2nn2fs31QueryMountAddOnContentCacheSizeEPmi", c); assert(c.x[0] == 0 && cache == 0x1000);
        c = {}; c.x[0] = (u64)"aoc"; c.x[1] = entry.index;
        call("_ZN2nn2fs17MountAddOnContentEPKciPvm", c); assert(c.x[0] == 0);
        auto it = fs::recursive_directory_iterator(entry.romfs);
        while (it != fs::recursive_directory_iterator{} && !it->is_regular_file()) ++it;
        assert(it != fs::recursive_directory_iterator{});
        auto path = it->path();
        auto guest = "aoc:/" + path.lexically_relative(entry.romfs).generic_string();
        std::ifstream input(path, std::ios::binary);
        char expected[128]{}; input.read(expected, sizeof expected); auto length = input.gcount();
        u64 handle = 0;
        c = {}; c.x[0] = (u64)&handle; c.x[1] = (u64)guest.c_str(); c.x[2] = 1;
        call("_ZN2nn2fs8OpenFileEPNS0_10FileHandleEPKci", c); assert(c.x[0] == 0 && handle);
        char actual[128]{}; u64 read = ~0ull;
        c = {}; c.x[0] = (u64)&read; c.x[1] = handle; c.x[3] = (u64)actual; c.x[4] = length;
        call("_ZN2nn2fs8ReadFileEPmNS0_10FileHandleElPvm", c);
        assert(c.x[0] == 0 && read == (u64)length && !std::memcmp(actual, expected, length));
        c = {}; c.x[0] = handle; call("_ZN2nn2fs9CloseFileENS0_10FileHandleE", c);
        c = {}; c.x[0] = (u64)&handle; c.x[1] = (u64)guest.c_str(); c.x[2] = 2;
        call("_ZN2nn2fs8OpenFileEPNS0_10FileHandleEPKci", c); assert(c.x[0] != 0);
        c = {}; c.x[0] = (u64)guest.c_str();
        call("_ZN2nn2fs10DeleteFileEPKc", c); assert(c.x[0] != 0 && fs::exists(path));
        c = {}; c.x[0] = (u64)"aoc:/must-not-exist";
        call("_ZN2nn2fs10CreateFileEPKcl", c); assert(c.x[0] != 0);
        c = {}; c.x[0] = (u64)&handle; c.x[1] = (u64)"aoc:/../receipt.json"; c.x[2] = 1;
        call("_ZN2nn2fs8OpenFileEPNS0_10FileHandleEPKci", c); assert(c.x[0] != 0);
        std::printf("DLC index %d: enumeration, mount and asset read passed\n", entry.index);
    }
    c = {}; c.x[0] = (u64)"aoc"; call("_ZN2nn2fs7UnmountEPKc", c);
    u64 handle = 0;
    c = {}; c.x[0] = (u64)&handle; c.x[1] = (u64)"aoc:/version.txt"; c.x[2] = 1;
    call("_ZN2nn2fs8OpenFileEPNS0_10FileHandleEPKci", c); assert(c.x[0] != 0);
    std::puts("DLC HLE enumeration and read-only mount tests passed");
}
