using System.Runtime.InteropServices;
using System.Windows.Forms;

// User-driven navigation stays inside this process, including its native pickers.
internal sealed class PadNavigation : IDisposable {
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] [return:MarshalAs(UnmanagedType.I1)] delegate bool Init(uint flags);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate void Update();
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate IntPtr Pads(out int count);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate void Free(IntPtr memory);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate IntPtr Open(uint id);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate void Close(IntPtr pad);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] [return:MarshalAs(UnmanagedType.I1)] delegate bool Connected(IntPtr pad);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] [return:MarshalAs(UnmanagedType.I1)] delegate bool Button(IntPtr pad,int button);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate short Axis(IntPtr pad,int axis);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window,out uint pid);
    [DllImport("user32.dll")] static extern uint SendInput(uint count,INPUT[] input,int size);
    [StructLayout(LayoutKind.Sequential)]struct KEYBOARD {public ushort key,scan;public uint flags,time;public UIntPtr extra;}
    [StructLayout(LayoutKind.Explicit,Size=32)]struct DATA {[FieldOffset(0)]public KEYBOARD keyboard;}
    [StructLayout(LayoutKind.Sequential)]struct INPUT {public uint type;public DATA data;}
    readonly System.Windows.Forms.Timer timer=new(){Interval=30};
    IntPtr library,pad;Update? update;Pads? pads;Free? free;Open? open;Close? close;Connected? connected;Button? button;Axis? axis;
    ushort previous;long nextRepeat;int ticks;
    T Get<T>(string name)where T:Delegate=>Marshal.GetDelegateForFunctionPointer<T>(NativeLibrary.GetExport(library,name));
    public PadNavigation(string install) {
        try {
            library=NativeLibrary.Load(Path.Combine(install,"tools","SDL3.dll"));
            if(!Get<Init>("SDL_InitSubSystem")(0x2000))return;
            update=Get<Update>("SDL_UpdateGamepads");pads=Get<Pads>("SDL_GetGamepads");free=Get<Free>("SDL_free");
            open=Get<Open>("SDL_OpenGamepad");close=Get<Close>("SDL_CloseGamepad");connected=Get<Connected>("SDL_GamepadConnected");
            button=Get<Button>("SDL_GetGamepadButton");axis=Get<Axis>("SDL_GetGamepadAxis");
            timer.Tick+=(_,_)=>Tick();timer.Start();
        }catch(DllNotFoundException){}catch(EntryPointNotFoundException){}
    }
    void Tick() {
        update!();if(pad!=IntPtr.Zero&&!connected!(pad)){close!(pad);pad=IntPtr.Zero;}
        if(pad==IntPtr.Zero&&ticks++%30==0){IntPtr ids=pads!(out int n);if(n>0)pad=open!((uint)Marshal.ReadInt32(ids));free!(ids);}
        GetWindowThreadProcessId(GetForegroundWindow(),out uint pid);
        if(pid!=Environment.ProcessId||pad==IntPtr.Zero){previous=0;return;}
        ushort key=button!(pad,0)?(ushort)0x0d:button(pad,1)||button(pad,4)?(ushort)0x1b:
            button(pad,9)||button(pad,10)?(ushort)9:button(pad,11)||axis!(pad,1)<-18000?(ushort)0x26:
            button(pad,12)||axis!(pad,1)>18000?(ushort)0x28:button(pad,13)||axis!(pad,0)<-18000?(ushort)0x25:
            button(pad,14)||axis!(pad,0)>18000?(ushort)0x27:(ushort)0;
        long now=Environment.TickCount64;
        if(key!=0&&(key!=previous||((key==9||key>=0x25&&key<=0x28)&&now>=nextRepeat))) {
            bool shift=key==9&&button(pad,9);var events=new List<INPUT>();
            INPUT Event(ushort value,bool up)=>new(){type=1,data=new DATA{keyboard=new KEYBOARD{key=value,flags=up?2u:0}}};
            if(shift)events.Add(Event(0x10,false));events.Add(Event(key,false));events.Add(Event(key,true));if(shift)events.Add(Event(0x10,true));
            SendInput((uint)events.Count,events.ToArray(),Marshal.SizeOf<INPUT>());
            nextRepeat=now+(key==previous?150:450);
        }
        previous=key;
    }
    public void Dispose(){timer.Stop();timer.Dispose();if(pad!=IntPtr.Zero)close?.Invoke(pad);}
}
