"""No game code/assets: exercise import validation, receipts and interrupted setup."""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
from nup import Nup
import setup


def fixture(path, name='hello.bin', data=b'hello', codec=0):
    import zstandard
    names=[b'base',b'romfs',name.encode()]
    strings=b''.join(names); offsets=[0,len(names[0]),len(names[0])+len(names[1])]
    dir_at=48+64;file_at=dir_at+48;kid_at=file_at+80;str_at=kid_at+8
    toc=bytearray(str_at+len(strings));toc[:4]=b'TOC\1'
    struct.pack_into('<IQQQQ',toc,4,1,2,1,str_at,len(strings))
    struct.pack_into('<QIIIIBB',toc,48,setup.APP,0,0xffffffff,1,0,0,0)
    struct.pack_into('<IIII',toc,dir_at,offsets[0],len(names[0]),0,1)
    struct.pack_into('<IIII',toc,dir_at+24,offsets[1],len(names[1]),1,1)
    blob=(128+len(toc)+15)//16*16
    stored=zstandard.ZstdCompressor().compress(data) if codec else data
    struct.pack_into('<IIQQQ',toc,file_at,offsets[2],len(names[2]),len(data),blob,len(stored))
    toc[file_at+32:file_at+64]=hashlib.sha256(data).digest();toc[file_at+64]=codec
    struct.pack_into('<II',toc,kid_at,1,2);toc[str_at:]=strings
    h=bytearray(128);h[:4]=b'NUP\1';struct.pack_into('<HHQQ',h,4,128,1,128,len(toc))
    h[24:56]=hashlib.sha256(toc).digest();struct.pack_into('<QQI',h,56,blob,blob+len(stored),1)
    path.write_bytes(h+toc+b'\0'*(blob-128-len(toc))+stored)


