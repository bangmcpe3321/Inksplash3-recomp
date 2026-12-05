"""Local, backed-up first-boot skip for saves from the supported v12 runtime.

No save is uploaded. The seed table comes from the player's verified main image.
Keep the existing cipher mode, including saves made by the older AESE shim.
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile

MAIN_SHA256 = 'eedcd06d0ec2e38c1514f4c3bf441a6a2f57e5c60a5efd3ddbb90114a27a5c55'
TABLE_OFFSET = 0x50c434c
PROFILE_KEY = 0xbc67e12e
TUTORIAL_KEY = 0x0cdb918a  # Murmur3("IsDoneFirstBootSeq")
MASK = 0xffffffff


def murmur(data, seed=0):
    def rotate(x, n): return ((x << n) | (x >> (32-n))) & MASK
    h = seed
    for i in range(0, len(data)//4*4, 4):
        k = int.from_bytes(data[i:i+4], 'little') * 0xcc9e2d51 & MASK
        h ^= rotate(k, 15) * 0x1b873593 & MASK
        h = (rotate(h, 13)*5 + 0xe6546b64) & MASK
    tail = data[len(data)//4*4:]
    if tail:
        k = int.from_bytes(tail, 'little') * 0xcc9e2d51 & MASK
        h ^= rotate(k, 15) * 0x1b873593 & MASK
    h ^= len(data); h ^= h >> 16; h = h * 0x85ebca6b & MASK
    h ^= h >> 13; h = h * 0xc2b2ae35 & MASK
    return h ^ (h >> 16)


def random_state(seed):
    state = []
    for i in range(1, 5):
        seed = ((seed ^ (seed >> 30))*0x6c078965+i) & MASK
        state.append(seed)
    return state


def random_next(state):
    x, y, z, w = state
    t = (x ^ (x << 11)) & MASK
    value = (w ^ (w >> 19) ^ t ^ (t >> 8)) & MASK
    state[:] = [y, z, w, value]
    return value


def material(seed, table):
    state = random_state(table[random_next(random_state(seed)) >> 27])
    bias = random_next(state.copy())
    stream = bytes(random_next(state) >> 24 for _ in range(48))
    return stream[:32], stream[32:], bias


def multiply(a, b):
    result = 0
    while b:
        if b & 1: result ^= a
        a = (a << 1) ^ (0x11b if a & 128 else 0)
        b >>= 1
    return result


def substitution_table():
    result = []
    for value in range(256):
        inv, base, power = 1, value, 254
        while power:
            if power & 1: inv = multiply(inv, base)
            base = multiply(base, base); power >>= 1
        x = inv if value else 0
        result.append(x ^
            (((x << 1) | (x >> 7)) & 255) ^ (((x << 2) | (x >> 6)) & 255) ^
            (((x << 3) | (x >> 5)) & 255) ^ (((x << 4) | (x >> 4)) & 255) ^ 0x63)
    return result


SBOX = substitution_table()
MUL2 = [multiply(x, 2) for x in range(256)]
MUL3 = [multiply(x, 3) for x in range(256)]


class Cipher:
    def __init__(self, key, legacy=False):
        if len(key) != 32: raise ValueError('Expected a 256-bit save key')
        words = list(key); rc = 1
        while len(words) < 240:
            t = words[-4:]; index = len(words)//4
            if index % 8 == 0:
                t = [SBOX[t[1]] ^ rc, SBOX[t[2]], SBOX[t[3]], SBOX[t[0]]]
                rc = multiply(rc, 2)
            elif index % 8 == 4: t = [SBOX[v] for v in t]
            previous = words[-32:-28]
            words.extend(a ^ b for a, b in zip(previous, t))
        self.keys = [words[i:i+16] for i in range(0, 240, 16)]
        self.legacy = legacy

    def block(self, block):
        state = list(block)
        for round_index, key in enumerate(self.keys[:14]):
            # ARM AESE applies the key first; older runtime saves used key-last.
            if not self.legacy: state = [a ^ b for a, b in zip(state, key)]
            state = [SBOX[state[row+4*((column+row)&3)]] for column in range(4) for row in range(4)]
            if self.legacy: state = [a ^ b for a, b in zip(state, key)]
            if round_index == 13: break
            mixed = []
            for i in range(0, 16, 4):
                a, b, c, d = state[i:i+4]
                mixed.extend((MUL2[a]^MUL3[b]^c^d, a^MUL2[b]^MUL3[c]^d,
                              a^b^MUL2[c]^MUL3[d], MUL3[a]^b^c^MUL2[d]))
            state = mixed
        return bytes(a ^ b for a, b in zip(state, self.keys[14]))

    def ctr(self, data, iv):
        counter = int.from_bytes(iv, 'big')
        return b''.join(bytes(a ^ b for a, b in zip(data[i:i+16],
            self.block(((counter+i//16) % (1 << 128)).to_bytes(16, 'big')))) for i in range(0, len(data), 16))


def flag_offset(plain):
    """Walk the first MessagePack object; preserve all other sections verbatim."""
    if plain[:8] != b'MS\x00\x04\x00\x0c\x00\x00': raise ValueError('Unsupported save version; no save was changed.')
    found = []
    def take(position, size):
        if size < 0 or position + size > len(plain): raise ValueError('Truncated save; no save was changed.')
        return plain[position:position+size], position+size
    def read(position, path=(), depth=0):
        if depth > 64: raise ValueError('Save nesting is too deep')
        raw, position = take(position, 1); tag = raw[0]
        if tag < 128: return tag, position
        if tag >= 224: return tag-256, position
        if tag in (0xc0, 0xc2, 0xc3): return {0xc0:None, 0xc2:False, 0xc3:True}[tag], position
        numbers = {0xcc:'B', 0xcd:'H', 0xce:'I', 0xcf:'Q', 0xd0:'b', 0xd1:'h', 0xd2:'i', 0xd3:'q', 0xca:'f', 0xcb:'d'}
        if tag in numbers:
            fmt = '>'+numbers[tag]; raw, position = take(position, struct.calcsize(fmt))
            return struct.unpack(fmt, raw)[0], position
        if 0xa0 <= tag <= 0xbf: return take(position, tag & 31)
        sizes = {0xd9:1, 0xda:2, 0xdb:4, 0xc4:1, 0xc5:2, 0xc6:4, 0xdc:2, 0xdd:4, 0xde:2, 0xdf:4}
        if tag in sizes:
            raw, position = take(position, sizes[tag]); count = int.from_bytes(raw, 'big')
            if tag in (0xd9, 0xda, 0xdb, 0xc4, 0xc5, 0xc6): return take(position, count)
            is_map = tag in (0xde, 0xdf)
        elif 0x80 <= tag <= 0x9f: count = tag & 15; is_map = tag < 0x90
        else: raise ValueError('Unsupported save field; no save was changed.')
        if count > len(plain): raise ValueError('Invalid save collection size')
        for index in range(count):
            key, position = read(position, (), depth+1) if is_map else (index, position)
            member = path+(key,)
            if member == (PROFILE_KEY, TUTORIAL_KEY):
                if plain[position:position+1] not in (b'\xc2', b'\xc3'): raise ValueError('Tutorial flag is not a boolean')
                found.append(position)
            _, position = read(position, member, depth+1)
        return None, position
    read(8)
    if len(found) != 1: raise ValueError('A unique tutorial flag was not found; no save was changed.')
    return found[0]


def decode(raw, table):
    if not 16 <= len(raw) <= 1024*1024: raise ValueError('Unsupported save size')
    seed, checksum = struct.unpack_from('<II', raw)
    key, iv, bias = material(seed, table)
    if (murmur(raw[8:], seed)+bias) & MASK != checksum: raise ValueError('Save checksum failed; no save was changed.')
    for legacy in (True, False):
        cipher = Cipher(key, legacy); plain = cipher.ctr(raw[8:], iv)
        if plain[:8] == b'MS\x00\x04\x00\x0c\x00\x00':
            return plain, cipher, iv, bias, flag_offset(plain)
    raise ValueError('Unknown save encryption; no save was changed.')


def patch(raw, table):
    plain, cipher, iv, bias, offset = decode(raw, table)
    if plain[offset] == 0xc3: return raw
    changed = bytearray(plain); changed[offset] = 0xc3
    body = cipher.ctr(changed, iv); seed = struct.unpack_from('<I', raw)[0]
    result = struct.pack('<II', seed, (murmur(body, seed)+bias) & MASK)+body
    verified, _, _, _, target = decode(result, table)
    if target != offset or verified != changed: raise RuntimeError('Tutorial skip verification failed')
    return result


def running_game(data):
    """Also catch a direct native launch that does not hold setup's operation lock."""
    if os.name != 'nt': return False
    import ctypes
    from ctypes import wintypes as w
    class Entry(ctypes.Structure):
        _fields_ = [('size', w.DWORD), ('usage', w.DWORD), ('pid', w.DWORD),
            ('heap', ctypes.c_size_t), ('module', w.DWORD), ('threads', w.DWORD),
            ('parent', w.DWORD), ('priority', w.LONG), ('flags', w.DWORD), ('exe', w.WCHAR*260)]
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = w.HANDLE
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(Entry)]
    kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]; kernel.OpenProcess.restype = w.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot == w.HANDLE(-1).value: raise RuntimeError('Could not check for a running game')
    target = str((Path(data)/'cache/build/build-vk/inksplash3.exe').resolve()).casefold()
    try:
        entry = Entry(); entry.size = ctypes.sizeof(entry)
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if entry.exe.casefold() == 'inksplash3.exe':
                process = kernel.OpenProcess(0x1000, False, entry.pid)
                if not process: raise RuntimeError('Could not check a running Inksplash3 process. Close the game first.')
                try:
                    path = ctypes.create_unicode_buffer(32768); size = w.DWORD(len(path))
                    if not kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
                        raise RuntimeError('Could not check a running Inksplash3 process. Close the game first.')
                    if path.value.casefold() == target: return True
                finally: kernel.CloseHandle(process)
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
        return False
    finally: kernel.CloseHandle(snapshot)


