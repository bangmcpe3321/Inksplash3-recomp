#pragma once
#include <cstdlib>
#include <filesystem>
#include <string>
inline std::string portable_data_root(const std::string& executable_directory) {
    for(const char* key:{"RECOMPLAUNCHER_DATA","INKSPLASH_DATA"})
        if(const char* value=std::getenv(key);value&&*value)return value;
    std::error_code error;
    if(std::filesystem::is_regular_file(std::filesystem::u8path(executable_directory)/"portable.txt",error))
        return executable_directory+"/recompdata";
    return {};
}
