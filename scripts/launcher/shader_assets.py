"""Bounded local asset scan, following the SP2 BNSH/BAHS/SARC warm-up workflow.

S3 adds Zstandard compression. Stage types and constant sections come from
container/control metadata, including headerless compute. No game bytes ship
with this tool. The output is this renderer's TKSP v2 format, not an SP2 cache.
"""
import hashlib
import os
from pathlib import Path
import re
import struct
import tempfile
import zstandard

LIMIT = 512 << 20
STAGE_META = struct.Struct('<8I')  # offset, size, constant offset/size, stage, local xyz
PROGRAM = struct.Struct('<II32sI')


class Blob:
    def __init__(self, data): self.data = memoryview(data)
    def at(self, offset, size):
        if offset < 0 or size < 0 or offset > len(self.data) or size > len(self.data)-offset:
            raise ValueError('Shader container offset is out of bounds')
        return self.data[offset:offset+size]
    def number(self, offset, size=4, big=False): return int.from_bytes(self.at(offset,size),'big' if big else 'little')


class Scanner:
    def __init__(self):
        self.blobs = []; self.programs = []; self.keys = {}; self.pairs = set()
        self.stats = dict(files=0, containers=0, stage_records=0, unsupported=0)
        self.expanded = 0

    def stage(self, data, code, size, control, control_size, kind):
        if kind not in (0,4,5): self.stats['unsupported'] += 1; return None
        if not 4 <= size <= 16 << 20 or not 0x758 <= control_size <= 1 << 20:
            raise ValueError('Invalid shader code/control size')
        raw = data.at(code,size); ctrl = Blob(data.at(control,control_size))
        if ctrl.number(0) != 0x98761234:
            self.stats['unsupported'] += 1; return None
        # The common NVN control layout puts code size at +0x704 and constants
        # at +0x700/+0x6fc.
        const_offset, const_size = ctrl.number(0x700), ctrl.number(0x6fc)
        if ctrl.number(0x704) != size or const_offset > size or const_size > size-const_offset:
            raise ValueError('Shader code/control bounds disagree')
        if kind != 5:
            if size < 0x80 or int.from_bytes(raw[:4],'little') != 0x12345678:
                raise ValueError('Graphics shader is missing its NVN header')
            if (int.from_bytes(raw[0x30:0x34],'little') >> 10) & 15 != (1 if kind == 0 else 5):
                raise ValueError('Shader stage/header disagree')
        local = tuple(max(1,ctrl.number(0x748+i*4)) for i in range(3)) if kind == 5 else (0,0,0)
        if any(x > 1024 for x in local) or kind == 5 and local[0]*local[1]*local[2] > 1024:
            raise ValueError('Invalid compute workgroup size')
        self.stats['stage_records'] += 1
        key = hashlib.sha256(raw).digest()+struct.pack('<6I',const_offset,const_size,kind,*local)
        if key not in self.keys:
            self.keys[key] = len(self.blobs)
            self.blobs.append((bytes(raw),const_offset,const_size,kind,local))
        return self.keys[key]

    def program(self, vertex, fragment):
        pair = (vertex,fragment)
        if vertex is not None and fragment is not None and pair not in self.pairs:
            self.pairs.add(pair); self.programs.append(pair)

    def bnsh(self, raw):
        outer = Blob(raw); size = outer.number(0x1c)
        if not 0x40 <= size <= len(raw): raise ValueError('Invalid BNSH size')
        data = Blob(outer.at(0,size)); g = data.number(0x16,2)
        if data.at(g,4) != b'grsc': raise ValueError('Missing BNSH grsc')
        if data.number(g+0x10,2) != 4: self.stats['unsupported'] += 1; return
        count, array = data.number(g+0x1c), data.number(g+0x20,8)
        data.at(array,count*0x40); self.stats['containers'] += 1
        for index in range(count):
            binary = data.number(array+index*0x40+0x10,8)
            if not binary: continue
            data.at(binary,56); stages = {}
            for kind in range(6):
                descriptor = data.number(binary+8+kind*8,8)
                if not descriptor: continue
                data.at(descriptor,32)
                stages[kind] = self.stage(data,data.number(descriptor+16,8),data.number(descriptor+24),
                    data.number(descriptor+8,8),data.number(descriptor+28),kind)
            self.program(stages.get(0),stages.get(4))
            if stages.get(5) is not None: self.program(stages[5],0xffffffff)

    def bahs(self, raw):
        outer = Blob(raw)
        if outer.number(4) > 1000: return
        size = outer.number(8)
        if not 0x20 <= size <= len(raw): return  # incidental BAHS text inside model data
        data = Blob(outer.at(0,size))
        if bytes(data.data).find(b'\x34\x12\x76\x98') < 0: self.stats['unsupported'] += 1; return
        records, code_area = data.number(0x14), data.number(0x1c)
        data.at(code_area,data.number(0x18))
        while data.number(records) == 0: records += 4
        area, count = data.number(records), data.number(records+4); end = records+area
        data.at(records,area)
        if area < 8 or count > (area-8)//32: raise ValueError('Invalid BAHS record count')
        records += 8; vertex = None; self.stats['containers'] += 1
        for _ in range(count):
            record_size, kind = data.number(records), data.number(records+4)
            if record_size < 32 or records+record_size > end: raise ValueError('Invalid BAHS record size')
            control = records+16+int.from_bytes(data.at(records+28,4),'little',signed=True)
            stage = {0:0,1:4,3:5}.get(kind,3)
            if stage == 3:
                self.stats['unsupported'] += 1; records += record_size; continue
            found = self.stage(data,code_area+data.number(records+16),data.number(control+0x704),
                               control,data.number(records+24),stage)
            if stage == 0: vertex = found
            elif stage == 4: self.program(vertex,found)
            elif stage == 5 and found is not None: self.program(found,0xffffffff)
            records += record_size
        if records != end: raise ValueError('BAHS records do not fill their area')

    def blob(self, raw, depth=0):
        if depth > 12: raise ValueError('Shader asset nesting limit')
        if raw[:4] == b'\x28\xb5\x2f\xfd':
            info = zstandard.get_frame_parameters(raw)
            if info.dict_id: raise ValueError('Unsupported shader compression dictionary')
            if not 0 < info.content_size <= LIMIT-self.expanded: raise ValueError('Shader expansion exceeds 512 MiB')
            raw = zstandard.ZstdDecompressor().decompress(raw,max_output_size=LIMIT-self.expanded)
            self.expanded += len(raw)
        if raw[:4] == b'SARC':
            data = Blob(raw); bom = data.number(6,2)
            if bom not in (0xfeff,0xfffe): raise ValueError('Invalid SARC byte order')
            big = bom == 0xfffe; data = Blob(data.at(0,data.number(8,big=big)))
            fat, start = data.number(4,2,big), data.number(12,big=big)
            if data.at(fat,4) != b'SFAT' or data.number(fat+4,2,big) != 12: raise ValueError('Invalid SARC table')
            count = data.number(fat+6,2,big); nodes = fat+12; data.at(nodes,count*16)
            if nodes+count*16 > start: raise ValueError('SARC members overlap their table')
            for n in range(count):
                a,b = data.number(nodes+n*16+8,big=big),data.number(nodes+n*16+12,big=big)
                self.blob(bytes(data.at(start+a,b-a)),depth+1)
            return
        for match in re.finditer(rb'BNSH\x00\x00\x00\x00|BAHS',raw):
            if match[0] == b'BAHS': self.bahs(memoryview(raw)[match.start():])
            else: self.bnsh(memoryview(raw)[match.start():])

    def file(self, path):
        if path.stat().st_size > LIMIT: raise ValueError('Shader asset exceeds 512 MiB')
        self.expanded = 0; self.blob(path.read_bytes()); self.stats['files'] += 1

    def write(self, path):
        path = Path(path); path.parent.mkdir(parents=True,exist_ok=True)
        name = None
        try:
            with tempfile.NamedTemporaryFile(prefix='shader-archive-',dir=path.parent,delete=False) as f:
                name = Path(f.name); f.write(struct.pack('<4I',0x50534b54,2,len(self.blobs),len(self.programs)))
                offset = 0
                for raw,co,cs,kind,local in self.blobs:
                    f.write(STAGE_META.pack(offset,len(raw),co,cs,kind,*local)); offset += len(raw)
                for vertex,fragment in self.programs: f.write(PROGRAM.pack(vertex,fragment,bytes(32),0))
                f.write(struct.pack('<I',0)) # no model-name table
                for raw,*_ in self.blobs: f.write(raw)
                f.flush(); os.fsync(f.fileno())
            os.replace(name,path)
        finally:
            if name: name.unlink(missing_ok=True)


def candidates(roots):
    extensions = ('.bfsha','.bnsh','.sharcb','.sarc','.pack','.bfres','.byml','.byaml','.esetb')
    for root in roots:
        for path in sorted(Path(root).rglob('*')):
            if path.is_symlink(): continue
            if path.is_file() and any(path.name.lower().endswith(ext) or path.name.lower().endswith(ext+'.zs') for ext in extensions):
                yield path
