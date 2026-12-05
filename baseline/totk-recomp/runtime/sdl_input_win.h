#pragma once
// Optional SDL3 gamepad backend, loaded from the portable release. Legacy direct
// development runs keep XInput/raw HID when TOTK_SDL3 is not set.
struct WinSdlPad {
    HMODULE library=nullptr;void* pad=nullptr;std::mutex mutex;
    std::atomic<bool> available{false};std::atomic<unsigned> rumble_lo{0},rumble_hi{0};
    HostInput state{};
    bool (*init)(unsigned)=nullptr;void (*update)()=nullptr;
    unsigned* (*pads)(int*)=nullptr;void (*free_)(void*)=nullptr;
    void* (*open)(unsigned)=nullptr;void (*close)(void*)=nullptr;bool (*connected)(void*)=nullptr;
    bool (*button)(void*,int)=nullptr;short (*axis)(void*,int)=nullptr;
    bool (*sensor)(void*,int,float*,int)=nullptr;bool (*sensor_on)(void*,int,bool)=nullptr;
    bool (*rumble)(void*,unsigned short,unsigned short,unsigned)=nullptr;
    const char* (*name)(void*)=nullptr;
    template<class T>bool load(T& value,const char* name){value=(T)GetProcAddress(library,name);return value!=nullptr;}
    WinSdlPad() {
        const char* file=getenv("TOTK_SDL3");if(!file||!*file)return;
        std::wstring wide;int n=MultiByteToWideChar(CP_UTF8,0,file,-1,nullptr,0);wide.resize(n);
        MultiByteToWideChar(CP_UTF8,0,file,-1,wide.data(),n);library=LoadLibraryW(wide.c_str());if(!library)return;
        if(!load(init,"SDL_InitSubSystem")||!load(update,"SDL_UpdateGamepads")||!load(pads,"SDL_GetGamepads")||
           !load(free_,"SDL_free")||!load(open,"SDL_OpenGamepad")||!load(close,"SDL_CloseGamepad")||
           !load(connected,"SDL_GamepadConnected")||!load(button,"SDL_GetGamepadButton")||!load(axis,"SDL_GetGamepadAxis")||
           !load(sensor,"SDL_GetGamepadSensorData")||!load(sensor_on,"SDL_SetGamepadSensorEnabled")||
           !load(rumble,"SDL_RumbleGamepad")||!load(name,"SDL_GetGamepadName"))return;
        available=true;std::thread([this]{worker();}).detach();
    }
    static int pad_code(std::string key) {
        key.erase(std::remove_if(key.begin(),key.end(),[](unsigned char c){return std::isspace(c);}),key.end());
        std::transform(key.begin(),key.end(),key.begin(),[](unsigned char c){return std::toupper(c);});
        const char* names[]={"A","B","X","Y","BACK","GUIDE","START","LEFTSTICK","RIGHTSTICK","LB","RB","UP","DOWN","LEFT","RIGHT"};
        for(int i=0;i<15;i++)if(key==names[i])return i;
        if(key=="CROSS"||key=="SOUTH")return 0;if(key=="CIRCLE"||key=="EAST")return 1;
        if(key=="SQUARE"||key=="WEST")return 2;if(key=="TRIANGLE"||key=="NORTH")return 3;
        if(key=="LT")return 15;if(key=="RT")return 16;return -1;
    }
    void worker() {
        if(!init(0x2000)){available=false;return;} // SDL_INIT_GAMEPAD
        const char* actions[]={"a","b","x","y","ls","rs","l","r","zl","zr","plus","minus","left","up","right","down"};
        int mapping[]={1,0,3,2,7,8,9,10,15,16,6,4,13,11,14,12};
        if(const char* path=getenv("TOTK_BINDINGS_FILE")){
            std::ifstream f(std::filesystem::u8path(path));std::string line;
            while(std::getline(f,line)){auto eq=line.find('=');if(eq==std::string::npos)continue;
                auto key=line.substr(0,eq);key.erase(std::remove_if(key.begin(),key.end(),[](unsigned char c){return std::isspace(c);}),key.end());
                for(int i=0;i<16;i++)if(key==std::string("pad.")+actions[i]){int code=pad_code(line.substr(eq+1));if(code>=0)mapping[i]=code;}}
        }
        Fusion fusion{};auto last=std::chrono::steady_clock::now();unsigned old_lo=0,old_hi=0;unsigned tick=0,rumble_tick=0;
        for(;;){
            update();if(pad&&!connected(pad)){close(pad);pad=nullptr;g_hidpad[0].live=false;g_hidpad[0].has_imu=false;}
            if(!pad&&tick++%200==0){int count=0;unsigned* ids=pads(&count);if(ids&&count)pad=open(ids[0]);free_(ids);
                if(pad){sensor_on(pad,1,true);sensor_on(pad,2,true);reset_motion(&g_hidpad[0]);fusion=Fusion{};
                    g_hidpad[0].live=true;g_hidpad[0].kind=PadPro;printf("[hid] SDL3 gamepad: %s\n",name(pad));}}
            HostInput next{};
            if(pad){
                for(int i=0;i<16;i++){int code=mapping[i];bool on=code<15?button(pad,code):axis(pad,code==15?4:5)>3855;if(on)next.buttons|=1ull<<i;}
                auto val=[&](int a,bool flip){int v=axis(pad,a);if(flip)v=-v;return(SHORT)std::clamp(v,-32767,32767);};
                stick(val(0,false),val(1,true),7849,&next.lx,&next.ly);stick(val(2,false),val(3,true),8689,&next.rx,&next.ry);
                auto now=std::chrono::steady_clock::now();float dt=(float)std::chrono::duration<double>(now-last).count();last=now;
                float a[3],g[3];if(gyro_on()&&host_has_focus()&&sensor(pad,1,a,3)&&sensor(pad,2,g,3)){
                    float acc[]={-a[0]/9.80665f,a[2]/9.80665f,-a[1]/9.80665f};float gyro[]={g[0]/6.2831853f,-g[2]/6.2831853f,g[1]/6.2831853f};
                    motion_fuse(&g_hidpad[0],&fusion,acc,gyro,dt);
                }
                unsigned lo=rumble_lo,hi=rumble_hi;if(lo!=old_lo||hi!=old_hi||((lo||hi)&&++rumble_tick%100==0)){rumble(pad,(unsigned short)lo,(unsigned short)hi,1000);old_lo=lo;old_hi=hi;}
            }
            {std::lock_guard<std::mutex> lock(mutex);state=next;}Sleep(5);
        }
    }
    bool read(HostInput* out){if(!available)return false;std::lock_guard<std::mutex> lock(mutex);*out=state;return true;}
};
static WinSdlPad& win_sdl_pad(){static auto* pad=new WinSdlPad;return *pad;}
