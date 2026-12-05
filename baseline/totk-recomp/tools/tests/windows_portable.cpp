#include "../../runtime/pc_bindings.h"
#include "../../runtime/portable_data.h"
#include "../../runtime/flat_settings.h"
#include <cassert>
#include <fstream>
#include <iostream>
int main(int argc,char** argv) {
    assert(argc==2);std::string root=argv[1];std::filesystem::create_directories(root);
    _putenv_s("RECOMPLAUNCHER_DATA","");_putenv_s("INKSPLASH_DATA","");
    assert(portable_data_root(root).empty());std::ofstream(root+"/portable.txt").close();
    assert(portable_data_root(root)==root+"/recompdata");
    _putenv_s("RECOMPLAUNCHER_DATA","explicit-data");assert(portable_data_root(root)=="explicit-data");
    _putenv_s("RECOMPLAUNCHER_DATA","");
    PcBindings keys;auto pressed=[](int key){return key==1||key=='P';};
    assert(keys.down("fire",pressed,true));assert(!keys.down("fire",pressed,false));
    keys.set("fire","P");assert(keys.down("fire",pressed,false));
    keys.set("fire","bad key");assert(keys.down("fire",pressed,false));
    assert(PcBindings::code("F12")==0x7b);assert(PcBindings::code("F13")==0);
    auto merged=merge_flat_settings("; comment\nunknown=x\nTOTK_FPS=60\nTOTK_MOUSE_SENS=3.7\nTOTK_FPS=30\n",{{"TOTK_FPS","90"}});
    assert(merged=="; comment\nunknown=x\nTOTK_FPS=90\nTOTK_MOUSE_SENS=3.7\nTOTK_FPS=90\n");
    std::cout<<"Portable paths, bindings and settings preservation passed\n";
}
