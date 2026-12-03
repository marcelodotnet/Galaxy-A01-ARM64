"""Regression tests for scripts/flash_super.py with a simulated TWRP device.

They cover the v0.2.0 review blockers: checks that survive python -O, stale or altered preflight
reports, revalidation immediately before the write, automated rollback, and partial-write recovery.
"""
import ast
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.flash_super import FlashError, Flasher, load_config

ROOT = Path(__file__).resolve().parents[1]
SUPER = 64 * 1024
BLOCKS = {'super': '/dev/block/mmcblk0p72', 'boot': '/dev/block/mmcblk0p62', 'vbmeta': '/dev/block/mmcblk0p60',
          'userdata': '/dev/block/mmcblk0p78', 'metadata': '/dev/block/mmcblk0p71'}
PROTECTED = ['efs', 'persist', 'persistent']


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


class FakeDevice:
    """In-memory recovery: block contents, mounts, BCB and transport faults are controllable."""

    def __init__(self, images):
        self.images = images
        self.parts = {
            BLOCKS['super']: bytearray(images['v0.1.0']['data']),
            BLOCKS['boot']: bytearray(b'boot' * 64), BLOCKS['vbmeta']: bytearray(b'vbmeta' * 32),
            BLOCKS['userdata']: bytearray(b'userdata' * 64), BLOCKS['metadata']: bytearray(b'meta' * 64),
            '/dev/block/mmcblk0': bytearray(b'G' * 512 * 80),
            '/dev/block/bootdevice/by-name/misc': bytearray(2048),
        }
        for name in PROTECTED:
            self.parts[f'/dev/block/bootdevice/by-name/{name}'] = bytearray(name.encode() * 32)
        self.boot = 'boot-1'
        self.mounts = []
        self.fail_after = None
        self.corrupt_readback = False
        self.corrupt_probe = False
        self.touch_userdata_on_write = False
        self.writes = 0

    def state(self):
        return 'recovery'

    def uid(self):
        return '0'

    def getprop(self, name):
        return {'ro.boot.em.model': 'SM-A015M', 'ro.bootloader': 'A015MUBS5CWI3'}.get(name, '')

    def boot_id(self):
        return self.boot

    def readlink(self, path):
        names = {f'/dev/block/bootdevice/by-name/{k}': v for k, v in BLOCKS.items()}
        return names.get(path, path)

    def size(self, block):
        return len(self.parts[block])

    def sha256(self, block, timeout=0):
        if block == BLOCKS['super'] and self.corrupt_readback and self.writes:
            return sha(b'corrupt')
        return sha(self.parts[block])

    def read(self, block, skip, count):
        return bytes(self.parts[block][skip * 512:(skip + count) * 512])

    def mounted(self, blocks):
        return [m for m in self.mounts if m in blocks]

    def holders(self, block):
        return ''

    def dm_devices(self):
        return {}

    def open_fds_to(self, paths):
        return []

    def lpdump(self, block, slot):
        current = sha(self.parts[BLOCKS['super']])
        for image in self.images.values():
            if image['sha256'] == current:
                return '\n'.join(f'super: 2048 .. 9999: {n} ({s // 512} sectors)' for n, s in image['lp_sizes'].items())
        return 'corrupt'

    def probe(self, local):
        data = Path(local).read_bytes()
        return sha(data + b'x') if self.corrupt_probe else sha(data)

    def write_super(self, local, block, size):
        self.writes += 1
        data = Path(local).read_bytes()
        if self.fail_after is not None:
            self.parts[block][:self.fail_after] = data[:self.fail_after]
            raise FlashError('incomplete stream; treat the target as partially written')
        self.parts[block][:] = data
        if self.touch_userdata_on_write:
            self.parts[BLOCKS['userdata']][0] ^= 1


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


class FlashSuperTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        images = {}
        for name, fill, sizes in (('v0.1.0', b'\x01', {'system': 32768, 'vendor': 16384}),
                                  ('v0.2.0', b'\x02', {'system': 40960, 'vendor': 16384})):
            data = fill * SUPER
            path = self.tmp / f'{name}.raw'
            path.write_bytes(data)
            images[name] = {'path': str(path), 'sha256': sha(data), 'lp_sizes': sizes, 'data': data}
        self.dev = FakeDevice(images)
        cfg = {
            'adb': 'unused', 'serial': 'unused', 'state_dir': str(self.tmp / 'state'),
            'identity': {'ro.boot.em.model': 'SM-A015M', 'ro.bootloader': 'A015MUBS5CWI3'},
            'blocks': BLOCKS, 'sizes': {'super': SUPER}, 'protected': PROTECTED,
            'expected': {'boot': sha(self.dev.parts[BLOCKS['boot']]), 'vbmeta': sha(self.dev.parts[BLOCKS['vbmeta']])},
            'gpt': {'disk': '/dev/block/mmcblk0', 'primary_sectors': 34, 'backup_start': 47, 'backup_sectors': 33},
            'images': {k: {x: y for x, y in v.items() if x != 'data'} for k, v in images.items()},
        }
        cfg_path = self.tmp / 'config.json'
        cfg_path.write_text(json.dumps(cfg))
        self.cfg = load_config(cfg_path)
        self.clock = Clock()
        self.flasher = Flasher(self.cfg, self.dev, self.clock)
        self.sha = {k: v['sha256'] for k, v in images.items()}

    def active(self):
        return self.flasher.classify(sha(self.dev.parts[BLOCKS['super']]))

    def install(self, target, recover=False):
        self.flasher.preflight(target, recover)
        return self.flasher.deploy(target, self.sha[target], recover)

    # Blocker 3: automated rollback in both directions through the same verified path.
    def test_candidate_then_rollback(self):
        self.assertEqual(self.install('v0.2.0')['status'], 'complete')
        self.assertEqual(self.active(), 'v0.2.0')
        self.assertEqual(self.install('v0.1.0')['status'], 'complete')
        self.assertEqual(self.active(), 'v0.1.0')

    def test_refuses_target_already_active(self):
        with self.assertRaisesRegex(FlashError, 'already active'):
            self.flasher.preflight('v0.1.0')

    # Blocker 2: no deploy without a fresh, intact, single-use preflight from the same session.
    def test_deploy_requires_preflight(self):
        with self.assertRaisesRegex(FlashError, 'run preflight first'):
            self.flasher.deploy('v0.2.0', self.sha['v0.2.0'])
        self.assertEqual(self.dev.writes, 0)

    def test_expired_preflight(self):
        self.flasher.preflight('v0.2.0')
        self.clock.now += 1801
        with self.assertRaisesRegex(FlashError, 'old'):
            self.flasher.deploy('v0.2.0', self.sha['v0.2.0'])
        self.assertEqual(self.dev.writes, 0)

    def test_modified_preflight(self):
        self.flasher.preflight('v0.2.0')
        path = Path(self.cfg['state_dir']) / 'preflight.json'
        report = json.loads(path.read_text())
        report['snapshot']['protected']['efs'] = '0' * 64
        path.write_text(json.dumps(report))
        with self.assertRaisesRegex(FlashError, 'modified'):
            self.flasher.deploy('v0.2.0', self.sha['v0.2.0'])
        self.assertEqual(self.dev.writes, 0)

    def test_preflight_is_single_use(self):
        self.install('v0.2.0')
        with self.assertRaisesRegex(FlashError, 'run preflight first'):
            self.flasher.deploy('v0.2.0', self.sha['v0.2.0'])

    def test_preflight_for_other_target(self):
        self.flasher.preflight('v0.2.0')
        with self.assertRaises(FlashError):
            self.flasher.deploy('v0.1.0', self.sha['v0.1.0'])
        self.assertEqual(self.dev.writes, 0)

    def test_wrong_confirmation(self):
        self.flasher.preflight('v0.2.0')
        with self.assertRaisesRegex(FlashError, 'confirmation'):
            self.flasher.deploy('v0.2.0', self.sha['v0.1.0'])
        self.assertEqual(self.dev.writes, 0)

    def test_revalidation_detects_changes_before_write(self):
        changes = {
            'recovery restarted': lambda d: setattr(d, 'boot', 'boot-2'),
            'protected partition': lambda d: d.parts['/dev/block/bootdevice/by-name/persistent'].__setitem__(0, 0),
            'active super': lambda d: d.parts[BLOCKS['super']].__setitem__(0, 9),
            'backup GPT': lambda d: d.parts['/dev/block/mmcblk0'].__setitem__(47 * 512, 0),
            'userdata': lambda d: d.parts[BLOCKS['userdata']].__setitem__(0, 0),
            'mounted userdata': lambda d: d.mounts.append(BLOCKS['userdata']),
            'BCB command': lambda d: d.parts['/dev/block/bootdevice/by-name/misc'].__setitem__(0, 98),
            'local target image': lambda d: Path(d.images['v0.2.0']['path']).write_bytes(b'\x03' * SUPER),
        }
        for label, change in changes.items():
            with self.subTest(label=label):
                self.setUp()
                self.flasher.preflight('v0.2.0')
                change(self.dev)
                with self.assertRaises(FlashError):
                    self.flasher.deploy('v0.2.0', self.sha['v0.2.0'])
                self.assertEqual(self.dev.writes, 0)

    def test_transport_probe_failure_stops_before_write(self):
        self.flasher.preflight('v0.2.0')
        self.dev.corrupt_probe = True
        with self.assertRaisesRegex(FlashError, 'probe'):
            self.flasher.deploy('v0.2.0', self.sha['v0.2.0'])
        self.assertEqual(self.dev.writes, 0)

    # Blocker 3: an interrupted write leaves a journal; only explicit recovery may continue.
    def test_partial_write_recovery_to_either_image(self):
        for target in ('v0.2.0', 'v0.1.0'):
            with self.subTest(target=target):
                self.setUp()
                self.flasher.preflight('v0.2.0')
                self.dev.fail_after = SUPER // 2
                with self.assertRaisesRegex(FlashError, 'partially written'):
                    self.flasher.deploy('v0.2.0', self.sha['v0.2.0'])
                self.dev.fail_after = None
                self.assertIsNone(self.active())
                self.assertEqual(self.flasher.journal()['status'], 'writing')
                with self.assertRaisesRegex(FlashError, 'recover-partial'):
                    self.flasher.preflight(target)
                self.assertEqual(self.install(target, recover=True)['status'], 'complete')
                self.assertEqual(self.active(), target)
                self.assertEqual(self.flasher.journal()['status'], 'complete')

    def test_recovery_mode_needs_unknown_super(self):
        with self.assertRaisesRegex(FlashError, 'only for a super'):
            self.flasher.preflight('v0.2.0', recover_partial=True)

    def test_unknown_super_without_journal(self):
        self.dev.parts[BLOCKS['super']][0] = 7
        with self.assertRaisesRegex(FlashError, 'no unfinished write'):
            self.flasher.preflight('v0.2.0', recover_partial=True)

    def test_readback_mismatch_keeps_journal_open(self):
        self.flasher.preflight('v0.2.0')
        self.dev.corrupt_readback = True
        with self.assertRaisesRegex(FlashError, 'readback'):
            self.flasher.deploy('v0.2.0', self.sha['v0.2.0'])
        self.assertEqual(self.flasher.journal()['status'], 'writing')

    def test_change_during_write_is_reported(self):
        self.flasher.preflight('v0.2.0')
        self.dev.touch_userdata_on_write = True
        with self.assertRaisesRegex(FlashError, 'userdata changed during the write'):
            self.flasher.deploy('v0.2.0', self.sha['v0.2.0'])


