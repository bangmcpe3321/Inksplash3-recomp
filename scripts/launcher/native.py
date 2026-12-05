"""Use the release's prebuilt native program with images from the player's copy."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def digest(file):
    with Path(file).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def specification(install,build_ids):
    file=Path(install)/'native-build.json'
    if not file.is_file():raise RuntimeError('The prebuilt native program is missing. Extract the complete release. Developers can use --source-build explicitly.')
    spec=json.loads(file.read_text())
    if spec.get('format')!=1 or spec.get('build_ids')!=build_ids:raise RuntimeError('This native bundle does not match the supported game revision.')
    files=spec.get('files',{})
    if not all(name in files for name in ('inksplash3.exe','msvcp140.dll','vcruntime140.dll','vcruntime140_1.dll')):
        raise RuntimeError('The native bundle is missing its executable or C++ runtime libraries.')
    for name,stamp in files.items():
        if Path(name).name!=name or '/' in name or '\\' in name or Path(name).suffix.lower() not in ('.exe','.dll'):
            raise RuntimeError('Invalid native bundle filename.')
        file=Path(install)/'native'/name
        if not file.is_file() or file.stat().st_size!=stamp['bytes'] or digest(file)!=stamp['sha256']:
            raise RuntimeError(f'The bundled native file {name} is missing or damaged. Extract the complete release again.')
    if set(spec.get('images',{}))!={'main','sdk'}:raise RuntimeError('Missing native image compatibility information.')
    return spec


def prepare(install,content,build,spec,run,progress):
    install,content,build=map(Path,(install,content,build))
    images=build/'img';images.mkdir(parents=True,exist_ok=True)
    for index,module in enumerate(('main','sdk')):
        expected=spec['images'][module]
        def matches(prefix):
            try:
                info=json.loads(prefix.with_suffix('.json').read_text())
                return info['build_id']==spec['build_ids'][module] and digest(prefix.with_suffix('.bin'))==expected['sha256']
            except (OSError,ValueError,KeyError):return False
        if not matches(images/module):
            progress(.4+.2*index,f'Reading {module} from your copy; no code compilation is needed')
            with tempfile.TemporaryDirectory(prefix='decode-',dir=build) as directory:
                prefix=Path(directory)/module
                run([sys.executable,install/'source/baseline/totk-recomp/tools/nso.py',content/'exefs'/module,prefix])
                if not matches(prefix):raise ValueError(f'wrong-input game The {module} image does not match this prebuilt runtime. Use the exact supported v12.0.0 dump.')
                for extension in ('.bin','.json'):os.replace(prefix.with_suffix(extension),(images/module).with_suffix(extension))
    target=build/'build-vk';target.mkdir(exist_ok=True)
    progress(.9,'Installing the prebuilt native program')
    for name,stamp in spec['files'].items():
        file=target/name
        if file.is_file() and file.stat().st_size==stamp['bytes'] and digest(file)==stamp['sha256']:continue
        pending=file.with_name(file.name+'.tmp');shutil.copyfile(install/'native'/name,pending);os.replace(pending,file)
