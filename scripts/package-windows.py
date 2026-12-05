"""Build the portable Windows release, containing tools/source but no game data.

Packaging downloads the Python runtime and wheels. First player setup is offline.
Requires a .NET 8 SDK, the project's built Opus library, and a Vulkan SDK.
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
    p.add_argument('--opus-lib',type=Path,required=True)
    p.add_argument('--vulkan-sdk',type=Path,required=True)
    args=p.parse_args()
    repo=Path(__file__).resolve().parents[1]
    out=args.out.resolve()
    if out == repo or repo in out.parents:p.error('--out must be outside the source repository')
    if not args.version or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-' for c in args.version):p.error('Invalid version')
    release=out/f'Inksplash3-{args.version}-Windows-x64'
    if release.exists():p.error('Release directory already exists; choose a fresh output/version')
    if not args.opus_lib.is_file():p.error('Missing built Opus library')
    out.mkdir(parents=True,exist_ok=True)
    cache=out/'packaging-cache';cache.mkdir(exist_ok=True)
    release.mkdir()
    env=os.environ.copy();env.update(DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',
        DOTNET_CLI_HOME=str(cache/'dotnet-home'),NUGET_PACKAGES=str(cache/'nuget'))
    subprocess.run([args.dotnet,'publish',str(repo/'scripts/launcher/Inksplash3.csproj'),'-c','Release',
        '-r','win-x64','--self-contained','true',f'-p:BaseIntermediateOutputPath={cache / "dotnet-obj"}{os.sep}',
        '-o',str(release)],env=env,check=True)
    # Exact allowlist: never copy a work directory, executable, img, lift, save or key.
    source=release/'source'
    for name in ('scripts','baseline/totk-recomp/runtime','baseline/totk-recomp/tools',
                 'baseline/totk-recomp/third_party/opus/include'):
        shutil.copytree(repo/name,source/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc','obj','bin'))
    shutil.copyfile(repo/'recomplauncher.json',release/'recomplauncher.json')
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
    wheels=cache/'wheels';wheels.mkdir(exist_ok=True)
    subprocess.run([sys.executable,'-m','pip','download','--only-binary=:all:','--no-deps',
        '--platform','win_amd64','--python-version','312','--implementation','cp','--abi','cp312',
        '--dest',str(wheels),'capstone==5.0.9','zstandard==0.25.0','lz4==4.4.5','ninja==1.13.0'],check=True)
    dependencies={}
    for wheel in sorted(wheels.glob('*.whl')):
        dependencies[wheel.name]=hashlib.sha256(wheel.read_bytes()).hexdigest()
        with zipfile.ZipFile(wheel) as z:z.extractall(python)
    ninja=next(python.rglob('ninja.exe'))
    (release/'tools/bin').mkdir();shutil.copyfile(ninja,release/'tools/bin/ninja.exe')
    (release/'tools/opus').mkdir();shutil.copyfile(args.opus_lib,release/'tools/opus/opus.lib')
    opus_license=fetch('https://raw.githubusercontent.com/xiph/opus/v1.5.2/COPYING',cache/'opus-COPYING')
    shutil.copyfile(opus_license,licenses/'opus-COPYING')
    sdk=release/'tools/vulkan'
    shutil.copytree(args.vulkan_sdk/'Include',sdk/'Include')
    (sdk/'Lib').mkdir()
    for name in ('vulkan-1.lib','shaderc_combined.lib'):shutil.copyfile(args.vulkan_sdk/'Lib'/name,sdk/'Lib'/name)
    # Keep the SDK's notices with its headers/static libraries.
    for path in args.vulkan_sdk.iterdir():
        if path.is_file() and ('license' in path.name.lower() or 'copyright' in path.name.lower()):shutil.copyfile(path,licenses/path.name)
    if (args.vulkan_sdk/'Licenses').is_dir():shutil.copytree(args.vulkan_sdk/'Licenses',licenses/'vulkan-sdk')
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
        if '/tools/recomp/' in '/'+rel or rel.endswith(('tools/nso.py','tools/funcs.py')):
            gen_hash.update(rel.encode());gen_hash.update(raw)
    (release/'release-build.txt').write_text(build_hash.hexdigest())
    (release/'generation-build.txt').write_text(gen_hash.hexdigest())
    (release/'packaging-dependencies.json').write_text(json.dumps(dependencies,indent=2))
    subprocess.run([str(python/'python.exe'),'-I','-c',
        'import capstone,zstandard,lz4.block; from importlib.metadata import version; assert version("capstone")=="5.0.9"'],check=True)
    archive=out/(release.name+'.zip')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for file in sorted(release.rglob('*')):
            if file.is_file():z.write(file,file.relative_to(release))
    with archive.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    archive.with_suffix('.zip.sha256').write_text(f'{digest}  {archive.name}\n')
    print(f'Portable release: {archive}\nSHA256: {digest}',flush=True)


if __name__=='__main__':main()
