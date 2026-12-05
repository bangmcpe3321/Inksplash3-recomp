"""Synthetic AArch64 only: parallel equivalence, resumable TUs and tamper recovery."""
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

GEN=Path(__file__).resolve().parents[1]/'recomp/gen.py'


class LiftTests(unittest.TestCase):
    def test_interrupted_publication_finishes_without_overwriting(self):
        wrapper=GEN.parents[4]/'scripts/gen-windows.py'
        spec=importlib.util.spec_from_file_location('lift_wrapper',wrapper);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory(prefix='inksplash-publish-') as directory:
            work=Path(directory);stage=work/'.generate-fixture';stage.mkdir()
            for name in ('img','funcs','gen'):
                (stage/name).mkdir();(stage/name/'keep.txt').write_text(name)
            (work/'.lift-publishing.json').write_text(json.dumps(str(stage.resolve())))
            (stage/'img').rename(work/'img')
            module.publish(stage,work)
            for name in ('img','funcs','gen'):self.assertEqual((work/name/'keep.txt').read_text(),name)
            self.assertFalse((work/'.lift-publishing.json').exists())

    def test_parallel_matches_serial_and_resumes_verified_files(self):
        with tempfile.TemporaryDirectory(prefix='inksplash-lift-') as directory:
            root=Path(directory);image=root/'main';functions=root/'funcs.json'
            # add x0,x0,#1; ret. Enough small functions for multiple deterministic TUs.
            image.with_suffix('.bin').write_bytes(bytes.fromhex('220000d4c0035fd6')+bytes.fromhex('00040091c0035fd6')*31)
            image.with_suffix('.json').write_text(json.dumps({'segments':[{'name':'text','mem':0,'size':256}],
                'dynamic':{'STRTAB':[0],'SYMTAB':[0]}}))
            functions.write_text(json.dumps({'fde':{hex(i*8):8 for i in range(32)},'bl':[]}))
            def run(out,jobs):
                result=subprocess.run([sys.executable,'-B',str(GEN),str(image),str(functions),str(out),
                    '--tu-insns','8','--jobs',str(jobs)],capture_output=True,text=True,timeout=60)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr);return result.stdout
            serial=root/'serial';parallel=root/'parallel';run(serial,1);run(parallel,3)
            for file in serial.glob('*.cpp'):self.assertEqual(file.read_bytes(),(parallel/file.name).read_bytes())
            self.assertEqual(json.loads((serial/'report.json').read_text()),json.loads((parallel/'report.json').read_text()))
            self.assertEqual(json.loads((serial/'report.json').read_text())['unhandled_total'],1)
            first=parallel/'tu_000.cpp';stamp=first.stat().st_mtime_ns
            self.assertIn('(8 reused)',run(parallel,3));self.assertEqual(first.stat().st_mtime_ns,stamp)
            first.write_text('interrupted write')
            self.assertIn('(7 reused)',run(parallel,2));self.assertEqual(first.read_bytes(),(serial/first.name).read_bytes())
            # Edited inputs invalidate all cached files, even with unchanged sizes.
            image.with_suffix('.bin').write_bytes(bytes.fromhex('00080091c0035fd6')*32)
            self.assertIn('(0 reused)',run(parallel,2));self.assertNotEqual(first.read_bytes(),(serial/first.name).read_bytes())

    def test_worklist_sync_matches_original_full_scan(self):
        spec=importlib.util.spec_from_file_location('lift_under_test',GEN);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        # Run the original algorithm independently over randomized cyclic graphs.
        rng=random.Random(731)
        for _ in range(60):
            n=rng.randrange(2,50);addrs=list(range(n));codes=[];falls=[]
            for i in range(n):
                code=f'c->x[{rng.randrange(31)}] = 1; '
                if rng.random()<.5:code+=f'if (c->x[0]) goto L_{rng.randrange(n):x}; '
                if rng.random()<.5:code+='LSO; call(); LSI; '
                codes.append(code);falls.append(rng.random()<.7)
            em=module.Emitter(b'',{}, {},{},[])
            optimized=em.lctx_sync(addrs,codes,falls)
            idx={a:i for i,a in enumerate(addrs)};pre=[];fixed=[];allm=[];succ=[]
            for i,code in enumerate(codes):
                parts=code.split('LSO;');cum=0;p=[]
                for part in parts[:-1]:cum|=em.lctx_wmask(part);p.append(cum)
                pre.append(p);allm.append(cum|em.lctx_wmask(parts[-1]));k=code.rfind('LSI;')
                fixed.append(em.lctx_wmask(code[k+4:]) if k>=0 and not code.lstrip().startswith('if') else None)
                targets=[idx[int(h,16)] for h in em.LCTX_GOTO.findall(code)]
                if i+1<n and falls[i]:targets.append(i+1)
                succ.append(targets)
            din=[0]*n;changed=True
            while changed:
                changed=False
                for i in range(n):
                    out=fixed[i] if fixed[i] is not None else din[i]|allm[i]
                    for j in succ[i]:
                        value=din[j]|out
                        if value!=din[j]:din[j]=value;changed=True
            reference=[]
            for i,code in enumerate(codes):
                parts=code.split('LSO;');out=parts[0]
                for k,part in enumerate(parts[1:]):out+=f'lso<{din[i]|pre[i][k]:#x}ull>(cx, lc_);'+part
                reference.append(out.replace('LSI;','lsi(cx, lc_);'))
            self.assertEqual(optimized,reference)


if __name__=='__main__':unittest.main()
