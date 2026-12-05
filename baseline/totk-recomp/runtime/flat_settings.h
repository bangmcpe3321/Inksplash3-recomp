#pragma once
#include <sstream>
#include <string>
#include <unordered_map>
inline std::string merge_flat_settings(const std::string& original,const std::unordered_map<std::string,std::string>& values) {
    auto remaining=values;std::istringstream input(original);std::string line,out;
    while(std::getline(input,line)){
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        auto eq=line.find('=');std::string key=eq==std::string::npos?"":line.substr(0,eq);
        if(auto value=values.find(key);value!=values.end()){line=key+"="+value->second;remaining.erase(key);}
        out+=line+"\n";
    }
    for(auto& value:remaining)out+=value.first+"="+value.second+"\n";
    return out;
}
