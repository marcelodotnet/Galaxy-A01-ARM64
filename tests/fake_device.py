"""Simulated TWRP device and fixture for the offline flash_pair tests (no real device involved)."""
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import flash_pair as fp  # noqa: E402

BOOT, SUPER = 4096, 8192
BLOCKS = {'super': '/dev/block/mmcblk0p72', 'boot': '/dev/block/mmcblk0p62', 'vbmeta': '/dev/block/mmcblk0p17',
          'userdata': '/dev/block/mmcblk0p78', 'metadata': '/dev/block/mmcblk0p71'}
PROTECTED = ['efs', 'persist', 'dtbo']
GEOMETRY = {'boot': (BLOCKS['boot'], BOOT), 'super': (BLOCKS['super'], SUPER)}


INIT_NS = 'mnt:[4026531840]'


def sha(b):
    return hashlib.sha256(bytes(b)).hexdigest()


def with_nonce(out, script):
    """The canned scan bytes with @NONCE@ replaced by the nonce embedded in this scan's script."""
    nonce = re.search(r'a01-scan-([0-9a-f]{16})', script).group(1)
    return out.replace(b'@NONCE@', nonce.encode())


class Interrupted(fp.FlashError):
    pass


class FakeDevice:
    def __init__(self, images):
        self.parts = {
            BLOCKS['super']: bytearray(images['A']['super']), BLOCKS['boot']: bytearray(images['A']['boot']),
            BLOCKS['vbmeta']: bytearray(b'vbmeta' * 32), BLOCKS['userdata']: bytearray(b'userdata' * 64),
            BLOCKS['metadata']: bytearray(b'meta' * 64), '/dev/block/mmcblk0': bytearray(b'G' * 512 * 80),
            '/dev/block/bootdevice/by-name/misc': bytearray(2048),
        }
        for n in PROTECTED:
            self.parts[f'/dev/block/bootdevice/by-name/{n}'] = bytearray(n.encode() * 32)
        self.devnos = {b: f'179:{i}' for i, b in enumerate(sorted(self.parts))}
        self.boot = 'boot-1'
        self.mounts, self.opened, self.holders_of, self.dms = {'179:999'}, set(), {}, {}
        self.lock = None
        self.interrupt_on, self.corrupt_readback_of, self.corrupt_send_of = None, None, None
        self.lose_adb_after_write_of = None
        self.adb_down = False
        self.writes, self.reboots, self.staged = [], 0, []
        self.opened_for_write, self.drops = [], 0
        # Mount scan: by default the set above (one namespace, covered); with scan_bytes, the real
        # AdbDevice.mount_devnos / parse_mount_scan judge those raw bytes (revision 3 protocol; the
        # placeholder @NONCE@ is replaced by the nonce of each scan, as the remote script would do).
        self.exited_tasks, self.scan_bytes, self.scan_proc_root = [], None, '/proc'
        self.mount_namespaces, self.fd_namespaces = set(), set()
        self.fd_spaces = set()  # mount namespaces held by open descriptors (nsfs), reported by open_devnos

    def _alive(self):
        if self.adb_down:
            raise fp.FlashError('adb failed (1): device offline')

    def state(self): self._alive(); return 'recovery'
    def uid(self): return '0'
    def getprop(self, name): return {'ro.boot.em.model': 'SM-A015M', 'ro.bootloader': 'A015MUBS5CWI3'}.get(name, '')
    def boot_id(self): return self.boot
    def readlink(self, path):
        return {f'/dev/block/bootdevice/by-name/{k}': v for k, v in BLOCKS.items()}.get(path, path)
    def size(self, block): return len(self.parts[block])
    def devno(self, block): return self.devnos[block]

    def sha256(self, block, timeout=0):
        self._alive()
        if block == self.corrupt_readback_of and self.writes:
            return sha(b'corrupt')
        return sha(self.parts[block])

    def read(self, block, skip, count): return bytes(self.parts[block][skip * 512:(skip + count) * 512])
    def mount_devnos(self):
        self._alive()
        if self.scan_bytes is None:
            self.exited_tasks, self.mount_namespaces = [], {INIT_NS}
            return set(self.mounts)
        real = fp.AdbDevice('adb', 'SER123')
        real.proc_root = self.scan_proc_root
        real.exec_out = lambda script, timeout=0: with_nonce(self.scan_bytes, script)
        try:
            return real.mount_devnos()
        finally:
            self.exited_tasks, self.mount_namespaces = real.exited_tasks, real.mount_namespaces

    def open_devnos(self):
        self.fd_namespaces = set(self.fd_spaces)
        return set(self.opened)
    def holders(self, block): return list(self.holders_of.get(block, []))
    def dm_devices(self): return {k: dict(v) for k, v in self.dms.items()}
    def lpdump(self, block, slot): return 'super: 2048 .. 4096: vendor (8 sectors)\n'

    def lock_owner(self): self._alive(); return self.lock

    def lock_create(self, owner):
        if self.lock is not None:
            raise fp.FlashError('the device is reserved by another installer (device lock present)')
        self.lock = owner

    def lock_release(self, owner):
        if self.lock != owner:
            raise fp.FlashError('device lock is not held by this transaction')
        self.lock = None

    def probe(self, fh, size):
        data = fh.read()
        return sha(data), sha(data)

    def drop_caches(self):
        self._alive()
        self.drops += 1

    def transport_proof(self, fh, size, timeout=300):
        data = fh.read()
        return sha(data), sha(data[:size])

    def write_block(self, fh, block, size, timeout, allowed=()):
        self._alive()
        if block not in allowed:
            raise fp.FlashError(f'{block} is not writable under the active policy')
        self.opened_for_write.append(block)
        data = fh.read()
        if len(data) != size:
            raise fp.FlashError('size')
        if self.interrupt_on == block:
            self.parts[block][:size // 2] = data[:size // 2]
            self.interrupt_on = None
            raise Interrupted('incomplete stream; treat the target as partially written')
        self.parts[block][:] = data
        self.writes.append(block)
        if self.lose_adb_after_write_of == block:
            self.lose_adb_after_write_of = None
            self.adb_down = True
            raise Interrupted('adb lost after the last byte')
        if self.corrupt_send_of == block:
            return sha(b'other')
        return sha(data)

    def reboot_system(self):
        self.reboots += 1
        self.lock_at_reboot = self.lock
        self.lock = None  # TWRP's tmpfs (and the device lock) does not survive a reboot


def make_fixture(tmp, serial='SER123', policy='boot+super-legacy'):
    """Write images and a config into tmp; returns (cfg_path, images).

    policy 'boot+super-legacy': pairs A/B differ in boot and super (pre-r3 configurations).
    policy 'boot-only': B shares A's super (r3: only boot is ever written)."""
    tmp = Path(tmp)
    images = {'A': {'boot': b'a' * BOOT, 'super': b'A' * SUPER}, 'B': {'boot': b'b' * BOOT, 'super': b'B' * SUPER}}
    if policy == 'boot-only':
        images['B']['super'] = images['A']['super']
    pairs = {}
    for name, img in images.items():
        entry = {'order': ['super', 'boot'] if name == 'B' else ['boot', 'super']}
        for part, data in img.items():
            p = tmp / f'{name}-{part}.img'
            p.write_bytes(data)
            entry[part] = {'path': str(p), 'sha256': sha(data)}
        entry['super']['lp_sizes'] = {'vendor': 4096}
        pairs[name] = entry
    cfg = {'identity': {'ro.boot.em.model': 'SM-A015M', 'ro.bootloader': 'A015MUBS5CWI3'},
           'blocks': BLOCKS, 'sizes': {'boot': BOOT, 'super': SUPER}, 'protected': PROTECTED,
           'gpt': {'disk': '/dev/block/mmcblk0', 'primary_sectors': 34, 'backup_start': 40, 'backup_sectors': 33},
           'pairs': pairs, 'candidate': 'B', 'rollback': 'A', 'state_dir': str(tmp / 'state'),
           'expected_vbmeta': sha(b'vbmeta' * 32), 'adb': 'adb-not-used', 'serial': serial,
           'config_schema': 3, 'write_policy': policy}
    if policy == 'boot-only':
        cfg['known_super_sha256'] = sha(images['A']['super'])
    cfg_path = tmp / 'cfg.json'
    cfg_path.write_text(json.dumps(cfg))
    return cfg_path, images


def new_tmp():
    return Path(tempfile.mkdtemp(prefix='a01-flash-test-'))
