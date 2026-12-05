#pragma once
#include <algorithm>
#include <cctype>
#include <fstream>
#include <filesystem>
#include <string>
#include <unordered_map>
#include <vector>

struct PcBindings {
    std::unordered_map<std::string,std::vector<int>> keys;
    static int code(std::string value) {
        value.erase(std::remove_if(value.begin(),value.end(),[](unsigned char c){return std::isspace(c);}),value.end());
        std::transform(value.begin(),value.end(),value.begin(),[](unsigned char c){return std::toupper(c);});
        if(value.size()==1 && std::isalnum((unsigned char)value[0]))return value[0];
        if(value=="SPACE")return 0x20;if(value=="SHIFT")return 0x10;if(value=="CTRL"||value=="CONTROL")return 0x11;
        if(value=="ALT")return 0x12;if(value=="ESCAPE")return 0x1b;if(value=="RETURN"||value=="ENTER")return 0x0d;
        if(value=="TAB")return 9;if(value=="BACKSPACE")return 8;
        if(value=="MOUSELEFT")return 1;if(value=="MOUSERIGHT")return 2;if(value=="MOUSEMIDDLE")return 4;
        if(value=="MOUSE4")return 5;if(value=="MOUSE5")return 6;
        if(value=="LEFT")return 0x25;if(value=="UP")return 0x26;if(value=="RIGHT")return 0x27;if(value=="DOWN")return 0x28;
        if(value.size()>=2 && value[0]=='F') {int n=0;for(size_t i=1;i<value.size();i++){if(!std::isdigit((unsigned char)value[i]))return 0;n=n*10+value[i]-'0';}if(n>=1&&n<=12)return 0x6f+n;}
        return 0;
    }
    void set(const std::string& action,const std::string& value) {
        std::vector<int> result;size_t at=0;
        while(at<=value.size()){size_t end=value.find('|',at);if(end==std::string::npos)end=value.size();
            int key=code(value.substr(at,end-at));if(key)result.push_back(key);if(end==value.size())break;at=end+1;}
        if(!result.empty())keys[action]=std::move(result);
    }
    PcBindings(const char* path=nullptr) {
        for(auto pair:{std::pair{"forward","W"},{"back","S"},{"left","A"},{"right","D"},{"fire","Mouse Left"},
            {"swim","Mouse Right|Shift"},{"jump","Space"},{"bomb","F"},{"confirm","E|Return"},{"camera_reset","Y"},
            {"menu","Escape"},{"map","M"},{"special","G"},{"sub","Q"},{"camera_left","J"},{"camera_right","L"},{"camera_up","I"},{"camera_down","K"}})set(pair.first,pair.second);
        if(!path||!*path)return;std::ifstream input(std::filesystem::u8path(path));std::string line;
        while(std::getline(input,line)){auto eq=line.find('=');if(eq==std::string::npos||line.rfind("key.",0)!=0)continue;
            auto action=line.substr(4,eq-4);while(!action.empty()&&std::isspace((unsigned char)action.back()))action.pop_back();
            if(keys.count(action))set(action,line.substr(eq+1));}
    }
    template<class Down>bool down(const char* action,Down pressed,bool mouse_captured=true)const {
        auto found=keys.find(action);if(found==keys.end())return false;
        for(int key:found->second)if((mouse_captured||key>6)&&pressed(key))return true;
        return false;
    }
};
