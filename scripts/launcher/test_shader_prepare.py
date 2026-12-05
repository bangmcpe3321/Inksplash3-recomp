import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zstandard

import shader_assets as assets
import shader_prepare as prepare


def bnsh(kinds=(0,4), headerless=False):
    d = bytearray(0x3000)
    def put(at,value,size=4): d[at:at+size] = value.to_bytes(size,'little')
    d[:8] = b'BNSH\0\0\0\0'; put(0x16,0x40,2); put(0x1c,len(d))
    d[0x40:0x44] = b'grsc'; put(0x50,4,2); put(0x5c,1); put(0x60,0x80,8)
    put(0x90,0xc0,8)
    for index,kind in enumerate(kinds):
        descriptor = 0x100+index*32; control = 0x200+index*0x800; code = 0x2000+index*0x100
        put(0xc0+8+kind*8,descriptor,8); put(descriptor+8,control,8); put(descriptor+16,code,8)
        put(descriptor+24,0x100); put(descriptor+28,0x758)
        put(control,0x98761234); put(control+0x704,0x100); put(control+0x700,0xc0); put(control+0x6fc,0x40)
        for n in range(3): put(control+0x748+n*4,1)
        if not headerless: put(code,0x12345679 if kind==5 else 0x12345678)
        put(code+0x30,(1 if kind==0 else 5)<<10)
    return bytes(d)


