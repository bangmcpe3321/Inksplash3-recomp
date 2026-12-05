import contextlib
import hashlib
import io
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import tutorial

TABLE = tuple(range(32))


def fixture(done=False, legacy=True, member=None):
    member = b'\xc3' if done else b'\xc2' if member is None else member
    # Include an unrelated boolean, player-looking data and another saved section.
    plain = (b'MS\x00\x04\x00\x0c\x00\x00\x82\xce'+struct.pack('>I', tutorial.PROFILE_KEY)+
        b'\x82\xce'+struct.pack('>I', tutorial.TUTORIAL_KEY)+member+b'\xa6avatar\xa6custom'+
        b'\xa5other\xc2\x81\xa7section\x91\x7b')
    seed = 0x12345678; key, iv, bias = tutorial.material(seed, TABLE)
    body = tutorial.Cipher(key, legacy).ctr(plain, iv)
    return struct.pack('<II', seed, (tutorial.murmur(body, seed)+bias)&tutorial.MASK)+body, plain


class TutorialTests(unittest.TestCase):
    def test_known_aes256_and_murmur_vectors(self):
        cipher = tutorial.Cipher(bytes(range(32)))
        self.assertEqual(cipher.block(bytes.fromhex('00112233445566778899aabbccddeeff')).hex(),
                         '8ea2b7ca516745bfeafc49904b496089')
        self.assertEqual(tutorial.murmur(b'foo'), 0xf6a5c420)
        self.assertEqual(tutorial.murmur(b'IsDoneFirstBootSeq'), tutorial.TUTORIAL_KEY)

    def test_only_completion_byte_changes_in_both_cipher_modes(self):
        for legacy in (True, False):
            with self.subTest(legacy=legacy):
                original, plain = fixture(legacy=legacy)
                changed = tutorial.patch(original, TABLE)
                decoded, cipher, _, _, offset = tutorial.decode(changed, TABLE)
                self.assertEqual(cipher.legacy, legacy)
                self.assertEqual(len(changed), len(original))
                self.assertEqual([i for i,(a,b) in enumerate(zip(plain,decoded)) if a!=b], [offset])
                self.assertEqual(decoded[offset], 0xc3)
                self.assertEqual(tutorial.patch(changed,TABLE), changed)

    def test_corrupt_and_unsupported_saves_rejected(self):
        raw, _ = fixture(); damaged = bytearray(raw); damaged[-1] ^= 1
        with self.assertRaisesRegex(ValueError, 'checksum'): tutorial.patch(damaged, TABLE)
        with self.assertRaises(ValueError): tutorial.patch(b'bad', TABLE)
        raw, _ = fixture(member=b'\x01')
        with self.assertRaisesRegex(ValueError, 'boolean'): tutorial.patch(raw, TABLE)
        raw, plain = fixture()
        offset = tutorial.flag_offset(plain)
        with self.assertRaises(ValueError): tutorial.flag_offset(plain[:offset])
        with self.assertRaisesRegex(ValueError, 'unique'):
            tutorial.flag_offset(plain.replace(struct.pack('>I',tutorial.PROFILE_KEY),b'\x12\x34\x56\x78'))
        with self.assertRaisesRegex(ValueError, 'version'): tutorial.flag_offset(b'MS'+b'\0'*20)

    def test_duplicate_completion_members_are_rejected(self):
        plain = b'MS\x00\x04\x00\x0c\x00\x00\x81\xce'+struct.pack('>I',tutorial.PROFILE_KEY)+b'\x82'
        plain += (b'\xce'+struct.pack('>I',tutorial.TUTORIAL_KEY)+b'\xc2')*2
        with self.assertRaisesRegex(ValueError, 'unique'): tutorial.flag_offset(plain)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name)/'portable data'
        self.save = self.data/'userdata/save/save.dat'; self.save.parent.mkdir(parents=True)
        self.raw, _ = fixture(); self.save.write_bytes(self.raw)
        image = self.data/'cache/build/img/main.bin'; image.parent.mkdir(parents=True)
        image.write_bytes(struct.pack('<32I',*TABLE))
        for mock in (patch.object(tutorial,'MAIN_SHA256',hashlib.sha256(image.read_bytes()).hexdigest()),
                     patch.object(tutorial,'TABLE_OFFSET',0),patch.object(tutorial,'running_game',return_value=False)):
            mock.start(); self.addCleanup(mock.stop)

    def test_atomic_backup_and_idempotent_action(self):
        with contextlib.redirect_stdout(io.StringIO()): tutorial.skip(self.data)
        backups = list((self.data/'backups').glob('*/save.dat'))
        self.assertEqual(len(backups),1); self.assertEqual(backups[0].read_bytes(),self.raw)
        self.assertEqual(self.save.read_bytes(),tutorial.patch(self.raw,TABLE))
        with contextlib.redirect_stdout(io.StringIO()): tutorial.skip(self.data)
        self.assertEqual(len(list((self.data/'backups').glob('*/save.dat'))),1)

    def test_running_game_and_wrong_image_leave_save_untouched(self):
        with patch.object(tutorial,'running_game',return_value=True):
            with self.assertRaisesRegex(RuntimeError,'Close the game'): tutorial.skip(self.data)
        with patch.object(tutorial,'MAIN_SHA256','bad'):
            with self.assertRaisesRegex(ValueError,'matching'): tutorial.skip(self.data)
        self.assertEqual(self.save.read_bytes(),self.raw); self.assertFalse((self.data/'backups').exists())

    def test_failed_replace_keeps_original_and_backup(self):
        with patch.object(tutorial.os,'replace',side_effect=OSError('test write failure')):
            with self.assertRaises(OSError): tutorial.skip(self.data)
        self.assertEqual(self.save.read_bytes(),self.raw)
        self.assertEqual(next((self.data/'backups').glob('*/save.dat')).read_bytes(),self.raw)
        self.assertEqual(list(self.save.parent.glob('tutorial-*.tmp')),[])

    def test_concurrent_change_is_not_overwritten(self):
        real_patch = tutorial.patch
        def raced(raw,table):
            self.save.write_bytes(b'new save written by another process')
            return real_patch(raw,table)
        with patch.object(tutorial,'patch',side_effect=raced):
            with self.assertRaisesRegex(RuntimeError,'changed during'): tutorial.skip(self.data)
        self.assertEqual(self.save.read_bytes(),b'new save written by another process')


if __name__ == '__main__': unittest.main()
