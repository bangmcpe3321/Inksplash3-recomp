"""Validate the upstream schema and the exact portable release archive."""
import argparse
import json
from pathlib import Path
import zipfile
import hashlib


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--schema',type=Path,required=True,help='current upstream docs/recomplauncher.schema.json')
    parser.add_argument('--archive',type=Path)
    args=parser.parse_args()
    import jsonschema
    repo=Path(__file__).resolve().parents[1]
    profile=json.loads((repo/'recomplauncher.json').read_text())
    jsonschema.validate(profile,json.loads(args.schema.read_text(encoding='utf-8')))
    assert profile['repo']=='bangmcpe3321/Inksplash3-recomp'
    assert profile['inputs'][0]['formats'][0]['extensions']==['nup']
    ids={i['id'] for i in profile['inputs']}
    for arg in profile['prepare']['args']:
        if '{input:' in arg:
            assert '=' in arg and arg.split('{input:',1)[1].split('}',1)[0] in ids
    if args.archive:
        with zipfile.ZipFile(args.archive) as archive:
            names=archive.namelist();assert len(names)==len(set(names)),'Duplicate ZIP names'
            assert archive.testzip() is None,'Archive CRC failure'
            embedded=json.loads(archive.read('recomplauncher.json'))
            if 'native-build.json' in names:assert embedded==profile,'Archive manifest differs from source'
            else:
                assert '--source-build' in embedded['prepare']['args'],'Source compiler package must be explicit'
                jsonschema.validate(embedded,json.loads(args.schema.read_text(encoding='utf-8')))
            for command in ('start','prepare'):
                assert any(p in names for p in embedded[command]['program']),command+' program missing'
            for required in ('tools/python/python.exe','tools/SDL3.dll',
                             'source/scripts/launcher/setup.py','source/scripts/build-windows.ps1',
                             'source/scripts/launcher/toolchain.py','source/scripts/launcher/settings.py','source/scripts/launcher/native.py',
                             'source/baseline/totk-recomp/tools/nso.py',
                             'source/baseline/totk-recomp/third_party/rl-achievements/sdk/include/rl_achievements.h',
                             'source/baseline/totk-recomp/third_party/rl-achievements/LICENSE',
                             'source/baseline/totk-recomp/third_party/opus/include/opus/opus.h'):
                assert required in names,required+' missing'
            if 'native-build.json' in names:
                bundle=json.loads(archive.read('native-build.json'))
                for required in ('inksplash3.exe','msvcp140.dll','vcruntime140.dll','vcruntime140_1.dll'):
                    assert required in bundle['files'],'Missing prebuilt native dependency: '+required
                for file,stamp in bundle['files'].items():
                    name='native/'+file
                    assert archive.getinfo(name).file_size==stamp['bytes']
                    with archive.open(name) as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==stamp['sha256']
                assert not any(name.startswith(('tools/llvm/','tools/vulkan/','tools/opus/')) for name in names),'Player package must not require compiler tools'
                assert not embedded['prepare'].get('options'),'Player setup must not ask for a C++ compiler'
            else:
                for name in ('tools/bin/ninja.exe','tools/opus/opus.lib','tools/llvm/bin/clang++.exe','tools/llvm/bin/lld-link.exe'):
                    assert name in names,name+' missing'
            for name in names:
                assert not set(name.split('/')) & {'recompdata','userdata','img','gen'},name
                assert not name.lower().endswith(('.nsp','.xci','.nca','.nup','.keys','.nso')),name
            print(f'Archive paths, CRC, manifest and private-data exclusions passed ({len(names)} files)')
    print('RecompLauncher schema and input argument checks passed')


if __name__=='__main__':main()