class ScannerTests(unittest.TestCase):
    def test_nested_sarc_members_and_bounds(self):
        member=bnsh();raw=bytearray(0x100+len(member))
        raw[:4]=b'SARC';struct.pack_into('<H',raw,4,20);struct.pack_into('<H',raw,6,0xfeff)
        struct.pack_into('<II',raw,8,len(raw),0x100)
        raw[20:24]=b'SFAT';struct.pack_into('<HHI',raw,24,12,1,101)
        struct.pack_into('<4I',raw,32,0,0,0,len(member));raw[0x100:]=member
        scanner=assets.Scanner();scanner.blob(zstandard.ZstdCompressor().compress(raw))
        self.assertEqual(len(scanner.programs),1)
        struct.pack_into('<I',raw,44,len(member)+1)
        with self.assertRaisesRegex(ValueError,'bounds'):assets.Scanner().blob(raw)

    def test_graphics_metadata_constants_dedup_and_archive(self):
        scanner = assets.Scanner(); scanner.blob(bnsh()); scanner.blob(bnsh())
        self.assertEqual(len(scanner.blobs),2); self.assertEqual(len(scanner.programs),1)
        self.assertEqual(scanner.blobs[0][1:4],(0xc0,0x40,0))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'archive'; scanner.write(p); raw=p.read_bytes()
            self.assertEqual(struct.unpack_from('<4I',raw),(0x50534b54,2,2,1))
            self.assertEqual(assets.STAGE_META.unpack_from(raw,16)[1:5],(0x100,0xc0,0x40,0))
            self.assertEqual(assets.PROGRAM.unpack_from(raw,80)[:2],(0,1))

    def test_headerless_compute_uses_container_stage(self):
        scanner=assets.Scanner(); scanner.blob(bnsh((5,),True))
        self.assertEqual(scanner.blobs[0][3],5)
        self.assertEqual(scanner.programs,[(0,0xffffffff)])

    def test_corrupt_bounds_and_wrong_stage_rejected(self):
        raw=bytearray(bnsh());struct.pack_into('<Q',raw,0x110,0xfffffff0)
        with self.assertRaisesRegex(ValueError,'bounds'): assets.Scanner().blob(raw)
        raw=bytearray(bnsh());struct.pack_into('<I',raw,0x2030,5<<10)
        with self.assertRaisesRegex(ValueError,'stage/header'): assets.Scanner().blob(raw)
        raw=bytearray(bnsh());struct.pack_into('<I',raw,0x900,0x101)
        with self.assertRaisesRegex(ValueError,'bounds disagree'): assets.Scanner().blob(raw)

    def test_zstd_decode_and_truncated_compression(self):
        scanner=assets.Scanner();scanner.blob(zstandard.ZstdCompressor().compress(bnsh()))
        self.assertEqual(len(scanner.programs),1)
        with self.assertRaises((ValueError,zstandard.ZstdError)):
            assets.Scanner().blob(zstandard.ZstdCompressor().compress(bnsh())[:-4])

    def test_expansion_and_recursive_limits(self):
        with patch.object(assets,'LIMIT',4):
            with self.assertRaisesRegex(ValueError,'expansion'): assets.Scanner().blob(zstandard.ZstdCompressor().compress(bnsh()))
        with self.assertRaisesRegex(ValueError,'nesting'): assets.Scanner().blob(b'',13)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.install=self.root/'install';self.data=self.root/'data'
        for name in prepare.COMPILER_FILES:
            p=self.install/'source/baseline/totk-recomp'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('compiler')
        p=self.install/'source/scripts/launcher/shader_assets.py';p.parent.mkdir(parents=True);p.write_text('scanner')
        romfs=self.data/'game/romfs';romfs.mkdir(parents=True);(romfs/'test.bnsh').write_bytes(bnsh())
        (self.data/'prepared.json').write_text('{}');(self.data/'imported.json').write_text('{"game":"v12"}')
        for m in (patch.object(prepare.tutorial,'running_game',return_value=False),patch.object(prepare,'driver_identity',return_value=['driver1'])):
            m.start();self.addCleanup(m.stop)
        self.cache=self.data/'cache/runtime/cache'

    def child(self,status=0):
        cache=self.cache
        class Child:
            stdout=['progress 0.5 Preparing shaders: 1 / 2\n','[shader-prepare] finished: 2 tasks, 0 failed\n']
            def __enter__(self):
                (cache/'spirv').mkdir(exist_ok=True)
                (cache/'vk_pipelines_dynubo.bin').write_bytes(b'x'*40)
                (cache/'archive_warm.bin').write_bytes(b'x'*44)
                return self
            def __exit__(self,*args): pass
            def wait(self): return status
        return Child()

    def test_prepare_uses_no_game_boot_and_quick_check_skips_scan(self):
        with patch.object(prepare.subprocess,'Popen',return_value=self.child()) as run:
            prepare.prepare(self.install,self.data,lambda *_:None,workers=3)
            self.assertEqual(run.call_args.args[0][1:],['--prepare-shaders'])
            self.assertEqual(run.call_args.kwargs['env']['INKSPLASH_SHADER_WORKERS'],'3')
        with patch.object(prepare.shader_assets,'candidates',side_effect=AssertionError('rescanned')):
            prepare.prepare(self.install,self.data,lambda *_:None)

    def test_identity_ignores_input_and_audio_but_tracks_shader_and_driver(self):
        stamp=prepare.identity(self.install,self.data)
        p=self.install/'source/baseline/totk-recomp/runtime/hle_hid.cpp';p.write_text('input changed')
        (p.parent/'hle_audio.cpp').write_text('audio changed')
        self.assertEqual(prepare.identity(self.install,self.data),stamp)
        (self.install/'source/baseline/totk-recomp'/prepare.COMPILER_FILES[0]).write_text('translator changed')
        self.assertNotEqual(prepare.identity(self.install,self.data),stamp)

    def test_failure_does_not_publish_completion(self):
        with patch.object(prepare.subprocess,'Popen',return_value=self.child(2)):
            with self.assertRaisesRegex(RuntimeError,'incomplete'): prepare.prepare(self.install,self.data,lambda *_:None)
        self.assertFalse((self.cache/'shader-preparation.json').exists())

    def test_fast_partial_pass_reports_all_tasks_without_claiming_success(self):
        child=self.child(2)
        child.stdout=['progress 0.038 Preparing shaders: 1104 / 28808\n',
            '[shader-prepare] finished: 28808 tasks, 30 failed\n',
            '[shader-prepare] deferred: 220 oversized asset programs\n']
        updates=[]
        with patch.object(prepare.subprocess,'Popen',return_value=child):
            with self.assertRaisesRegex(RuntimeError,'can be used by Play'):
                prepare.prepare(self.install,self.data,lambda *args:updates.append(args))
        self.assertEqual(updates[-1][0],1)
        self.assertIn('28,808 tasks checked; 30 failed, 220 deferred',updates[-1][1])
        self.assertFalse((self.cache/'shader-preparation.json').exists())
        report=json.loads((self.cache/'shader-preparation-report.json').read_text())
        self.assertEqual((report['checked_tasks'],report['failed_tasks'],report['deferred_oversized']),(28808,30,220))

    def test_failed_tasks_cannot_publish_success_even_with_zero_exit(self):
        child=self.child()
        child.stdout=['[shader-prepare] finished: 2 tasks, 1 failed\n']
        with patch.object(prepare.subprocess,'Popen',return_value=child):
            with self.assertRaisesRegex(RuntimeError,'incomplete'):
                prepare.prepare(self.install,self.data,lambda *_:None)
        self.assertFalse((self.cache/'shader-preparation.json').exists())

    def test_resume_reuses_inventory_and_retains_new_warm_record(self):
        with patch.object(prepare.subprocess,'Popen',return_value=self.child(3)):
            with self.assertRaisesRegex(RuntimeError,'paused'): prepare.prepare(self.install,self.data,lambda *_:None)
        record=(self.cache/'archive_warm.bin').read_bytes()
        with patch.object(prepare.shader_assets,'candidates',side_effect=AssertionError('rescanned')):
            with patch.object(prepare.subprocess,'Popen',return_value=self.child()) as run:
                prepare.prepare(self.install,self.data,lambda *_:None)
                self.assertNotIn('TOTK_PRECOMPILE_REWARM',run.call_args.kwargs['env'])
        self.assertEqual((self.cache/'archive_warm.bin').read_bytes(),record)

    def test_cache_removal_invalidates_completion(self):
        with patch.object(prepare.subprocess,'Popen',return_value=self.child()): prepare.prepare(self.install,self.data,lambda *_:None)
        (self.cache/'vk_pipelines_dynubo.bin').unlink()
        self.assertFalse(prepare.current(self.cache/'shader-preparation.json',prepare.identity(self.install,self.data),self.cache/'archive_shaders.bin',self.cache))

    def test_verify_failure_removes_old_success_receipt(self):
        with patch.object(prepare.subprocess,'Popen',return_value=self.child()):prepare.prepare(self.install,self.data,lambda *_:None)
        with patch.object(prepare.subprocess,'Popen',return_value=self.child(2)):
            with self.assertRaisesRegex(RuntimeError,'incomplete'):prepare.prepare(self.install,self.data,lambda *_:None,verify=True)
        self.assertFalse((self.cache/'shader-preparation.json').exists())
        self.assertTrue((self.cache/'shader-preparation.previous.json').exists())


if __name__=='__main__':unittest.main()
