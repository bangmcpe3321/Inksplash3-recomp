"""Portable preparation and launch, used only by the release entry point."""
import argparse
import contextlib
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import re
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nup import Nup
from settings import ensure_defaults, apply_settings
from toolchain import toolchain_args, runtime_environment
import native

APP = 0x0100c2500fc20000
BUILD_IDS = {'main': '6cbb16698653e1af3c3a7602164819bb3750866b000000000000000000000000',
             'sdk': '6a0a2600867712cd6f6c4dec53ae0d9ce80db08a000000000000000000000000'}


def progress(fraction, message):
    print(f'progress {fraction:g} {message}', flush=True)


def wrong(slot, message):
    raise ValueError(f'wrong-input {slot} {message}')


def validate_copy(root):
    for module, expected in BUILD_IDS.items():
        file = root/'exefs'/module
        if not file.is_file(): wrong('game', f'Missing exefs/{module}. Choose a complete v12.0.0 dump.')
        with file.open('rb') as f: header = f.read(96)
        if len(header) != 96 or header[:4] != b'NSO0' or header[64:96].hex() != expected:
            wrong('game', f'The {module} build does not match Splatoon 3 v12.0.0.')
    if not (root/'romfs/Pack/Params.pack.zs').is_file():
        wrong('game', 'Missing RomFS Pack/Params.pack.zs. Supply the complete merged game.')


def copy_tree(source, target):
    if source.is_symlink() or source.is_junction(): raise ValueError('Extracted dumps must not contain links')
    target.mkdir(parents=True, exist_ok=True)
    for child in source.iterdir():
        if child.is_symlink() or child.is_junction(): raise ValueError('Extracted dumps must not contain links')
        if child.is_dir(): copy_tree(child, target/child.name)
        else: shutil.copyfile(child, target/child.name)


def import_nup(path, target, addon_only=False):
    reader = Nup(path)
    if not addon_only:
        programs = [p for p in reader.packages if p['kind'] in (0, 1) and p['title'] in (APP, APP+0x800)]
        if not programs: wrong('game', 'The NUP contains no Splatoon 3 program.')
        # NUP updates contain full trees; overlay base first when both are present.
        for p in sorted(programs, key=lambda p: (p['kind'], p['version'])):
            reader.extract(p, target, lambda _: heartbeat(.15, 'Extracting your NUP'))
    catalog = {}
    for p in reader.packages:
        if p['kind'] != 2: continue
        index = p['title']-APP-0x1000
        if index not in (100,101,102): wrong('game', 'NUP contains an unsupported add-on title.')
        if index in catalog and catalog[index]['version'] >= p['version']: continue
        reader.extract(p, target/'dlc'/str(index), lambda _: heartbeat(.2, 'Extracting NUP add-ons'))
        catalog[index] = p
    (target/'dlc').mkdir(exist_ok=True)
    (target/'dlc/installed.tsv').write_text('Inksplash3-DLC-1\n'+''.join(
        f"{index} {p['title']:016x} {p['version']}\n" for index,p in sorted(catalog.items())),encoding='ascii')


_heartbeat_at = 0
def heartbeat(fraction, message):
    global _heartbeat_at
    now = time.monotonic()
    if now-_heartbeat_at > 10: progress(fraction,message); _heartbeat_at = now


def run(command, env=None, compile_progress=False):
    # No shell, no path concatenation; progress keeps long compiler jobs observable.
    with subprocess.Popen(list(map(str, command)), env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, encoding='utf-8', errors='replace') as process:
        started=time.monotonic();stop=threading.Event();issues=[];monitor=None
        if compile_progress and os.name=='nt':
            monitor=threading.Thread(target=watch_build_memory,args=(process,stop,issues),daemon=True);monitor.start()
        try:
            for line in process.stdout:
                print(line, end='', flush=True)
                match=re.match(r'\[(\d+)/(\d+)\]',line) if compile_progress else None
                if match:
                    done,total=map(int,match.groups());elapsed=time.monotonic()-started
                    eta=elapsed*(total-done)/max(1,done)
                    progress(.6+.39*done/max(1,total),f'Compiling {done}/{total}; estimated {eta/60:.1f} minutes left')
            code = process.wait()
        finally:
            stop.set()
            if monitor:monitor.join()
        if issues:raise RuntimeError(issues[0])
    if code: raise RuntimeError(f'The setup tool stopped with code {code}. See the preceding error.')


