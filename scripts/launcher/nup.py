"""NUP v1 reader, per https://github.com/a55uka/nup/blob/meow/SPEC.md.

Only unencrypted files are read. Verify table and file hashes before publication.
"""
import hashlib
import io
from pathlib import Path
import struct


def safe_name(name):
    if (not name or name in ('.', '..') or any(c in name for c in '/\\:<>"|?*')
            or any(ord(c) < 32 for c in name) or name[-1] in ' .'
            or name.split('.')[0].upper() in
            {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(10)), *(f'LPT{i}' for i in range(10))}):
        raise ValueError('Unsupported file name in game package')
    return name


class Nup:
    def __init__(self, path):
        self.path = Path(path)
        self.size = self.path.stat().st_size
        with self.path.open('rb') as f:
            h = f.read(128)
            if len(h) != 128 or h[:4] != b'NUP\1':
                raise ValueError('Not a supported NUP v1 package')
            header, version, offset, size = struct.unpack_from('<HHQQ', h, 4)
            self.blob, file_size, count, flags = struct.unpack_from('<QQII', h, 56)
            if (header != 128 or version != 1 or offset != header or flags or
                    not 48 <= size <= 128*1024*1024 or not 1 <= count <= 64 or
                    self.blob < offset+size or self.blob % 16 or self.blob > self.size or
                    file_size != self.size):
                raise ValueError('Invalid NUP header or unsupported version')
            self.toc = f.read(size)
        if hashlib.sha256(self.toc).digest() != h[24:56]:
            raise ValueError('NUP table checksum mismatch')
        t = self.toc
        if t[:4] != b'TOC\1' or struct.unpack_from('<I', t, 4)[0] != count:
            raise ValueError('Invalid NUP table')
        self.dirs, self.files, self.strings, self.string_size = struct.unpack_from('<QQQQ', t, 8)
        self.dir_at = 48 + count*64
        self.file_at = self.dir_at + self.dirs*24
        self.kid_at = self.file_at + self.files*80
        if (not 0 < self.dirs <= 1000000 or self.files > 1000000 or
                self.kid_at > self.strings or (self.strings-self.kid_at) % 4 or
                self.strings+self.string_size > len(t)):
            raise ValueError('NUP table ranges are invalid')
        self.packages = []
        for i in range(count):
            title, root, exefs, romfs, version, kind, flags = struct.unpack_from('<QIIIIBB', t, 48+i*64)
            if (kind > 2 or flags & ~1 or root >= self.dirs or
                    any(v != 0xffffffff and v >= self.dirs for v in (exefs, romfs))):
                raise ValueError('Unsupported NUP package record')
            self.packages.append(dict(title=title, root=root, exefs=exefs, romfs=romfs,
                                      version=version, kind=kind))

    def _name(self, at):
        start, size = struct.unpack_from('<II', self.toc, at)
        if not 0 < size <= 1024 or start+size > self.string_size:
            raise ValueError('Invalid NUP file name range')
        return safe_name(self.toc[self.strings+start:self.strings+start+size].decode('utf-8'))

    def extract(self, package, destination, report=lambda _: None):
        destination = Path(destination)
        with self.path.open('rb') as f:
            visited = set()
            def tree(node, output, depth=0):
                if depth > 100 or node in visited or node >= self.dirs:
                    raise ValueError('NUP directory cycle or invalid tree')
                visited.add(node)
                output.mkdir(parents=True, exist_ok=True)
                first, count = struct.unpack_from('<II', self.toc, self.dir_at+node*24+8)
                if self.kid_at+(first+count)*4 > self.strings:
                    raise ValueError('NUP children outside table')
                names = set()
                for i in range(count):
                    child = struct.unpack_from('<I', self.toc, self.kid_at+(first+i)*4)[0]
                    if child >= self.dirs+self.files:
                        raise ValueError('NUP child outside table')
                    at = self.dir_at+child*24 if child < self.dirs else self.file_at+(child-self.dirs)*80
                    name = self._name(at)
                    if name.casefold() in names:
                        raise ValueError('NUP has colliding Windows file names')
                    names.add(name.casefold())
                    target = output/name
                    if target.is_symlink():
                        raise ValueError('NUP output must not contain links')
                    if child < self.dirs:
                        tree(child, target, depth+1)
                    else:
                        size, offset, stored = struct.unpack_from('<QQQ', self.toc, at+8)
                        digest = self.toc[at+32:at+64]
                        codec, flags = self.toc[at+64:at+66]
                        if (size > 64*1024**3 or offset+stored > self.size or
                                (stored and (offset < self.blob or offset % 16)) or
                                codec not in (0, 1) or flags or (codec == 0 and size != stored)):
                            raise ValueError('Invalid NUP file extent')
                        f.seek(offset)
                        hashed = hashlib.sha256(); written = 0
                        class Extent(io.RawIOBase):
                            left = stored
                            def readable(self): return True
                            def read(self, count=-1):
                                count = self.left if count < 0 else min(count,self.left)
                                block = f.read(count); self.left -= len(block); return block
                        extent = Extent()
                        if codec:
                            import zstandard
                            # Stream in bounded output chunks: a highly compressed file
                            # must not allocate its full declared size in memory.
                            decoder = zstandard.ZstdDecompressor(max_window_size=256*1024*1024).stream_reader(extent,closefd=False)
                        else: decoder = extent
                        with target.open('wb') as out:
                            while True:
                                block = decoder.read(128*1024)
                                if not block: break
                                written += len(block)
                                if written > size: raise ValueError('NUP decompression exceeded declared size')
                                hashed.update(block); out.write(block)
                        if extent.left: raise ValueError('Truncated NUP extent')
                        if written != size or hashed.digest() != digest:
                            raise ValueError('NUP file checksum mismatch')
                report('Extracting NUP content')
            for kind in ('exefs', 'romfs'):
                if package[kind] != 0xffffffff:
                    tree(package[kind], destination/kind)
