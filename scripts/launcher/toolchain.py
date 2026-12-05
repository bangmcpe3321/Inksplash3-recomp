"""Private compiler support. No administrator, registry or global PATH changes."""
import os
import json
import subprocess
from pathlib import Path


def portable_spec(portable):
    file=Path(portable)/'env.json'
    spec=json.loads(file.read_text(encoding='utf-8-sig'))
    # The installer emits absolute paths. Keep its environment relocatable with
    # the player's data folder; no registry or machine environment is changed.
    changed=False
    for key in ('PATH','INCLUDE','LIB','LIBPATH'):
        values=[]
        for value in spec.get(key,[]):
            path=Path(value)
            if path.is_absolute() and path.is_relative_to(portable):
                value=str(path.relative_to(portable));changed=True
            values.append(value)
        spec[key]=values
    if changed:
        pending=file.with_suffix('.json.tmp');pending.write_text(json.dumps(spec,indent=2),encoding='utf-8');os.replace(pending,file)
    return spec


def runtime_environment(env,data):
    portable=Path(data)/'cache/toolchain/msvc'
    if (portable/'env.json').is_file():
        spec=portable_spec(portable)
        paths=[str(Path(p) if Path(p).is_absolute() else portable/p) for p in spec.get('PATH',[])]
        # Includes the SDK's private CRT DLL folders needed by the built game.
        env['PATH']=os.pathsep.join([*paths,env.get('PATH','')])


def toolchain_args(install,data,accepted=False):
    install=Path(install);data=Path(data)
    llvm=install/'tools/llvm'
    portable=data/'cache/toolchain/msvc'
    if (portable/'env.json').is_file():
        portable_spec(portable)
        if not (llvm/'bin/clang++.exe').is_file():raise RuntimeError('The release is missing its bundled LLVM compiler.')
        return ['-NativeToolchain',str(portable),'-ClangRoot',str(llvm)]
    vswhere=Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'Microsoft Visual Studio/Installer/vswhere.exe'
    usable_vs = vswhere.is_file() and subprocess.run(
        [str(vswhere),'-latest','-products','*','-requires','Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-property','installationPath'],
        capture_output=True,text=True,check=False).stdout.strip()
    if usable_vs:
        return ['-ClangRoot',str(llvm)] if (llvm/'bin/clang++.exe').is_file() else []
    if not accepted:
        raise RuntimeError('No C++ toolchain is installed. Enable the portable C++ toolchain option and review its Microsoft license, or install Visual Studio C++ tools.')
    if not (llvm/'bin/clang++.exe').is_file():raise RuntimeError('This release is missing its portable LLVM compiler. Extract the complete release.')
    cache=data/'cache/toolchain'
    for name,relative in {'CACHE':'downloads','DATA':'state','CONFIG':'config','TEMP':'temp'}.items():
        path=cache/relative;path.mkdir(parents=True,exist_ok=True);os.environ['PORTABLEMSVC_'+name]=str(path)
    os.environ['PORTABLEMSVC_MSI_EXTRACTOR']='pymsi' # Pure extraction, never msiexec/installers.
    print('progress 0.02 Downloading licensed Microsoft C++ headers and libraries into this game folder',flush=True)
    from portablemsvc.controller import install_msvc
    install_msvc(host='x64',targets=['x64'],output_dir=portable,accept_license=True)
    if not (portable/'env.json').is_file():raise RuntimeError('The portable compiler environment did not finish. Run setup again to resume.')
    portable_spec(portable)
    return ['-NativeToolchain',str(portable),'-ClangRoot',str(llvm)]
