"""Prepare this renderer's own shaders before gameplay; keep cache identity separate."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import re

import shader_assets
import tutorial

COMPILER_FILES = ('runtime/nvn/maxwell/translate.c', 'runtime/nvn/maxwell/shader.h',
    'runtime/nvn/vulkan/shaders.c', 'runtime/nvn/vulkan/spvgen.c', 'runtime/nvn/vulkan/spvgen.h',
    'runtime/nvn/vulkan/spirv_cache.h', 'runtime/nvn/vulkan/exec.c')


def compiler_identity(install):
    h = hashlib.sha256(); root = Path(install)/'source/baseline/totk-recomp'
    for name in COMPILER_FILES:
        h.update(name.encode()); h.update((root/name).read_bytes())
    h.update((Path(install)/'source/scripts/launcher/shader_assets.py').read_bytes())
    return h.hexdigest()


def driver_identity():
    if os.name != 'nt': return []
    import winreg
    result = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}')
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                name = winreg.EnumKey(root,i)
                if not name.isdecimal(): continue
                with winreg.OpenKey(root,name) as key:
                    item = {}
                    for value in ('DriverDesc','DriverVersion','MatchingDeviceId'):
                        try: item[value] = str(winreg.QueryValueEx(key,value)[0])
                        except OSError: pass
                    if item: result.append(item)
    except OSError: pass
    return result


def identity(install,data):
    imported = Path(data)/'imported.json'
    return {'format':1, 'compiler':compiler_identity(install), 'driver':driver_identity(),
            'content':hashlib.sha256(imported.read_bytes()).hexdigest() if imported.is_file() else None}


def current(receipt, stamp, archive, cache):
    try:
        saved = json.loads(Path(receipt).read_text())
        return (saved['identity'] == stamp and saved['complete'] is True and
            archive.stat().st_size == saved['archive_bytes'] and
            (cache/'vk_pipelines_dynubo.bin').stat().st_size > 32 and
            (not saved.get('warm_record') or (cache/'archive_warm.bin').stat().st_size >= 44) and
            (cache/'spirv').is_dir())
    except (OSError, ValueError, KeyError, TypeError): return False


def prepare(install,data,progress,workers=4,verify=False):
    install,data = Path(install),Path(data)
    if tutorial.running_game(data): raise RuntimeError('Close the game before preparing shaders.')
    if not (data/'prepared.json').is_file(): raise RuntimeError('Set up your game first.')
    cache = data/'cache/runtime/cache'; cache.mkdir(parents=True,exist_ok=True)
    archive = cache/'archive_shaders.bin'; receipt = cache/'shader-preparation.json'
    stamp = identity(install,data)
    if not verify and current(receipt,stamp,archive,cache):
        progress(1,'Shaders are already prepared. No asset scan or compilation needed.'); return
    if receipt.exists(): os.replace(receipt,receipt.with_suffix('.previous.json'))
    inventory = cache/'shader-inventory.json'
    scan_identity = {'content':stamp['content'],'scanner':hashlib.sha256(Path(shader_assets.__file__).read_bytes()).hexdigest()}
    try: report = json.loads(inventory.read_text())
    except (OSError,ValueError): report = {}
    if not isinstance(report,dict): report = {}
    try: reusable = not verify and report.get('scan_identity') == scan_identity and not report.get('errors') and report.get('archive_bytes') == archive.stat().st_size
    except OSError: reusable = False
    if reusable:
        progress(.2,'Resuming the verified shader inventory; no asset rescan needed')
    else:
        progress(.01,'Scanning shader assets from your copy and installed DLC')
        roots = [data/'game/romfs']
        roots.extend(sorted(p/'romfs' for p in (data/'game/dlc').glob('*') if (p/'romfs').is_dir()))
        files = list(shader_assets.candidates(roots)); scanner = shader_assets.Scanner(); errors = []
        for index,path in enumerate(files):
            try: scanner.file(path)
            except (OSError,ValueError,shader_assets.zstandard.ZstdError) as error:
                errors.append({'file':str(path.relative_to(data/'game')),'error':str(error)})
            if index % 25 == 0 or index+1 == len(files):
                progress(.02+.18*(index+1)/max(1,len(files)),f'Scanning shader assets: {index+1} / {len(files)}')
        report = {'stats':scanner.stats,'unique_stages':len(scanner.blobs),'programs':len(scanner.programs),
                  'errors':errors,'scan_identity':scan_identity,
                  'limits':'Default attribute/render-target variants; new runtime state combinations can still compile.'}
        if errors:
            inventory.write_text(json.dumps(report,indent=2))
            raise RuntimeError(f'{len(errors)} shader assets could not be scanned. See {inventory}. Existing caches were preserved.')
        if not scanner.programs: raise RuntimeError('No compatible shader programs were found.')
        scanner.write(archive); report['archive_bytes'] = archive.stat().st_size
        pending = inventory.with_suffix('.tmp');pending.write_text(json.dumps(report,indent=2));os.replace(pending,inventory)
        del scanner # release scanned code before starting the driver compiler
    runtime = data/'cache/build/build-vk/inksplash3.exe'
    env = {k:v for k,v in os.environ.items() if not k.startswith(('TOTK_','LARECOMP_'))}
    env.update(RECOMPLAUNCHER_DATA=str(data),TOTK_SETTINGS_FILE=str(data/'recomp_settings.ini'),
        INKSPLASH_SHADER_WORKERS=str(max(1,min(8,workers))),LARECOMP_PARALLEL_TRANSLATE='1')
    # Invalidate the small warm record once per compiler/driver change. Keeping
    # this identity separately lets a cancelled preparation resume its own new
    # record instead of rewarming completed work on every retry.
    warm_stamp = {'compiler':stamp['compiler'],'driver':stamp['driver']}
    warm_identity = cache/'shader-warm-identity.json'
    try: old_warm = json.loads(warm_identity.read_text())
    except (OSError,ValueError): old_warm = None
    if old_warm != warm_stamp:
        warm_record = cache/'archive_warm.bin'
        if warm_record.exists(): os.replace(warm_record,warm_record.with_suffix('.previous.bin'))
        pending = warm_identity.with_suffix('.tmp');pending.write_text(json.dumps(warm_stamp,indent=2));os.replace(pending,warm_identity)
    if verify: env['TOTK_PRECOMPILE_REWARM']='1'
    logs = data/'logs'; logs.mkdir(exist_ok=True)
    log = logs/f'shader-prepare-{datetime.datetime.now():%Y%m%d-%H%M%S}.log'
    progress(.2,f'Preparing shaders with {workers} workers. Completed cache entries are retained if cancelled.')
    failed_tasks = None; finished_tasks = None; deferred = 0
    with log.open('w',encoding='utf-8') as output:
        with subprocess.Popen([str(runtime),'--prepare-shaders'],cwd=data/'cache/runtime',env=env,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace') as child:
            for line in child.stdout:
                output.write(line); output.flush()
                result = re.search(r'\[shader-prepare\] finished: (\d+) tasks, (\d+) failed',line)
                if result: finished_tasks, failed_tasks = int(result[1]), int(result[2])
                result = re.search(r'\[shader-prepare\] deferred: (\d+)',line)
                if result: deferred = int(result[1])
                if line.startswith('progress '):
                    fields = line.strip().split(' ',2)
                    progress(.2+.78*float(fields[1]),fields[2])
            status = child.wait()
    if status == 0 and failed_tasks: status = 2
    (cache/'shader-preparation-report.json').write_text(json.dumps(dict(identity=stamp,status=status,
        checked_tasks=finished_tasks,failed_tasks=failed_tasks,deferred_oversized=deferred,log=str(log),finished=datetime.datetime.now().isoformat()),indent=2))
    if status == 3: raise RuntimeError(f'Shader preparation paused to keep memory available. Cached work was saved; close other memory-heavy apps and choose Prepare Shaders again to resume. See {log}')
    if status:
        if finished_tasks is not None:
            progress(1,f'Preparation pass finished: {finished_tasks:,} tasks checked; {failed_tasks} failed, {deferred} deferred. Valid cached work was retained.')
        detail = f'{failed_tasks} shader tasks are still unsupported or failed. ' if failed_tasks is not None else ''
        raise RuntimeError(f'{detail}Shader preparation is incomplete (code {status}). Valid cached work was retained and can be used by Play. Unsupported instructions need translator updates. See {log}')
    value = {'identity':stamp,'complete':True,'archive_bytes':archive.stat().st_size,'inventory':report,
             'deferred_oversized':deferred,'warm_record':(cache/'archive_warm.bin').exists(),'finished':datetime.datetime.now().isoformat(),'log':str(log)}
    pending = receipt.with_suffix('.tmp'); pending.write_text(json.dumps(value,indent=2)); os.replace(pending,receipt)
    progress(1,'Shaders prepared. New runtime variants and unseen pipeline states may still compile during play.')