def package_fixture(path, packages):
    dirs=[];files=[];children=[];strings=bytearray();records=[]
    def name(value):
        raw=value.encode();offset=len(strings);strings.extend(raw);return offset,len(raw)
    def tree(label, entries):
        index=len(dirs);dirs.append(None);kids=[]
        for child_name,value in entries.items():
            if isinstance(value,dict):kids.append(('d',tree(child_name,value)))
            else:
                child=len(files);files.append((name(child_name),value));kids.append(('f',child))
        dirs[index]=(name(label),kids);return index
    for title,kind,version,entries in packages:
        root=tree('package',entries)
        branches={}
        for typ,kid in dirs[root][1]:
            no,nl=dirs[kid][0];branches[bytes(strings[no:no+nl]).decode()]=kid
        records.append((title,root,branches.get('exefs',0xffffffff),branches.get('romfs',0xffffffff),version,kind))
    dir_at=48+len(records)*64;file_at=dir_at+len(dirs)*24;kid_at=file_at+len(files)*80
    for _,kids in dirs:
        children.extend(i if typ=='d' else len(dirs)+i for typ,i in kids)
    str_at=kid_at+len(children)*4;toc=bytearray(str_at+len(strings));toc[:4]=b'TOC\1'
    struct.pack_into('<IQQQQ',toc,4,len(records),len(dirs),len(files),str_at,len(strings))
    for i,record in enumerate(records):struct.pack_into('<QIIIIB',toc,48+i*64,*record)
    first=0
    for i,((no,nl),kids) in enumerate(dirs):
        struct.pack_into('<IIII',toc,dir_at+i*24,no,nl,first,len(kids));first+=len(kids)
    blob=(128+len(toc)+15)//16*16;content=bytearray()
    for i,((no,nl),raw) in enumerate(files):
        while (blob+len(content))%16:content.append(0)
        at=file_at+i*80;struct.pack_into('<IIQQQ',toc,at,no,nl,len(raw),blob+len(content),len(raw))
        toc[at+32:at+64]=hashlib.sha256(raw).digest();content.extend(raw)
    for i,kid in enumerate(children):struct.pack_into('<I',toc,kid_at+i*4,kid)
    toc[str_at:]=strings;h=bytearray(128);h[:4]=b'NUP\1'
    struct.pack_into('<HHQQ',h,4,128,1,128,len(toc));h[24:56]=hashlib.sha256(toc).digest()
    struct.pack_into('<QQI',h,56,blob,blob+len(content),len(records))
    path.write_bytes(h+toc+b'\0'*(blob-128-len(toc))+content)


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='inksplash-launcher-')
        self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)

    def test_nup_raw_and_compressed_hashes(self):
        for codec in (0,1):
            file=self.root/f'input {codec}.nup'; fixture(file,data=b'abc'*300000,codec=codec)
            reader=Nup(file);output=self.root/str(codec);reader.extract(reader.packages[0],output)
            self.assertEqual((output/'romfs/hello.bin').read_bytes(),b'abc'*300000)
            bad=bytearray(file.read_bytes());bad[-1]^=1;file.write_bytes(bad)
            with self.assertRaises(Exception):reader.extract(reader.packages[0],self.root/f'bad{codec}')

    def test_nup_rejects_wrong_toc_hash_and_traversal(self):
        for name in ('../outside',r'..\outside','C:evil','CON','name.'):
            file=self.root/'bad.nup';fixture(file,name=name)
            reader=Nup(file)
            with self.assertRaises(ValueError):reader.extract(reader.packages[0],self.root/'out')
        fixture(file);raw=bytearray(file.read_bytes());raw[150]^=1;file.write_bytes(raw)
        with self.assertRaisesRegex(ValueError,'checksum'):Nup(file)
        self.assertFalse((self.root/'outside').exists())

    def test_nup_embedded_update_and_all_addons(self):
        headers={module:b'NSO0'+bytes(60)+bytes.fromhex(build) for module,build in setup.BUILD_IDS.items()}
        packages=[(setup.APP,0,0,{'exefs':{'main':b'old'},'romfs':{'base.bin':b'base'}}),
                  (setup.APP+0x800,1,2818048,{'exefs':headers,'romfs':{'Pack':{'Params.pack.zs':b'params'}}})]
        for index in (100,101,102):packages.append((setup.APP+0x1000+index,2,0,{'romfs':{'aoc_data.dat':b''}}))
        path=self.root/'game.nup';package_fixture(path,packages)
        output=self.root/'import';setup.import_nup(path,output);setup.validate_copy(output)
        self.assertEqual((output/'romfs/base.bin').read_bytes(),b'base')
        self.assertEqual(len((output/'dlc/installed.tsv').read_text().splitlines()),4)
        for index in (100,101,102):self.assertTrue((output/f'dlc/{index}/romfs/aoc_data.dat').is_file())

    def test_wrong_build_is_actionable(self):
        exefs=self.root/'exefs';exefs.mkdir();(exefs/'main').write_bytes(b'NSO0'+bytes(92))
        with self.assertRaisesRegex(ValueError,'wrong-input game.*v12.0.0'):setup.validate_copy(self.root)

    def test_input_in_scratch_is_preserved(self):
        install=self.root/'install';data=self.root/'data';install.mkdir();data.mkdir()
        (install/'release-build.txt').write_text('runtime-v1')
        source=data/'importing/game.nup';source.parent.mkdir();source.write_bytes(b'player copy')
        args=argparse.Namespace(**{key:None for key in ('game','update','dlc1','dlc2','dlc3')});args.game=str(source)
        with self.assertRaisesRegex(ValueError,'wrong-input game'):
            setup.prepare(args,install,data)
        self.assertEqual(source.read_bytes(),b'player copy')

    def test_current_receipt_works_without_original_copy(self):
        install=self.root/'install';data=self.root/'data';install.mkdir();data.mkdir()
        (install/'release-build.txt').write_text('runtime-v1')
        for name in ('game/exefs/main','game/exefs/sdk','game/romfs/Pack/Params.pack.zs',
                     'cache/build/build-vk/inksplash3.exe','cache/build/img/main.bin','cache/build/img/main.json',
                     'cache/build/img/sdk.bin','cache/build/img/sdk.json'):
            file=data/name;file.parent.mkdir(parents=True,exist_ok=True);file.touch()
        (data/'prepared.json').write_text(json.dumps(dict(build='runtime-v1',inputs={'game':['deleted',123,456]})))
        args=argparse.Namespace(**{key:None for key in ('game','update','dlc1','dlc2','dlc3')})
        output=io.StringIO()
        with contextlib.redirect_stdout(output),patch.object(setup,'run',side_effect=AssertionError('must not build')):
            setup.prepare(args,install,data)
        self.assertIn('progress 1 Already built',output.getvalue())

    def test_no_copy_setup_keeps_unchanged_auxiliary_inputs(self):
        install=self.root/'install';data=self.root/'data';install.mkdir();data.mkdir()
        (install/'release-build.txt').write_text('runtime-v1')
        for name in ('game/exefs/main','game/exefs/sdk','game/romfs/Pack/Params.pack.zs',
                     'cache/build/build-vk/inksplash3.exe','cache/build/img/main.bin','cache/build/img/main.json',
                     'cache/build/img/sdk.bin','cache/build/img/sdk.json'):
            file=data/name;file.parent.mkdir(parents=True,exist_ok=True);file.touch()
        update=self.root/'update.nsp';update.touch();info=update.stat()
        identity=[str(update.resolve()),info.st_size,info.st_mtime_ns]
        (data/'prepared.json').write_text(json.dumps(dict(build='runtime-v1',inputs={'game':['deleted',1,2],'update':identity})))
        args=argparse.Namespace(**{key:None for key in ('game','update','dlc1','dlc2','dlc3')});args.update=str(update)
        with patch.object(setup,'run',side_effect=AssertionError('must not build')):
            setup.prepare(args,install,data)

    @unittest.skipUnless(os.name=='nt','Windows OS lock')
    def test_operation_lock_releases_and_rejects_concurrency(self):
        with setup.operation_lock(self.root):
            with self.assertRaisesRegex(RuntimeError,'Another setup'):
                with setup.operation_lock(self.root):pass
        with setup.operation_lock(self.root):pass

    def test_paths_and_environment_are_portable(self):
        data=self.root/'paths with spaces $tag';(data/'cache/build/build-vk').mkdir(parents=True)
        (data/'prepared.json').touch()
        class Child:
            def __enter__(self):return self
            def __exit__(self,*_):pass
            def wait(self):return 0
        with patch.object(setup.subprocess,'Popen',return_value=Child()) as run:
            self.assertEqual(setup.launch(data),0)
        command=run.call_args.args[0];kwargs=run.call_args.kwargs
        self.assertEqual(len(command),1)
        self.assertEqual(kwargs['cwd'],data/'cache/runtime')
        env=kwargs['env']
        for key in ('TOTK_IMG','TOTK_ROMFS','TOTK_DLC','TOTK_USERDATA','TOTK_SETTINGS_FILE'):
            self.assertTrue(Path(env[key]).is_relative_to(data))
        self.assertEqual(env['TOTK_DYNRES'],'0')
        self.assertNotIn('TOTK_TEST_INPUT_ONLY',env)


if __name__=='__main__':unittest.main()