def skip(data):
    data = Path(data); save = data/'userdata/save/save.dat'
    if running_game(data): raise RuntimeError('Close the game before using Skip Tutorial.')
    if not save.is_file(): raise ValueError('Create your character once, quit the game, then use Skip Tutorial.')
    image = data/'cache/build/img/main.bin'
    if not image.is_file(): raise ValueError('Set up your v12.0.0 copy first.')
    with image.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != MAIN_SHA256:
            raise ValueError('Tutorial skip supports only the matching v12.0.0 image.')
        stream.seek(TABLE_OFFSET); table = struct.unpack('<32I', stream.read(128))
    raw = save.read_bytes(); updated = patch(raw, table)
    if updated == raw:
        print('Tutorial is already complete; no save was changed.', flush=True); return
    backup = data/'backups'/('tutorial-skip-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(parents=True)
    with (backup/'save.dat').open('xb') as stream: stream.write(raw)
    (backup/'info.json').write_text(json.dumps({'action':'skip opening tutorial', 'original_sha256':hashlib.sha256(raw).hexdigest()}, indent=2))
    name = None
    try:
        with tempfile.NamedTemporaryFile(prefix='tutorial-', suffix='.tmp', dir=save.parent, delete=False) as pending:
            name = Path(pending.name); pending.write(updated); pending.flush(); os.fsync(pending.fileno())
        if save.read_bytes() != raw: raise RuntimeError('The save changed during this operation. Close the game and try again.')
        if name.read_bytes() != updated: raise RuntimeError('Could not verify the prepared save')
        os.replace(name, save)
    finally:
        if name: name.unlink(missing_ok=True)
    print(f'Opening tutorial skipped. Backup: {backup / "save.dat"}', flush=True)
