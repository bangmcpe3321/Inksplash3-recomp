"""Offline Windows named-pipe SDK/bridge check with synthetic memory."""
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
import uuid

ROOT=Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.name=='nt' and os.environ.get('CXX'),'Windows Clang required')
class AchievementsTest(unittest.TestCase):
    def test_bridge_and_local_channel(self):
        with tempfile.TemporaryDirectory(prefix='inksplash-sdk-test-') as directory:
            root=Path(directory);sdk=ROOT/'third_party/rl-achievements/sdk'
            cxx=Path(os.environ['CXX']);cc=cxx.with_name('clang.exe')
            sources=[sdk/'src/rl_achievements.c',sdk/'third_party/cjson/cJSON.c',
                     *sorted((sdk/'third_party/rcheevos/src/runtime').glob('*.c')),
                     *sorted((sdk/'third_party/rcheevos/src/util').glob('*.c'))]
            includes=['-I'+str(sdk/p) for p in ('include','third_party/cjson','third_party/rcheevos/include','third_party/rcheevos/src')]
            objects=[]
            for i,source in enumerate(sources):
                obj=root/f'{i}.obj';objects.append(obj)
                result=subprocess.run([str(cc),'-O1','-DRC_DISABLE_LUA',*includes,'-c',str(source),'-o',str(obj)],capture_output=True,text=True,timeout=60)
                self.assertEqual(result.returncode,0,result.stderr)
            exe=root/'probe.exe'
            result=subprocess.run([str(cxx),'-std=c++20','-O1',str(ROOT/'runtime/achievements.cpp'),
                str(ROOT/'tools/tests/windows_achievements.cpp'),*map(str,objects),'-o',str(exe)],capture_output=True,text=True,timeout=90)
            self.assertEqual(result.returncode,0,result.stderr)
            # No session: all bridge calls are harmless.
            env=os.environ.copy();env.pop('RL_SESSION',None)
            subprocess.run([str(exe)],input='save\nquit\n',text=True,env=env,check=True,timeout=10,capture_output=True)
            kernel=c.WinDLL('kernel32',use_last_error=True)
            kernel.CreateNamedPipeW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,w.DWORD,w.DWORD,w.DWORD,w.DWORD,c.c_void_p]
            kernel.CreateNamedPipeW.restype=w.HANDLE
            kernel.ConnectNamedPipe.argtypes=[w.HANDLE,c.c_void_p]
            kernel.PeekNamedPipe.argtypes=[w.HANDLE,c.c_void_p,w.DWORD,c.c_void_p,c.POINTER(w.DWORD),c.c_void_p]
            kernel.ReadFile.argtypes=[w.HANDLE,c.c_void_p,w.DWORD,c.POINTER(w.DWORD),c.c_void_p]
            kernel.WriteFile.argtypes=[w.HANDLE,c.c_void_p,w.DWORD,c.POINTER(w.DWORD),c.c_void_p]
            kernel.CloseHandle.argtypes=[w.HANDLE]
            session='inksplash-test-'+uuid.uuid4().hex
            pipe=kernel.CreateNamedPipeW('\\\\.\\pipe\\'+session,3,1,1,65536,65536,0,None)
            self.assertNotEqual(pipe,w.HANDLE(-1).value)
            env['RL_SESSION']=session
            try:
                with subprocess.Popen([str(exe)],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
                    try:
                        deadline=time.monotonic()+10
                        while not kernel.ConnectNamedPipe(pipe,None):
                            error=c.get_last_error()
                            if error==535:break # client connected before this call
                            self.assertIn(error,(536,232))
                            self.assertLess(time.monotonic(),deadline);time.sleep(.01)
                        buffered=bytearray();messages=[]
                        def receive(kind):
                            deadline=time.monotonic()+5
                            while time.monotonic()<deadline:
                                for message in messages:
                                    if message['t']==kind:messages.remove(message);return message
                                available=w.DWORD()
                                self.assertTrue(kernel.PeekNamedPipe(pipe,None,0,None,c.byref(available),None))
                                if available.value:
                                    buf=c.create_string_buffer(available.value);got=w.DWORD()
                                    self.assertTrue(kernel.ReadFile(pipe,buf,len(buf),c.byref(got),None));buffered.extend(buf.raw[:got.value])
                                    while b'\n' in buffered:
                                        line,_,tail=buffered.partition(b'\n');buffered[:]=tail;messages.append(json.loads(line))
                                else:time.sleep(.01)
                            self.fail('No SDK message: '+kind)
                        def send(message):
                            raw=json.dumps(message).encode()+b'\n';got=w.DWORD()
                            self.assertTrue(kernel.WriteFile(pipe,raw,len(raw),c.byref(got),None))
                        def frame(command='frame'):
                            child.stdin.write(command+'\n');child.stdin.flush()
                            self.assertEqual(child.stdout.readline().strip(),'ok')
                        self.assertEqual(receive('hello')['console'],'switch')
                        self.assertEqual(receive('casual')['reason'],'scripted_input')
                        receive('presence')
                        send({'t':'peek','address':0x10000020,'size':1});frame()
                        self.assertEqual(receive('mem')['hex'],'7b')
                        send({'t':'peek','address':0x10000100,'size':1});frame()
                        self.assertEqual(receive('mem')['hex'],'')
                        send({'t':'list','achievements':[{'id':1,'trigger':'0xH0010=7'}],
                              'leaderboards':[{'id':5,'start':'0xH0020=1','cancel':'0xH0020=2','submit':'0xH0020=3','value':'0xH0021'}],
                              'rich_presence':'Display:\nFixture @Num(0xH0021)\n\nFormat:Num\nFormatType=VALUE\n'});frame()
                        loaded=receive('list_ok');self.assertEqual(loaded['rules'],1);self.assertEqual(loaded['boards'],1);self.assertTrue(loaded['presence'])
                        frame('value 7');self.assertEqual(receive('unlock')['id'],1)
                        frame('board 1');self.assertEqual(receive('lboard_start')['id'],5)
                        frame('board 3');self.assertEqual(receive('lboard')['value'],77)
                        frame('presence');self.assertEqual(receive('presence')['text'],'Fixture 77')
                        frame('save');receive('save_loaded')
                        child.stdin.write('quit\n');child.stdin.flush();self.assertEqual(child.wait(timeout=10),0)
                    finally:
                        if child.poll() is None:child.kill();child.wait()
            finally:kernel.CloseHandle(pipe)


if __name__=='__main__':unittest.main()
