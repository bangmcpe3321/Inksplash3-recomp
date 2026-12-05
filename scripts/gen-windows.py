"""Lift a dumped Splatoon 3 ExeFS using the existing recompiler (no container).

Generated game code and images must stay in an external work directory. Run once
per dump; use a fresh work directory to regenerate without mixing old modules.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import re


def publish(stage,work):
    marker=work/'.lift-publishing.json'
    if not marker.exists():
        pending=marker.with_suffix('.json.tmp');pending.write_text(json.dumps(str(stage.resolve())))
        os.replace(pending,marker)
    for name in ('img','funcs','gen'):
        source=stage/name;target=work/name
        if source.exists():
            if target.exists():raise RuntimeError(f'Refusing to overwrite {target}')
            source.rename(target)
        elif not target.is_dir():raise RuntimeError(f'Incomplete published lift: {target}')
    marker.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exefs', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--python-packages', type=Path,
                        help='optional isolated pip --target directory')
    parser.add_argument('--tu-insns', type=int, default=60000)
    parser.add_argument('--jobs', type=int, default=min(4,max(1,(os.cpu_count() or 2)//2)))
    parser.add_argument('--resume', action='store_true', help='retain verified per-file checkpoints after interruption')
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    root = repo / 'baseline' / 'totk-recomp'
    work = args.work.resolve()
    if work == repo or repo in work.parents:
        parser.error('--work must be outside the repository (generated game data is private)')
    if args.tu_insns <= 0 or not 1 <= args.jobs <= 8:
        parser.error('--tu-insns must be positive')
    for module in ('main', 'sdk'):
        nso = args.exefs / module
        if not nso.is_file():
            parser.error(f'missing {nso}')
        with nso.open('rb') as f:
            header = f.read(0x60)
        if len(header) != 0x60 or header[:4] != b'NSO0':
            parser.error(f'{nso} is not an NSO')
        print(f'{module} build ID: {header[0x40:0x60].hex()}', flush=True)
    stamp=hashlib.sha256()
    for file in (args.exefs/'main',args.exefs/'sdk',root/'tools/nso.py',root/'tools/funcs.py',root/'tools/recomp/gen.py'):
        with file.open('rb') as f:stamp.update(hashlib.file_digest(f,'sha256').digest())
    stamp.update(str(args.tu_insns).encode())
    stable=work/('.generate-'+stamp.hexdigest()[:20])
    marker=work/'.lift-publishing.json'
    if args.resume and marker.is_file():
        stage=Path(json.loads(marker.read_text())).resolve()
        if stage!=stable:
            raise RuntimeError('Invalid pending lift publication; existing files preserved.')
        publish(stage,work)
        print(f'Resumed completed lift publication: {work / "gen"}',flush=True)
        return
    for name in ('img', 'funcs', 'gen'):
        if (work / name).exists():
            parser.error(f'{work / name} already exists; choose a fresh work directory')
    env = os.environ.copy()
    paths = [str(root / 'tools' / 'recomp')]
    if args.python_packages:
        paths.insert(0, str(args.python_packages.resolve()))
    if env.get('PYTHONPATH'):
        paths.append(env['PYTHONPATH'])
    env['PYTHONPATH'] = os.pathsep.join(paths)
    subprocess.run([sys.executable, '-B', '-c',
                    'import capstone; from importlib.metadata import version; '
                    'assert version("capstone") == "5.0.9", '
                    '"install capstone==5.0.9 for this recompiler"'], env=env, check=True)
    work.mkdir(parents=True, exist_ok=True)
    logs = work / 'logs'
    logs.mkdir(exist_ok=True)
    # Stable, input/tool-specific staging permits cancellation without discarding
    # completed code files. It is never a published/buildable lift until both finish.
    if args.resume:stable.mkdir(exist_ok=True)
    staging_context=contextlib.nullcontext(str(stable)) if args.resume else tempfile.TemporaryDirectory(prefix='generate-',dir=work)
    with staging_context as staging:
        stage = Path(staging)
        for name in ('img', 'funcs', 'gen'):
            (stage / name).mkdir(exist_ok=True)
        for module in ('main', 'sdk'):
            image = stage / 'img' / module
            functions = stage / 'funcs' / f'funcs_{module}.json'
            output = stage / 'gen' / module
            extra = [] if module == 'main' else ['--base', '0x7180000000', '--prefix', 's', '--plt-all']
            commands = [
                [root / 'tools' / 'nso.py', args.exefs / module, image],
                [root / 'tools' / 'funcs.py', image, functions],
                [root / 'tools' / 'recomp' / 'gen.py', image, functions, output,
                 '--tu-insns', str(args.tu_insns), '--jobs', str(args.jobs), *extra],
            ]
            log = logs / f'gen_{module}.log'
            print(f'Lifting {module}; log: {log}', flush=True)
            prep=stage/f'{module}-decoded.json'
            prepared=[image.with_suffix('.bin'),image.with_suffix('.json'),functions]
            def hashes():
                result={}
                for file in prepared:
                    with file.open('rb') as f:result[str(file.relative_to(stage))]=hashlib.file_digest(f,'sha256').hexdigest()
                return result
            try:decoded=prep.is_file() and json.loads(prep.read_text())==hashes()
            except (OSError,ValueError):decoded=False
            with log.open('a' if args.resume else 'w', encoding='utf-8') as f:
                for step,command in enumerate(commands):
                    if step<2 and decoded:continue
                    with subprocess.Popen([sys.executable,'-u','-B',*map(str,command)],env=env,
                                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace') as child:
                        for line in child.stdout:
                            f.write(line);f.flush()
                            match=re.match(r'lift (\d+)/(\d+) code files',line)
                            if match:
                                done,total=map(int,match.groups())
                                fraction=(.35+.23*done/max(1,total)) if module=='main' else (.58+.02*done/max(1,total))
                                print(f'progress {fraction:.4f} Lifting {module}: {line.strip()[5:]}',flush=True)
                        if child.wait():raise RuntimeError(f'Lifting {module} failed; see {log}. Completed files are retained for retry.')
                    if step==1:prep.write_text(json.dumps(hashes()))
            report = json.loads((output / 'report.json').read_text())
            print(f"{module}: {report['functions']} functions, {report['insns']} instructions, "
                  f"{report['tus']} TUs, {report['unhandled_total']} unhandled instructions", flush=True)
        if args.resume:publish(stage,work)
        else:
            for name in ('img', 'funcs', 'gen'):(stage/name).rename(work/name)
    print(f'Generated main + SDK: {work / "gen"}', flush=True)


if __name__ == '__main__':
    main()
