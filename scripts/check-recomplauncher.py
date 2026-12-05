"""Validate the upstream schema and the exact portable release archive."""
import argparse
import json
from pathlib import Path
import zipfile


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
            assert embedded==profile,'Archive manifest differs from source'
            for command in ('start','prepare'):
                assert any(p in names for p in profile[command]['program']),command+' program missing'
            for required in ('tools/python/python.exe','tools/bin/ninja.exe','tools/opus/opus.lib',
                             'source/scripts/launcher/setup.py','source/scripts/build-windows.ps1',
                             'source/baseline/totk-recomp/third_party/opus/include/opus/opus.h'):
                assert required in names,required+' missing'
            for name in names:
                assert not set(name.split('/')) & {'recompdata','userdata','img','gen'},name
                assert not name.lower().endswith(('.nsp','.xci','.nca','.nup','.keys','.nso')),name
            print(f'Archive paths, CRC, manifest and private-data exclusions passed ({len(names)} files)')
    print('RecompLauncher schema and input argument checks passed')


if __name__=='__main__':main()
