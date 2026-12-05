#pragma once
#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

// Written only after the importer verifies the CNMT, content hash and RomFS.
// No directory-name guessing: absent/incomplete installs advertise no ownership.
struct DlcEntry { int index; uint32_t version; std::string romfs; };
inline std::vector<DlcEntry> load_dlc_catalog(const std::string& root) {
    namespace fs = std::filesystem;
    std::vector<DlcEntry> entries;
    std::ifstream manifest(fs::u8path(root) / "installed.tsv");
    std::string line;
    if (!std::getline(manifest, line) || line != "Inksplash3-DLC-1") return entries;
    while (std::getline(manifest, line)) {
        std::istringstream row(line);
        int index; uint64_t title, version; std::string extra;
        if (!(row >> std::dec >> index >> std::hex >> title >> std::dec >> version) ||
            (row >> extra) || index < 0 || index > 4095 || version > UINT32_MAX ||
            title != 0x0100c2500fc21000ull + (uint64_t)index) continue;
        fs::path romfs = fs::u8path(root) / std::to_string(index) / "romfs";
        std::error_code ec;
        if (!fs::is_directory(romfs, ec) || fs::is_empty(romfs, ec) || ec) continue;
        if (std::any_of(entries.begin(), entries.end(), [=](const DlcEntry& e) { return e.index == index; })) continue;
        auto path = romfs.u8string();
        entries.push_back({index, (uint32_t)version, std::string(path.begin(), path.end())});
    }
    std::sort(entries.begin(), entries.end(), [](const auto& a, const auto& b) { return a.index < b.index; });
    return entries;
}
