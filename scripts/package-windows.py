"""Package a prebuilt Windows native program; player setup imports their own dump.

Use --source-build explicitly for the slower developer compiler bundle.
Original game images/assets, dumps, keys and saves are never packaged.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
import zipfile


def fetch(url, target):
    if not target.exists():
        print('Downloading packaging dependency:',url,flush=True)
        urllib.request.urlretrieve(url,target)
    return target


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--version',required=True)
    p.add_argument('--dotnet',default='dotnet')
    p.add_argument('--native-exe',type=Path,help='Already-built matching native inksplash3.exe')
    p.add_argument('--native-images',type=Path,help='Matching private img folder; only hashes are packaged')
    p.add_argument('--crt-dir',type=Path,help='Matching app-local Microsoft Visual C++ CRT DLLs')
    p.add_argument('--source-build',action='store_true',help='Developer compiler package instead of prebuilt player setup')
    p.add_argument('--opus-lib',type=Path)
    p.add_argument('--vulkan-sdk',type=Path)
    p.add_argument('--llvm',type=Path,help='Redistributable LLVM root with bin/ and lib/clang/')
    args=p.parse_args()
    repo=Path(__file__).resolve().parents[1]
    out=args.out.resolve()
    if out == repo or repo in out.parents:p.error('--out must be outside the source repository')
    if not args.version or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-' for c in args.version):p.error('Invalid version')
    release=out/f'Inksplash3-{args.version}-Windows-x64'
    if release.exists():p.error('Release directory already exists; choose a fresh output/version')
    if args.source_build:
        if not args.opus_lib or not args.opus_lib.is_file() or not args.vulkan_sdk or not args.llvm:p.error('Source builds require --opus-lib, --vulkan-sdk and --llvm')
    elif not all((args.native_exe and args.native_exe.is_file(),args.native_images and args.native_images.is_dir(),args.crt_dir and args.crt_dir.is_dir())):
        p.error('Player packages require --native-exe, --native-images and --crt-dir')
    out.mkdir(parents=True,exist_ok=True)
    cache=out/'packaging-cache';cache.mkdir(exist_ok=True)
    release.mkdir()
    env=os.environ.copy();env.update(DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',
        DOTNET_CLI_HOME=str(cache/'dotnet-home'),NUGET_PACKAGES=str(cache/'nuget'))
    subprocess.run([args.dotnet,'publish',str(repo/'scripts/launcher/Inksplash3.csproj'),'-c','Release',
        '-r','win-x64','--self-contained','true',f'-p:BaseIntermediateOutputPath={cache / "dotnet-obj"}{os.sep}',
        '-o',str(release)],env=env,check=True)
    # Exact source allowlist. The native executable below is a separate explicit input; never copy an entire work directory.
    source=release/'source'
    for name in ('scripts','baseline/totk-recomp/runtime','baseline/totk-recomp/tools',
                 'baseline/totk-recomp/third_party/opus/include','baseline/totk-recomp/third_party/rl-achievements'):
        shutil.copytree(repo/name,source/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc','obj','bin'))
    profile=json.loads((repo/'recomplauncher.json').read_text())
    if args.source_build:
        profile['prepare']['args'].append('--source-build')
        profile['prepare']['options']=[dict(id='portable_cpp',label='Portable C++ compiler libraries',
            note='Developer source build only; downloads headers/libraries without a system install.',os=['windows'],
            args=['--accept-msvc-license'],license=dict(name='Microsoft Visual Studio C++ license terms',url='https://visualstudio.microsoft.com/license-terms/'))]
    (release/'recomplauncher.json').write_text(json.dumps(profile,indent=2)+'\n')
    for name in ('README.md','STATUS.md'):shutil.copyfile(repo/name,release/name)
    shutil.copytree(repo/'docs',release/'docs')
    licenses=release/'licenses';licenses.mkdir()
    for name in ('LICENSE','COPYING'):
        if (repo/'baseline/totk-recomp'/name).exists():shutil.copyfile(repo/'baseline/totk-recomp'/name,licenses/f'runtime-{name}')
    python_zip=fetch('https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip',cache/'python-3.12.10-embed-amd64.zip')
    python=release/'tools/python';python.mkdir(parents=True)
    with zipfile.ZipFile(python_zip) as z:z.extractall(python)
    (python/'python312._pth').write_text('python312.zip\n.\n../../source/baseline/totk-recomp/tools/recomp\nimport site\n')
    # Embeddable Python ignores host site/PYTHONPATH; all libraries live in this release.
    wheels=cache/('wheels' if args.source_build else 'wheels-prebuilt');wheels.mkdir(exist_ok=True)
    subprocess.run([sys.executable,'-m','pip','download','--only-binary=:all:','--no-deps',
        '--platform','win_amd64','--python-version','312','--implementation','cp','--abi','cp312',
        '--dest',str(wheels),*(['capstone==5.0.9','zstandard==0.25.0','lz4==4.4.5','ninja==1.13.0'] if args.source_build else ['zstandard==0.25.0','lz4==4.4.5'])],check=True)
    if args.source_build:
        subprocess.run([sys.executable,'-m','pip','download','--only-binary=:all:',
            '--platform','win_amd64','--python-version','312','--implementation','cp','--abi','cp312',
            '--dest',str(wheels),'portablemsvc==0.3.0'],check=True)
    dependencies={}
    for wheel in sorted(wheels.glob('*.whl')):
        dependencies[wheel.name]=hashlib.sha256(wheel.read_bytes()).hexdigest()
        with zipfile.ZipFile(wheel) as z:z.extractall(python)
    if args.source_build:
        ninja=next(python.rglob('ninja.exe'))
        (release/'tools/bin').mkdir();shutil.copyfile(ninja,release/'tools/bin/ninja.exe')
        llvm=release/'tools/llvm';(llvm/'bin').mkdir(parents=True)
        for name in ('clang.exe','clang++.exe','lld-link.exe'):shutil.copyfile(args.llvm/'bin'/name,llvm/'bin'/name)
        for dll in (args.llvm/'bin').glob('*.dll'):shutil.copyfile(dll,llvm/'bin'/dll.name)
        shutil.copytree(args.llvm/'lib/clang',llvm/'lib/clang')
        llvm_notice=fetch('https://raw.githubusercontent.com/llvm/llvm-project/llvmorg-22.1.0/llvm/LICENSE.TXT',cache/'LLVM-LICENSE.txt')
        shutil.copyfile(llvm_notice,licenses/'LLVM-LICENSE.txt')
    sdl_zip=fetch('https://github.com/libsdl-org/SDL/releases/download/release-3.4.22/SDL3-3.4.22-win32-x64.zip',cache/'SDL3-3.4.22-win32-x64.zip')
    with zipfile.ZipFile(sdl_zip) as z:
        (release/'tools/SDL3.dll').write_bytes(z.read('SDL3.dll'))
        (licenses/'SDL3-LICENSE.txt').write_bytes(z.read('LICENSE.txt'))
    if args.source_build:
        (release/'tools/opus').mkdir();shutil.copyfile(args.opus_lib,release/'tools/opus/opus.lib')
    opus_license=fetch('https://raw.githubusercontent.com/xiph/opus/v1.5.2/COPYING',cache/'opus-COPYING')
    shutil.copyfile(opus_license,licenses/'opus-COPYING')
    if args.source_build:
        sdk=release/'tools/vulkan'
        shutil.copytree(args.vulkan_sdk/'Include',sdk/'Include')
        (sdk/'Lib').mkdir()
        for name in ('vulkan-1.lib','shaderc_combined.lib'):shutil.copyfile(args.vulkan_sdk/'Lib'/name,sdk/'Lib'/name)
    if args.vulkan_sdk:
        for path in args.vulkan_sdk.iterdir():
            if path.is_file() and ('license' in path.name.lower() or 'copyright' in path.name.lower()):shutil.copyfile(path,licenses/path.name)
        if (args.vulkan_sdk/'Licenses').is_dir():shutil.copytree(args.vulkan_sdk/'Licenses',licenses/'vulkan-sdk')
    if not args.source_build:
        sys.path.insert(0,str(repo/'scripts/launcher'))
        from setup import BUILD_IDS
        from native import digest, specification
        native=release/'native';native.mkdir()
        shutil.copyfile(args.native_exe,native/'inksplash3.exe')
        for file in args.crt_dir.glob('*.dll'):shutil.copyfile(file,native/file.name)
        images={}
        for module,expected in BUILD_IDS.items():
            info=json.loads((args.native_images/(module+'.json')).read_text())
            if info['build_id']!=expected:raise ValueError('Native image build does not match supported '+module)
            file=args.native_images/(module+'.bin')
            images[module]=dict(bytes=file.stat().st_size,sha256=digest(file))
        spec=dict(format=1,build_ids=BUILD_IDS,images=images,files={
            file.name:dict(bytes=file.stat().st_size,sha256=digest(file)) for file in sorted(native.iterdir())})
        (release/'native-build.json').write_text(json.dumps(spec,indent=2))
        specification(release,BUILD_IDS)
        (licenses/'Microsoft-CRT.txt').write_text('App-local Microsoft Visual C++ runtime files from the selected Visual Studio redist directory.\nMicrosoft license terms: https://visualstudio.microsoft.com/license-terms/\n')
    libhac=cache/'nuget/libhac/0.19.0'
    libhac_notice=fetch('https://licenses.nuget.org/MIT',cache/'LibHac-MIT.html')
    shutil.copyfile(libhac_notice,licenses/'LibHac-MIT.html')
    shutil.copyfile(libhac/'libhac.nuspec',licenses/'LibHac-copyright.nuspec')
    for path in libhac.rglob('*'):
        if path.is_file() and ('license' in path.name.lower() or 'copying' in path.name.lower()):
            shutil.copyfile(path,licenses/('LibHac-'+path.name))
    build_hash=hashlib.sha256();gen_hash=hashlib.sha256()
    for file in sorted(source.rglob('*')):
        if not file.is_file():continue
        rel=file.relative_to(source).as_posix();raw=file.read_bytes()
        build_hash.update(rel.encode());build_hash.update(raw)
        if rel in ('baseline/totk-recomp/tools/recomp/gen.py','baseline/totk-recomp/tools/nso.py','baseline/totk-recomp/tools/funcs.py'):
            gen_hash.update(rel.encode());gen_hash.update(raw)
    if (release/'native-build.json').is_file():build_hash.update((release/'native-build.json').read_bytes())
    (release/'release-build.txt').write_text(build_hash.hexdigest())
    (release/'generation-build.txt').write_text(gen_hash.hexdigest())
    (release/'packaging-dependencies.json').write_text(json.dumps(dependencies,indent=2))
    subprocess.run([str(python/'python.exe'),'-I','-c',
        ('import capstone,zstandard,lz4.block,portablemsvc.controller; from pymsi.msi import Msi; from pymsi.package import Package; from importlib.metadata import version; assert version("capstone")=="5.0.9"' if args.source_build else 'import zstandard,lz4.block')],check=True)
    archive=out/(release.name+'.zip')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for file in sorted(release.rglob('*')):
            if file.is_file():z.write(file,file.relative_to(release))
    with archive.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    archive.with_suffix('.zip.sha256').write_text(f'{digest}  {archive.name}\n')
    print(f'Portable release: {archive}\nSHA256: {digest}',flush=True)


if __name__=='__main__':main()