@contextlib.contextmanager
def operation_lock(data):
    import msvcrt
    # OS releases this lock even when RecompLauncher kills the entire process tree.
    with (data/'operation.lock').open('a+b') as f:
        f.seek(0); f.write(b'0'); f.flush(); f.seek(0)
        try: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError: raise RuntimeError('Another setup or game session is using this data folder.')
        try: yield
        finally: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def fingerprint(install):
    # Source/build compatibility is independent of player settings and input choices.
    return (install/'release-build.txt').read_text().strip()


def picked_inputs(args):
    return {k:str(Path(getattr(args,k)).resolve()) for k in ('game','update','dlc1','dlc2','dlc3') if getattr(args,k)}


def write_receipt(path,value):
    pending=path.with_name(path.name+'.tmp')
    pending.write_text(json.dumps(value,indent=2));os.replace(pending,path)


def copy_signature(content):
    result={}
    for module in BUILD_IDS:
        with (content/'exefs'/module).open('rb') as f:result[module]=hashlib.file_digest(f,'sha256').hexdigest()
    return result


def available_memory():
    available=0
    if os.name=='nt':
        import ctypes
        class Memory(ctypes.Structure):
            _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(key,ctypes.c_ulonglong) for key in
                ('total','available','page_total','page_available','virtual_total','virtual_available','extended')]
        memory=Memory();memory.length=ctypes.sizeof(memory)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):available=memory.available
    return available