# Blocker 1: explicit checks that survive optimized bytecode.
OPTIMIZED_SCENARIO = '''
import sys
sys.path.insert(0, {root!r})
from tests.test_flash_super import FlashSuperTests
from scripts.flash_super import FlashError
case = FlashSuperTests('test_candidate_then_rollback')
case.setUp()
failures = 0
attempts = (
    lambda: case.flasher.deploy('v0.2.0', case.sha['v0.2.0']),
    lambda: (case.flasher.preflight('v0.2.0'), case.flasher.deploy('v0.2.0', case.sha['v0.1.0'])),
    lambda: (case.dev.parts['/dev/block/bootdevice/by-name/efs'].__setitem__(0, 0),
             case.flasher.deploy('v0.2.0', case.sha['v0.2.0'])),
)
for attempt in attempts:
    try:
        attempt()
    except FlashError:
        failures += 1
print('optimize', sys.flags.optimize, 'failures', failures, 'writes', case.dev.writes)
sys.exit(0 if failures == 3 and case.dev.writes == 0 else 1)
'''


class OptimizedModeTests(unittest.TestCase):
    def test_checks_run_under_python_O_and_OO(self):
        for flag, level in (('-O', 1), ('-OO', 2)):
            with self.subTest(flag=flag):
                proc = subprocess.run([sys.executable, flag, '-B', '-c', OPTIMIZED_SCENARIO.format(root=str(ROOT))],
                                      capture_output=True, text=True, cwd=ROOT)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn(f'optimize {level} failures 3 writes 0', proc.stdout)

    def test_cli_help_under_optimized_python(self):
        for flag in ('-O', '-OO'):
            for script in ('flash_super.py', 'build_gapps_core.py', 'build_gms_overlay.py'):
                with self.subTest(flag=flag, script=script):
                    proc = subprocess.run([sys.executable, flag, '-B', str(ROOT / 'scripts' / script), '--help'],
                                          capture_output=True, text=True, cwd=ROOT, timeout=15)
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertIn('usage:', proc.stdout)

    def test_scripts_contain_no_assert_statements(self):
        for name in ('flash_super.py', 'build_gapps_core.py', 'build_gms_overlay.py'):
            with self.subTest(script=name):
                tree = ast.parse((ROOT / 'scripts' / name).read_text(encoding='utf-8'))
                self.assertFalse([n.lineno for n in ast.walk(tree) if isinstance(n, ast.Assert)])


if __name__ == '__main__':
    unittest.main()