def watch_build_memory(process,stop,issues):
    while not stop.wait(.5):
        free=available_memory()
        if free and free<2*1024**3 and process.poll() is None:
            issues.append('Compilation stopped below 2 GiB free RAM. Completed objects are retained; close other apps and retry setup.')
            # This PID belongs to the exact child created by run(), never another
            # build or game. Kill its tree so Ninja/Clang cannot remain orphaned.
            taskkill=Path(os.environ['SystemRoot'])/'System32/taskkill.exe'
            subprocess.run([str(taskkill),'/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
            return


def worker_limits():
    """Leave at least 3 GiB for the OS/apps; bound memory-heavy Clang workers."""
    available=available_memory()
    budget=max(1,(available-3*1024**3)//(1536*1024**2)) if available else 1
    lift=min(4,max(1,(os.cpu_count() or 2)//2),budget)
    compile_jobs=lift
    return lift,compile_jobs


def prepare(args, install, data):
    content = data/'game'; build = data/'cache/build'; receipt = data/'prepared.json'
    version = fingerprint(install)
    inputs = picked_inputs(args)
    identities = {}
    for key,value in inputs.items():
        path = Path(value)
        if (data.is_relative_to(path) or any(path.is_relative_to(data/name)
                for name in ('importing','game.previous','cache')) or path == data/'prepared.json'):
            wrong(key,'Choose a copy outside this setup scratch/cache folder.')
        if not path.exists(): wrong(key, 'This path no longer exists. Choose your copy again.')
        info = path.stat()
        # Only the first setup imports/hashes content. Play never walks the asset tree.
        identities[key] = [value, info.st_size, info.st_mtime_ns]
    try: previous = json.loads(receipt.read_text()) if receipt.is_file() else {}
    except (ValueError,OSError): previous = {}
    unchanged = (all(previous.get('inputs',{}).get(k)==v for k,v in identities.items())
                 if not args.game else identities == previous.get('inputs'))
    done = [content/'exefs/main',content/'exefs/sdk',content/'romfs/Pack/Params.pack.zs',
            build/'build-vk/inksplash3.exe',build/'img/main.bin',build/'img/main.json',
            build/'img/sdk.bin',build/'img/sdk.json']
    if previous.get('build') == version and unchanged and all(p.is_file() for p in done):
        progress(1,'Already built'); return
    imported=data/'imported.json'
    try: import_record=json.loads(imported.read_text()) if imported.is_file() else {}
    except (OSError,ValueError):import_record={}
    imported_inputs=import_record.get('inputs',{})
    same_import=bool(import_record) and (identities==imported_inputs if args.game else
        all(imported_inputs.get(k)==v for k,v in identities.items()))
    if same_import:
        try:same_import=import_record.get('modules')==copy_signature(content)
        except OSError:same_import=False
    for key in ('prod_keys','title_keys'):
        value=getattr(args,key,None)
        if value and any(Path(value).resolve().is_relative_to(data/name) for name in ('importing','game.previous','cache')):
            wrong(key.split('_')[0],'Choose the keys outside this setup scratch/cache folder.')
    source_build=getattr(args,'source_build',False)
    bundle=None if source_build else native.specification(install,BUILD_IDS)
    compiler_args=toolchain_args(install,data,getattr(args,'accept_msvc_license',False)) if source_build else []
    receipt.unlink(missing_ok=True)
    # A cancelled extraction has no published receipt. Retain the previous content
    # until replacement content is complete, and recover only our known scratch path.
    stage = data/'importing'
    if stage.exists(): shutil.rmtree(stage)
    if inputs and (not (unchanged or same_import) or not content.exists()):
        try:previous_modules=copy_signature(content)
        except OSError:previous_modules=None
        stage.mkdir()
        game = Path(args.game) if args.game else None
        if not game: wrong('game','Choose your game again to change its add-ons.')
        progress(.05,'Checking your copy')
        if game.is_dir():
            validate_copy(game)
            for name in ('exefs','romfs'): copy_tree(game/name,stage/name)
        elif game.suffix.lower() == '.nup': import_nup(game,stage)
        else:
            if not args.update: wrong('update','Choose the full v12.0.0 update NSP.')
            encrypted(args,install,stage,inputs)
        if game.is_dir() or game.suffix.lower() == '.nup':
            addons = {k:v for k,v in inputs.items() if k.startswith('dlc')}
            if addons: encrypted(args,install,stage,addons,addon_only=True)
        validate_copy(stage)
        new_modules=copy_signature(stage)
        old = data/'game.previous'
        if old.exists(): shutil.rmtree(old)
        if content.exists(): content.rename(old)
        stage.rename(content)
        if old.exists(): shutil.rmtree(old)
        write_receipt(imported,dict(inputs=identities,modules=new_modules))
        imported_inputs=identities
        # A different container path or DLC selection does not change executable
        # code. Keep the expensive lift/objects when both NSOs are byte-identical.
        if previous_modules!=new_modules and build.exists(): shutil.rmtree(build)
    elif not content.exists(): wrong('game','Choose your .nup or extracted v12.0.0 copy for the first setup.')
    validate_copy(content)
    build.mkdir(parents=True,exist_ok=True)
    source = install/'source'
    if not source_build:
        native.prepare(install,content,build,bundle,run,progress)
        if not all(p.is_file() for p in done):raise RuntimeError('Native preparation finished without its required files.')
        saved_inputs=identities if args.game else {**imported_inputs,**previous.get('inputs',{}),**identities}
        write_receipt(receipt,dict(build=version,inputs=saved_inputs))
        progress(1,'Ready to play; no C++ compilation was needed')
        return
    env = os.environ.copy()
    env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',RECOMPLAUNCHER_DATA=str(data))
    env['PATH'] = str(install/'tools/python')+os.pathsep+str(install/'tools/bin')+os.pathsep+env.get('PATH','')
    # Generation changes get a fresh directory. Runtime-only updates reuse the lift.
    gen_version = (install/'generation-build.txt').read_text().strip()
    generation = build/'generation.txt'
    lift_jobs,compile_jobs=worker_limits()
    if not generation.is_file() or generation.read_text() != gen_version:
        if not (build/'.lift-publishing.json').is_file():
            for name in ('img','funcs','gen'):
                if (build/name).exists(): shutil.rmtree(build/name)
        progress(.35,f'Lifting executable files with {lift_jobs} workers; completed files resume after cancellation')
        run([sys.executable,source/'scripts/gen-windows.py','--work',build,'--exefs',content/'exefs',
             '--jobs',str(lift_jobs),'--resume'],env)
        generation.write_text(gen_version)
    opus = build/'deps/opus-install/lib/opus.lib'; opus.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(install/'tools/opus/opus.lib',opus)
    progress(.6,'Compiling the private build; keep this window open')
    run(['powershell.exe','-NoProfile','-File',source/'scripts/build-windows.ps1','-WorkDir',build,
         '-VulkanSDK',install/'tools/vulkan','-Jobs',str(compile_jobs),'-GenJobs',str(compile_jobs),*compiler_args],env,compile_progress=True)
    if not all(p.is_file() for p in done): raise RuntimeError('Build completed without its required files.')
    saved_inputs=identities if args.game else {**imported_inputs,**previous.get('inputs',{}),**identities}
    pending=data/'prepared.json.tmp'
    pending.write_text(json.dumps(dict(build=version,inputs=saved_inputs),indent=2))
    os.replace(pending,receipt)
    progress(1,'Ready to play')


def encrypted(args, install, stage, inputs, addon_only=False):
    for option,slot in (('prod_keys','prod'),('title_keys','title')):
        if not getattr(args,option): wrong(slot,'Choose the keys file dumped from your own console.')
    command = [install/'Inksplash3.exe','--import-content',f'--out={stage}',
               f'--prod-keys={args.prod_keys}',f'--title-keys={args.title_keys}']
    if addon_only: command.append('--addons-only')
    command.extend(f'--{key}={value}' for key,value in inputs.items())
    run(command)


def launch(data):
    build = data/'cache/build'; content = data/'game'
    if not (data/'prepared.json').is_file():
        raise RuntimeError('Set up your copy in RecompLauncher, or run Inksplash3.exe --prepare --game=PATH first.')
    run_dir = data/'cache/runtime'; run_dir.mkdir(parents=True,exist_ok=True)
    logs = data/'logs';logs.mkdir(exist_ok=True)
    for old in sorted(logs.glob('game-*.log'),key=lambda p:p.stat().st_mtime,reverse=True)[9:]:old.unlink()
    env = {k:v for k,v in os.environ.items() if not k.startswith(('TOTK_','LARECOMP_'))}
    env.update(TOTK_IMG=str(build/'img'),TOTK_ROMFS=str(content/'romfs'),TOTK_DLC=str(content/'dlc'),
        TOTK_USERDATA=str(data/'userdata'),TOTK_SETTINGS_FILE=str(data/'recomp_settings.ini'),
        TOTK_LIFT_ALL='1',TOTK_NO_OVERLAY='1',TOTK_SKIP_OPENING='0',TOTK_PC_INPUT='1',TOTK_DYNRES='0',
        LARECOMP_VK_PROF='1',TOTK_PRECOMPILE_ARCHIVE='0')
    env['RECOMPLAUNCHER_DATA']=str(data)
    ensure_defaults(data)
    apply_settings(env,data)
    runtime_environment(env,data)
    sdl=Path(os.environ.get('INKSPLASH_INSTALL',data.parent))/'tools/SDL3.dll'
    if sdl.is_file():env['TOTK_SDL3']=str(sdl)
    # Data paths are set before native static initializers run; native direct launches
    # retain their original defaults. Relative shader/debug writes stay in cache/runtime.
    log = logs/f'game-{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.log'
    with log.open('x',encoding='utf-8') as output:
        with subprocess.Popen([str(build/'build-vk/inksplash3.exe')],cwd=run_dir,env=env,
                              stdout=output,stderr=subprocess.STDOUT) as child:
            return child.wait()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--data',type=Path)
    parser.add_argument('--init-settings',action='store_true')
    parser.add_argument('--skip-tutorial',action='store_true',help='back up this save and skip the opening tutorial; the game must be closed')
    parser.add_argument('--prepare-shaders',action='store_true',help='prepare local shader assets and recorded pipelines without starting gameplay')
    parser.add_argument('--verify-shaders',action='store_true',help='rescan assets and recheck shader builds instead of trusting the completion record')
    parser.add_argument('--accept-msvc-license',action='store_true')
    parser.add_argument('--source-build',action='store_true',help='developer-only: lift and compile locally instead of using the prebuilt native program')
    for name in ('game','update','prod-keys','title-keys','dlc1','dlc2','dlc3'):parser.add_argument('--'+name)
    args=parser.parse_args()
    if sum((args.skip_tutorial,args.prepare,args.init_settings,args.prepare_shaders)) > 1:parser.error('Choose only one setup, save or shader action')
    if args.verify_shaders and not args.prepare_shaders:parser.error('--verify-shaders requires --prepare-shaders')
    install=Path(os.environ.get('INKSPLASH_INSTALL',Path(__file__).resolve().parents[2])).resolve()
    data=(args.data or Path(os.environ.get('RECOMPLAUNCHER_DATA',install/'recompdata'))).resolve()
    if os.name != 'nt': raise RuntimeError('This release supports native Windows x64 only. Linux, Proton and Steam Deck are untested.')
    data.mkdir(parents=True,exist_ok=True)
    if args.init_settings:ensure_defaults(data);return 0
    with operation_lock(data):
        if args.prepare_shaders:
            import shader_prepare
            shader_prepare.prepare(install,data,progress,workers=worker_limits()[1],verify=args.verify_shaders);return 0
        if args.skip_tutorial:
            import tutorial
            tutorial.skip(data);return 0
        if args.prepare:prepare(args,install,data);return 0
        return launch(data)


if __name__ == '__main__':
    try: sys.exit(main())
    except (OSError,ValueError,RuntimeError) as error:
        print(str(error),file=sys.stderr,flush=True);sys.exit(1)
