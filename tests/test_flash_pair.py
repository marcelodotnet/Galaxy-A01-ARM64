"""Offline tests for scripts/flash_pair.py (revision 2) with a simulated TWRP device.

Covers: happy path and write order; single-use, stale, tampered and claimed preflight; per-device
mutual exclusion (host lock in-process and cross-process, device lock across state dirs/hosts);
durable journal and persistence failures; an interruption before and after EVERY journal record and
inside every write, followed by recovery towards either pair (deploy --recover or reconcile);
preservation reference across resumptions; strict occupancy parsing; streaming return codes and the
binding between validated and streamed image; config schema; every forbidden reboot (A/B, B/A,
unknown); the real CLI under python, -O and -OO.
Run from D:/Galaxy-A01/Kernel/v0.3.0:  python3 -B -m unittest tests.test_flash_pair -v
"""
import importlib.util
import io
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

try:
    import fcntl  # POSIX only (the pipe-pressure tests)
except ImportError:
    fcntl = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_device as fd  # noqa: E402
from fake_device import BLOCKS, BOOT, SUPER, FakeDevice, fp, sha  # noqa: E402
from flash_pair import FlashError, PairFlasher, load_config, pair_digest  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class Crash(Exception):
    """Simulated host power loss: not a FlashError, nothing in the tool may catch it."""


class CrashingFlasher(PairFlasher):
    """Raises Crash just before or just after a given journal record becomes durable."""
    crash = None  # ('before'|'after', status, part)

    def _journal(self, **fields):
        part = fields.get('current') or (fields.get('done') or [None])[-1]
        key = (fields.get('status'), part)
        if self.crash and self.crash[0] == 'before' and self.crash[1:] == key:
            self.crash = None
            raise Crash(key)
        result = super()._journal(**fields)
        if self.crash and self.crash[0] == 'after' and self.crash[1:] == key:
            self.crash = None
            raise Crash(key)
        return result


class Base(unittest.TestCase):
    policy = 'boot+super-legacy'  # r2-style pairs (boot and super differ); boot-only classes override

    def setUp(self):
        # Saved once: several tests call setUp() again per sub-case, which must not capture the fake geometry.
        if not hasattr(self, '_geom'):
            self._geom = fp.EXPECTED_GEOMETRY
        fp.EXPECTED_GEOMETRY = fd.GEOMETRY
        self.tmp = fd.new_tmp()
        self.cfg_path, self.images = fd.make_fixture(self.tmp, policy=self.policy)
        self.cfg = load_config(self.cfg_path)
        self.dev = FakeDevice(self.images)
        self.now = [1000.0]
        self.f = self.flasher()

    def tearDown(self):
        fp.EXPECTED_GEOMETRY = self._geom

    def flasher(self, cls=PairFlasher, cfg=None, lock_root=None, dev=None):
        return cls(cfg or self.cfg, dev or self.dev, clock=lambda: self.now[0], serial='SER123',
                   lock_root=lock_root or self.tmp / 'locks')

    def digest(self, t, f=None):
        """The authorization to confirm: the digest of the pending preflight report (r3c)."""
        p = (f or self.f).preflight_path
        return json.loads(p.read_text())['digest'] if p.exists() else 'no-preflight'

    def run_deploy(self, t, recover=False, f=None):
        f = f or self.f
        report = f.preflight(t, recover)
        return f.deploy(t, report['digest'], recover)

    def state(self):
        return self.f.status()['state']

    def recover_to(self, target, f=None):
        """Operator procedure of IMPLANTACAO-DS-FULL.md section 5 after any interruption."""
        f = f or self.f
        st = f.status()
        if f.unfinished():
            if st['state'] == f'intact:{target}':
                f.reconcile(target)
            else:
                self.run_deploy(target, recover=True, f=f)
        elif st['state'] != f'intact:{target}':
            self.run_deploy(target, f=f)
        self.assertEqual(f.status()['state'], f'intact:{target}')
        f.reboot(target)


class HappyPath(Base):
    def test_deploy_B_writes_super_then_boot_and_allows_reboot(self):
        self.assertEqual(self.state(), 'intact:A')
        r = self.run_deploy('B')
        self.assertEqual(r['status'], 'complete')
        self.assertEqual(self.dev.writes, [BLOCKS['super'], BLOCKS['boot']])
        self.assertEqual(self.state(), 'intact:B')
        self.assertEqual(self.dev.reboots, 0, 'deploy must never reboot')
        self.assertIsNone(self.dev.lock, 'device lock released at completion')
        self.f.reboot('B')
        self.assertEqual(self.dev.reboots, 1)

    def test_rollback_to_A_writes_boot_then_super(self):
        self.run_deploy('B')
        self.dev.writes.clear()
        self.run_deploy('A')
        self.assertEqual(self.dev.writes, [BLOCKS['boot'], BLOCKS['super']])
        self.assertEqual(self.state(), 'intact:A')

    def test_nothing_is_staged_on_device(self):
        self.run_deploy('B')
        self.assertEqual(self.dev.staged, [])

    def test_journal_records_transaction_identity_and_reference(self):
        self.run_deploy('B')
        j = self.f.journal()
        self.assertRegex(j['txn'], r'^[0-9a-f]{32}$')
        self.assertEqual(j['serial'], 'SER123')
        self.assertEqual(j['identity']['ro.bootloader'], 'A015MUBS5CWI3')
        self.assertEqual(set(j['reference']), set(fp.REFERENCE_KEYS))
        statuses = [h.get('status') for h in j['history']]
        self.assertEqual(statuses, ['started', 'writing', 'written', 'step-done', 'writing', 'written', 'step-done', 'complete'])


class Preflight(Base):
    def test_single_use(self):
        self.run_deploy('B')
        with self.assertRaisesRegex(FlashError, 'no unused preflight'):
            self.f.deploy('B', self.digest('B'))

    def test_claimed_even_when_a_later_check_fails(self):
        self.f.preflight('B')
        with self.assertRaisesRegex(FlashError, 'confirmation'):
            self.f.deploy('B', pair_digest(self.cfg['pairs']['B']))  # the old pair digest is no longer accepted
        with self.assertRaisesRegex(FlashError, 'no unused preflight'):
            self.f.deploy('B', self.digest('B'))
        self.assertEqual(self.dev.writes, [])

    def test_stale(self):
        self.f.preflight('B')
        self.now[0] += 1801
        with self.assertRaisesRegex(FlashError, 'old'):
            self.f.deploy('B', self.digest('B'))

    def test_tampered(self):
        self.f.preflight('B')
        p = self.f.preflight_path
        d = json.loads(p.read_text()); d['steps'] = ['boot']; p.write_text(json.dumps(d))
        with self.assertRaisesRegex(FlashError, 'modified'):
            self.f.deploy('B', self.digest('B'))

    def test_device_changed_between_preflight_and_deploy(self):
        self.f.preflight('B')
        self.dev.parts['/dev/block/bootdevice/by-name/efs'][0] ^= 1
        with self.assertRaisesRegex(FlashError, 'protected changed'):
            self.f.deploy('B', self.digest('B'))
        self.assertEqual(self.dev.writes, [])

    def test_recovery_restarted(self):
        self.f.preflight('B')
        self.dev.boot = 'boot-2'
        self.dev.lock = None  # tmpfs is cleared by a TWRP restart
        with self.assertRaisesRegex(FlashError, 'device lock|restarted'):
            self.f.deploy('B', self.digest('B'))
        self.assertEqual(self.dev.writes, [])

    def test_already_intact(self):
        with self.assertRaisesRegex(FlashError, 'already intact'):
            self.f.preflight('A')

    def test_both_local_pairs_validated(self):
        Path(self.cfg['pairs']['A']['boot']['path']).write_bytes(b'x' * BOOT)
        with self.assertRaisesRegex(FlashError, 'local A boot file hash'):
            self.f.preflight('B')

    def test_image_changed_after_validation_is_not_streamed(self):
        self.f.preflight('B')
        real = PairFlasher.check_images

        def swap(this):
            real(this)
            Path(self.cfg['pairs']['B']['super']['path']).write_bytes(b'Z' * SUPER)
        with mock.patch.object(PairFlasher, 'check_images', swap):
            with self.assertRaisesRegex(FlashError, 'differs from configuration at open time'):
                self.f.deploy('B', self.digest('B'))
        self.assertEqual(self.dev.writes, [])


class MutualExclusion(Base):
    def test_host_lock_blocks_a_second_process_on_the_same_device(self):
        with fp.HostLock('SER123', self.tmp / 'locks'):
            for call in (lambda: self.f.status(), lambda: self.f.preflight('B'), lambda: self.f.reboot('A')):
                with self.assertRaisesRegex(FlashError, 'another installer process'):
                    call()

    def test_host_lock_is_independent_of_state_dir(self):
        other = self.flasher(cfg=dict(self.cfg, state_dir=str(self.tmp / 'other-state')))
        with other.locked():
            with self.assertRaisesRegex(FlashError, 'another installer process'):
                self.f.preflight('B')

    def test_host_lock_across_processes(self):
        code = ('import sys, time; sys.path.insert(0, sys.argv[1]); import flash_pair as fp\n'
                'with fp.HostLock("SER123", sys.argv[2]):\n    print("held", flush=True); time.sleep(30)')
        proc = subprocess.Popen([sys.executable, '-c', code, str(ROOT / 'scripts'), str(self.tmp / 'locks')],
                                stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(), 'held')
            with self.assertRaisesRegex(FlashError, 'another installer process'):
                self.f.preflight('B')
        finally:
            proc.kill()
            proc.wait()
            proc.stdout.close()
        self.f.preflight('B')  # released when the holder dies

    def test_device_lock_blocks_another_host_from_preflight_to_completion(self):
        other = self.flasher(cfg=dict(self.cfg, state_dir=str(self.tmp / 'host2')), lock_root=self.tmp / 'locks2')
        self.f.preflight('B')
        with self.assertRaisesRegex(FlashError, 'reserved by another installer'):
            other.preflight('B')
        with self.assertRaisesRegex(FlashError, 'reserved by another installer'):
            other.reboot('A')
        self.f.deploy('B', self.digest('B'))
        self.assertIsNone(self.dev.lock)
        other.reboot('B')  # free again once complete (other has no journal; pair intact)

    def test_device_lock_blocks_another_host_during_interrupted_write(self):
        other = self.flasher(cfg=dict(self.cfg, state_dir=str(self.tmp / 'host2')), lock_root=self.tmp / 'locks2')
        self.dev.interrupt_on = BLOCKS['super']
        with self.assertRaises(FlashError):
            self.run_deploy('B')
        with self.assertRaisesRegex(FlashError, 'reserved by another installer'):
            other.preflight('A')
        self.recover_to('B')

    def test_deploy_needs_the_reservation_lock(self):
        self.f.preflight('B')
        self.dev.lock = 'f' * 32
        with self.assertRaisesRegex(FlashError, 'not held by this reservation'):
            self.f.deploy('B', self.digest('B'))
        self.assertEqual(self.dev.writes, [])

    def test_claim_is_atomic(self):
        src = self.tmp / 'r.json'
        src.write_text('{}')
        fp.claim_durable(src, self.tmp / 'c1.json')
        with self.assertRaisesRegex(FlashError, 'no unused preflight'):
            fp.claim_durable(src, self.tmp / 'c2.json')


class Persistence(Base):
    def test_fsync_failure_before_any_write_stops(self):
        self.f.preflight('B')
        real_fsync, real_claim, claimed = fp.os.fsync, fp.claim_durable, []

        def claim(src, dst):
            real_claim(src, dst)
            claimed.append(dst)

        def failing(fd_):
            if claimed:  # every fsync after the claim fails: the first journal record cannot persist
                raise OSError(5, 'EIO')
            return real_fsync(fd_)
        with mock.patch.object(fp, 'claim_durable', claim), mock.patch.object(fp.os, 'fsync', failing):
            with self.assertRaisesRegex(FlashError, 'could not persist journal.json'):
                self.f.deploy('B', self.digest('B'))
        self.assertEqual(self.dev.writes, [])
        self.assertIsNone(self.f.journal())
        self.assertEqual(list(self.f.state_dir.glob('.*.tmp')), [], 'temporary files cleaned up')

    def test_intent_not_durable_means_no_write(self):
        class F(PairFlasher):
            def _journal(this, **fields):
                if fields.get('status') == 'writing':
                    with mock.patch.object(fp.os, 'fsync', side_effect=OSError(28, 'ENOSPC')):
                        return super()._journal(**fields)
                return super()._journal(**fields)
        f = self.flasher(cls=F)
        f.preflight('B')
        with self.assertRaisesRegex(FlashError, 'could not persist'):
            f.deploy('B', self.digest('B', f))
        self.assertEqual(self.dev.writes, [])
        self.assertEqual(f.journal()['status'], 'started')
        self.recover_to('B', self.f)

    def test_write_durable_keeps_previous_content_on_failure(self):
        p = self.tmp / 'j.json'
        fp.write_durable(p, b'one')
        with mock.patch.object(fp.os, 'fsync', side_effect=OSError(5, 'EIO')):
            with self.assertRaises(FlashError):
                fp.write_durable(p, b'two')
        self.assertEqual(p.read_bytes(), b'one')
        self.assertEqual(list(self.tmp.glob('.*.tmp')), [])

    def test_corrupt_journal_stops(self):
        self.run_deploy('B')
        self.f.journal_path.write_text('{broken')
        with self.assertRaisesRegex(FlashError, 'journal unreadable'):
            self.f.reboot('B')


def boundaries(order):
    """Every journal boundary of a deploy in the given order."""
    out = [('before', 'started', None), ('after', 'started', None)]
    for part in order:
        out += [('before', 'writing', part), ('after', 'writing', part), ('before', 'written', part),
                ('after', 'written', part), ('before', 'step-done', part), ('after', 'step-done', part)]
    out += [('before', 'complete', None), ('after', 'complete', None)]
    return out


class InterruptionMatrix(Base):
    """Crash before/after each record, then: no forbidden reboot, and recovery to either pair."""

    def _crash_deploy(self, target, point, start_from_B=False):
        f = self.flasher(cls=CrashingFlasher)
        if start_from_B:
            self.run_deploy('B', f=f)
            f.reboot('B')
        f.crash = point
        with self.assertRaises(Crash):
            self.run_deploy(target, f=f)
        f.crash = None
        return f

    def _assert_no_unsafe_reboot(self, f, reboots_before):
        st = f.status()
        for t in ('A', 'B'):
            if not (st['state'] == f'intact:{t}' and not f.unfinished()):
                with self.assertRaisesRegex(FlashError, 'refusing to reboot'):
                    f.reboot(t)
        self.assertEqual(self.dev.reboots, reboots_before)

    def _matrix(self, target, order, start_from_B):
        n = 0
        for point in boundaries(order):
            for goal in ('A', 'B'):
                with self.subTest(point=point, goal=goal):
                    self.setUp()
                    f = self._crash_deploy(target, point, start_from_B)
                    self._assert_no_unsafe_reboot(f, self.dev.reboots)
                    self.recover_to(goal, f)
                    n += 1
        return n

    def test_every_boundary_of_deploy_B(self):
        self.assertEqual(self._matrix('B', ['super', 'boot'], False), 32)

    def test_every_boundary_of_rollback_A(self):
        self.assertEqual(self._matrix('A', ['boot', 'super'], True), 32)

    def test_inside_each_write(self):
        for part, goal in (('super', 'B'), ('super', 'A'), ('boot', 'B'), ('boot', 'A')):
            with self.subTest(part=part, goal=goal):
                self.setUp()
                self.dev.interrupt_on = BLOCKS[part]
                with self.assertRaises(FlashError):
                    self.run_deploy('B')
                self.assertEqual(self.f.journal()['status'], 'writing')
                self._assert_no_unsafe_reboot(self.f, 0)
                self.recover_to(goal)

    def test_adb_lost_after_last_byte_then_recovery_restart(self):
        self.dev.lose_adb_after_write_of = BLOCKS['boot']
        with self.assertRaises(FlashError):
            self.run_deploy('B')
        self.assertEqual(self.f.journal()['status'], 'writing')
        self.dev.adb_down = False
        self.dev.boot, self.dev.lock = 'boot-2', None  # TWRP restarted, tmpfs cleared
        self.assertEqual(self.state(), 'intact:B')
        with self.assertRaisesRegex(FlashError, 'refusing to reboot'):
            self.f.reboot('B')
        self.f.reconcile('B')
        self.f.reboot('B')
        self.assertEqual(self.dev.reboots, 1)

    def test_stop_between_last_readback_and_complete_reconciles_without_writing(self):
        f = self.flasher(cls=CrashingFlasher)
        f.crash = ('after', 'step-done', 'boot')
        with self.assertRaises(Crash):
            self.run_deploy('B', f=f)
        writes = list(self.dev.writes)
        with self.assertRaisesRegex(FlashError, 'already intact'):
            f.preflight('B', recover=True)
        with self.assertRaisesRegex(FlashError, 'refusing to reboot'):
            f.reboot('B')
        r = f.reconcile('B')
        self.assertEqual((r['status'], r['state_after']), ('complete', 'intact:B'))
        self.assertEqual(self.dev.writes, writes, 'reconcile writes no partition')
        f.reboot('B')


class PreservationReference(Base):
    def _interrupt(self):
        self.dev.interrupt_on = BLOCKS['boot']
        with self.assertRaises(FlashError):
            self.run_deploy('B')

    def test_recovery_compares_with_original_reference(self):
        self._interrupt()
        ref = self.f.journal()['reference']
        self.dev.parts['/dev/block/bootdevice/by-name/persist'][0] ^= 1
        with self.assertRaisesRegex(FlashError, 'protected differs from the transaction reference'):
            self.run_deploy('B', recover=True)
        self.assertEqual(self.f.journal()['reference'], ref, 'reference never replaced by a new reading')

    def test_reconcile_refuses_protected_change(self):
        self._interrupt()
        self.dev.parts[BLOCKS['boot']][:] = self.images['B']['boot']
        self.dev.parts[BLOCKS['vbmeta']][0] ^= 1
        with self.assertRaisesRegex(FlashError, 'vbmeta'):
            self.f.reconcile('B')

    def test_userdata_change_needs_explicit_acknowledgement(self):
        self._interrupt()
        self.dev.parts[BLOCKS['boot']][:] = self.images['B']['boot']
        self.dev.parts[BLOCKS['userdata']][0] ^= 1  # e.g. TWRP mounted data in between
        with self.assertRaisesRegex(FlashError, 'userdata differs'):
            self.f.reconcile('B')
        with self.assertRaisesRegex(FlashError, 'may be acknowledged'):
            self.f.reconcile('B', ['vbmeta'])
        self.f.reconcile('B', ['userdata'])
        self.assertEqual(self.f.journal()['acknowledged'], ['userdata'])
        self.f.reboot('B')

    def test_reboot_checks_reference(self):
        self.run_deploy('B')
        self.dev.parts['/dev/block/bootdevice/by-name/efs'][0] ^= 1
        with self.assertRaisesRegex(FlashError, 'protected differs'):
            self.f.reboot('B')


class Guards(Base):
    def test_physical_size_divergent(self):
        self.dev.parts[BLOCKS['boot']] = bytearray(self.images['A']['boot'] + b'\0' * 512)
        with self.assertRaisesRegex(FlashError, 'physical size'):
            self.f.preflight('B')

    def test_bcb_pending(self):
        self.dev.parts['/dev/block/bootdevice/by-name/misc'][:4] = b'boot'
        with self.assertRaisesRegex(FlashError, 'BCB'):
            self.f.preflight('B')
        with self.assertRaisesRegex(FlashError, 'BCB'):
            self.f.reboot('A')

    def test_userdata_mounted(self):
        self.dev.mounts.add(self.dev.devnos[BLOCKS['userdata']])
        with self.assertRaisesRegex(FlashError, 'mounted'):
            self.f.preflight('B')

    def test_super_has_holders(self):
        self.dev.holders_of[BLOCKS['super']] = ['dm-0']
        with self.assertRaisesRegex(FlashError, 'holders'):
            self.f.preflight('B')

    def test_logical_partition_mapped_and_mounted(self):
        self.dev.dms = {'dm-0': {'name': 'vendor', 'devno': '253:0', 'holders': [], 'slaves': ['mmcblk0p72']}}
        self.dev.mounts.add('253:0')
        with self.assertRaisesRegex(FlashError, 'dm-0:vendor'):
            self.f.preflight('B')

    def test_logical_partition_open(self):
        self.dev.dms = {'dm-1': {'name': 'system', 'devno': '253:1', 'holders': [], 'slaves': ['mmcblk0p72']}}
        self.dev.opened.add('253:1')
        with self.assertRaisesRegex(FlashError, 'holds'):
            self.f.preflight('B')

    def test_super_open_under_any_alias(self):
        self.dev.opened.add(self.dev.devnos[BLOCKS['super']])
        with self.assertRaisesRegex(FlashError, 'holds'):
            self.f.preflight('B')

    def test_mapping_over_boot_refused(self):
        self.dev.dms = {'dm-2': {'name': 'x', 'devno': '253:2', 'holders': [], 'slaves': ['mmcblk0p62']}}
        with self.assertRaisesRegex(FlashError, 'maps boot'):
            self.f.preflight('B')

    def test_mount_scan_failure_is_not_absence(self):
        def boom():
            raise FlashError('remote listing did not complete')
        self.dev.mount_devnos = boom
        with self.assertRaisesRegex(FlashError, 'did not complete'):
            self.f.preflight('B')

    def test_bytes_sent_differ(self):
        self.dev.corrupt_send_of = BLOCKS['super']
        with self.assertRaisesRegex(FlashError, 'bytes sent differ'):
            self.run_deploy('B')
        with self.assertRaisesRegex(FlashError, 'refusing to reboot'):
            self.f.reboot('B')

    def test_readback_mismatch_stops_and_blocks_reboot(self):
        self.dev.corrupt_readback_of = BLOCKS['super']
        with self.assertRaisesRegex(FlashError, 'readback'):
            self.run_deploy('B')
        self.assertEqual(self.f.journal()['status'], 'written')
        self.dev.corrupt_readback_of = None
        with self.assertRaisesRegex(FlashError, 'refusing to reboot'):
            self.f.reboot('A')

    def test_unknown_partition_without_journal(self):
        self.dev.parts[BLOCKS['super']][0] ^= 1
        self.assertEqual(self.state(), 'unknown-super')
        with self.assertRaisesRegex(FlashError, 'no known image'):
            self.f.preflight('A')
        with self.assertRaisesRegex(FlashError, 'refusing to reboot'):
            self.f.reboot('A')

    def test_unknown_partition_that_was_not_being_written(self):
        self.dev.interrupt_on = BLOCKS['super']
        with self.assertRaises(FlashError):
            self.run_deploy('B')
        self.dev.parts[BLOCKS['boot']][0] ^= 1
        self.assertEqual(self.state(), 'unknown-both')
        with self.assertRaisesRegex(FlashError, 'not the partition being written'):
            self.f.preflight('B', recover=True)

    def test_cross_pairs_never_reboot(self):
        for boot_from, super_from in (('A', 'B'), ('B', 'A')):
            with self.subTest(cross=f'{boot_from}/{super_from}'):
                self.dev.parts[BLOCKS['boot']][:] = self.images[boot_from]['boot']
                self.dev.parts[BLOCKS['super']][:] = self.images[super_from]['super']
                self.assertEqual(self.state(), f'cross:{boot_from}/{super_from}')
                for t in ('A', 'B'):
                    with self.assertRaisesRegex(FlashError, 'refusing to reboot'):
                        self.f.reboot(t)
        self.assertEqual(self.dev.reboots, 0)

    def test_reboot_refused_when_journal_disagrees(self):
        self.run_deploy('B')
        self.dev.parts[BLOCKS['boot']][:] = self.images['A']['boot']
        self.dev.parts[BLOCKS['super']][:] = self.images['A']['super']
        with self.assertRaisesRegex(FlashError, 'journal does not record'):
            self.f.reboot('A')


class R3SpotChecks(Base):
    """Points re-checked after the r2 approval (Marcelo, 2026-12-03)."""

    def test_reboot_holds_the_device_lock_until_the_reboot(self):
        self.run_deploy('B')
        self.assertIsNone(self.dev.lock)
        self.f.reboot('B')
        self.assertRegex(self.dev.lock_at_reboot or '', r'^[0-9a-f]{32}$')

    def test_failed_reboot_check_releases_the_lock_it_took(self):
        self.run_deploy('B')
        self.dev.parts['/dev/block/bootdevice/by-name/efs'][0] ^= 1
        with self.assertRaises(FlashError):
            self.f.reboot('B')
        self.assertIsNone(self.dev.lock)

    def test_mapping_opened_between_partitions_stops_before_the_next_write(self):
        real = self.dev.write_block
        def write_then_open(fh, block, size, timeout, **kw):
            r = real(fh, block, size, timeout, **kw)
            if block == BLOCKS['super']:
                self.dev.dms = {'dm-0': {'name': 'vendor', 'devno': '253:0', 'holders': [], 'slaves': ['mmcblk0p72']}}
                self.dev.opened.add('253:0')
            return r
        self.dev.write_block = write_then_open
        with self.assertRaisesRegex(FlashError, 'holds'):
            self.run_deploy('B')
        self.assertEqual(self.dev.writes, [BLOCKS['super']], 'boot was not written')
        self.assertEqual(self.f.journal()['status'], 'step-done')
        self.dev.dms, self.dev.opened = {}, set()
        self.recover_to('B')

    def test_configuration_switch_during_unfinished_transaction_is_refused(self):
        self.dev.interrupt_on = BLOCKS['boot']
        with self.assertRaises(FlashError):
            self.run_deploy('B')
        cfg2 = json.loads(json.dumps(self.cfg))
        a2 = cfg2['pairs'].pop('A')
        a2['boot'] = dict(a2['boot'], sha256=sha(b'z' * BOOT))
        cfg2['pairs']['A2'], cfg2['rollback'] = a2, 'A2'
        f2 = self.flasher(cfg=cfg2)
        with self.assertRaisesRegex(FlashError, 'another configuration'):
            f2.preflight('B', recover=True)
        with self.assertRaisesRegex(FlashError, 'another configuration'):
            f2.preflight('A2', recover=True)
        self.recover_to('B')  # with the original configuration

    def test_rollback_configuration_after_complete_deploy_keeps_history(self):
        self.run_deploy('B')
        self.f.reboot('B')
        cfg2 = json.loads(json.dumps(self.cfg))
        a2 = cfg2['pairs'].pop('A')
        a2_boot = self.tmp / 'A2-boot.img'
        a2_boot.write_bytes(b'z' * BOOT)
        a2['boot'] = {'path': str(a2_boot), 'sha256': sha(b'z' * BOOT)}
        cfg2['pairs']['A2'], cfg2['rollback'] = a2, 'A2'
        p = self.tmp / 'cfg2.json'
        p.write_text(json.dumps(cfg2))
        cfg2 = load_config(p)
        f2 = self.flasher(cfg=cfg2)
        old_txn = self.f.journal()['txn']
        f2.deploy('A2', f2.preflight('A2')['digest'])
        self.assertEqual(self.dev.writes[-2:], [BLOCKS['boot'], BLOCKS['super']])
        self.assertNotEqual(f2.journal()['txn'], old_txn)
        archived = list(f2.state_dir.glob(f'journal-{old_txn}-*.json'))
        self.assertEqual(len(archived), 1, 'the deploy transaction is archived, not overwritten')
        self.assertEqual(json.loads(archived[0].read_text())['status'], 'rebooting')
        f2.reboot('A2')

    def test_stale_preflight_then_new_preflight_reuses_reservation(self):
        r1 = self.f.preflight('B')['reservation']
        self.now[0] += 1801
        with self.assertRaisesRegex(FlashError, 'old'):
            self.f.deploy('B', self.digest('B'))
        r2 = self.f.preflight('B')['reservation']
        self.assertEqual(r1, r2, 'own abandoned reservation is reused, not duplicated')
        self.f.deploy('B', self.digest('B'))

    def test_interrupted_lock_creation_or_release_is_reported(self):
        d = fp.AdbDevice('adb', 'SER123')
        d.sh = lambda cmd, timeout=0: 'A01-BROKEN'
        with self.assertRaisesRegex(FlashError, 'without an owner'):
            d.lock_owner()

    def test_pair_names_of_both_configurations_match_the_declared_pattern(self):
        for name in ('A', 'B', 'A2'):
            self.assertTrue(fp.RE_NAME.fullmatch(name.lower()))
        self.assertIsNone(fp.RE_NAME.fullmatch("a'"))


class SharedSuper(Base):
    """r3: the kABI kernel B3 runs with the stock super, so B3, A and A2 differ only in boot."""

    policy = 'boot-only'

    def test_deploy_writes_only_boot(self):
        self.assertEqual(self.state(), 'intact:A')
        self.assertEqual(self.f.preflight('B')['steps'], ['boot'])
        self.f.deploy('B', self.digest('B'))
        self.assertEqual(self.dev.writes, [BLOCKS['boot']])
        self.assertEqual(self.state(), 'intact:B')
        self.f.reboot('B')

    def test_rollback_writes_only_boot(self):
        self.run_deploy('B')
        self.dev.writes.clear()
        self.run_deploy('A')
        self.assertEqual(self.dev.writes, [BLOCKS['boot']])
        self.assertEqual(self.state(), 'intact:A')

    def test_every_boundary_recovers_to_either_pair(self):
        n = 0
        for point in [('before', 'started', None), ('after', 'started', None), ('before', 'writing', 'boot'),
                      ('after', 'writing', 'boot'), ('before', 'written', 'boot'), ('after', 'written', 'boot'),
                      ('before', 'step-done', 'boot'), ('after', 'step-done', 'boot'),
                      ('before', 'complete', None), ('after', 'complete', None)]:
            for goal in ('A', 'B'):
                with self.subTest(point=point, goal=goal):
                    self.setUp()
                    f = self.flasher(cls=CrashingFlasher)
                    f.crash = point
                    with self.assertRaises(Crash):
                        self.run_deploy('B', f=f)
                    f.crash = None
                    st = f.status()['state']
                    for t in ('A', 'B'):
                        if not (st == f'intact:{t}' and not f.unfinished()):
                            with self.assertRaisesRegex(FlashError, 'refusing to reboot'):
                                f.reboot(t)
                    self.recover_to(goal, f)
                    n += 1
        self.assertEqual(n, 20)

    def test_partial_boot_write_blocks_reboot_and_recovers(self):
        self.dev.interrupt_on = BLOCKS['boot']
        with self.assertRaises(FlashError):
            self.run_deploy('B')
        self.assertEqual(self.state(), 'unknown-boot')
        for t in ('A', 'B'):
            with self.assertRaisesRegex(FlashError, 'refusing to reboot'):
                self.f.reboot(t)
        self.recover_to('A')

    def test_unknown_super_is_never_accepted(self):
        self.dev.parts[BLOCKS['super']][0] ^= 1
        self.assertEqual(self.state(), 'unknown-super')
        with self.assertRaisesRegex(FlashError, 'super differs from the known installed image'):
            self.f.preflight('B')
        self.assertEqual(self.dev.opened_for_write, [])


class BootOnlyGuards(Base):
    """r3c: no boot-only flow may open super for writing, whatever the journal or configuration says."""
    policy = 'boot-only'

    def write_journal(self, data):
        self.f.journal_path.write_text(json.dumps(data))

    def assert_nothing_opened(self):
        self.assertEqual(self.dev.opened_for_write, [])
        self.assertEqual(self.dev.writes, [])

    def test_legacy_journal_without_schema_or_config_is_refused_everywhere(self):
        self.write_journal({'status': 'writing', 'current': 'super', 'target': 'B', 'txn': 'a' * 32,
                            'reference': {}, 'history': []})
        self.dev.parts[BLOCKS['super']][0] ^= 1  # unknown super hash, as in the Codex reproduction
        for call in (lambda: self.f.preflight('B', recover=True), lambda: self.f.preflight('B'),
                     lambda: self.f.reconcile('B'), lambda: self.f.reboot('B'), lambda: self.f.reboot('A')):
            with self.assertRaisesRegex(FlashError, 'legacy or incompatible|super differs'):
                call()
        self.assert_nothing_opened()

    def test_journal_without_config_digest_is_refused(self):
        self.write_journal({'schema': 3, 'status': 'writing', 'current': 'boot', 'target': 'B', 'txn': 'a' * 32,
                            'write_policy': 'boot-only', 'reference': {}, 'history': []})
        with self.assertRaisesRegex(FlashError, 'legacy or incompatible'):
            self.f.preflight('B', recover=True)
        self.assert_nothing_opened()

    def test_journal_current_super_with_unknown_super_stops_before_any_write(self):
        self.run_deploy('B')
        j = json.loads(self.f.journal_path.read_text())
        j.update(status='writing', current='super')  # a forged/legacy-style record under the r3 schema
        self.write_journal(j)
        self.dev.parts[BLOCKS['super']][0] ^= 1
        self.dev.opened_for_write.clear()
        self.dev.writes.clear()
        for call in (lambda: self.f.preflight('B', recover=True), lambda: self.f.preflight('A', recover=True),
                     lambda: self.f.reconcile('B')):
            with self.assertRaisesRegex(FlashError, 'super differs from the known installed image'):
                call()
        self.assert_nothing_opened()

    def test_tampered_configuration_in_memory_cannot_plan_super(self):
        self.cfg['pairs']['B']['super'] = dict(self.cfg['pairs']['B']['super'], sha256='0' * 64)
        with self.assertRaisesRegex(FlashError, 'outside the write policy'):
            self.f.preflight('B')
        self.assert_nothing_opened()

    def test_plan_with_super_is_stopped_at_the_last_gate(self):
        with mock.patch.object(PairFlasher, 'plan', lambda this, t, snap, rec: ['super', 'boot']):
            report = self.f.preflight('B')
            with self.assertRaisesRegex(FlashError, 'super is not writable under the boot-only policy'):
                self.f.deploy('B', report['digest'])
        self.assert_nothing_opened()

    def test_direct_write_to_unauthorized_partition_is_refused_by_the_device_layer(self):
        with self.assertRaisesRegex(FlashError, 'not writable under the active policy'):
            self.dev.write_block(io.BytesIO(b'x' * SUPER), BLOCKS['super'], SUPER, 1, allowed=[BLOCKS['boot']])
        self.assert_nothing_opened()

    def test_configuration_switch_during_unfinished_boot_only_transaction(self):
        self.dev.interrupt_on = BLOCKS['boot']
        with self.assertRaises(FlashError):
            self.run_deploy('B')
        cfg2 = json.loads(json.dumps(self.cfg))
        cfg2['pairs']['A'] = dict(cfg2['pairs']['A'], boot=dict(cfg2['pairs']['A']['boot'], sha256=sha(b'z' * BOOT)))
        f2 = self.flasher(cfg=cfg2)
        for call in (lambda: f2.preflight('B', recover=True), lambda: f2.reconcile('B'), lambda: f2.reboot('B')):
            with self.assertRaisesRegex(FlashError, 'another configuration|refusing to reboot'):
                call()
        self.recover_to('A')

    def test_schema_policy_and_known_super_are_required(self):
        cfg = json.loads(self.cfg_path.read_text())
        for mutate, msg in ((lambda c: c.pop('write_policy'), 'write_policy'),
                            (lambda c: c.pop('config_schema'), 'config_schema'),
                            (lambda c: c.update(known_super_sha256='0' * 64), 'known_super_sha256'),
                            (lambda c: c['pairs']['B']['super'].update(sha256='1' * 64), 'same \\(installed\\) super')):
            with self.subTest(msg=msg):
                c = json.loads(json.dumps(cfg))
                mutate(c)
                p = self.tmp / 'bad.json'
                p.write_text(json.dumps(c))
                with self.assertRaisesRegex(FlashError, msg):
                    load_config(p)

    def test_authorization_binds_the_configuration(self):
        r1 = self.f.preflight('B')
        self.assertEqual(r1['write_policy'], 'boot-only')
        self.assertEqual(r1['allowed_parts'], ['boot'])
        self.assertEqual(r1['config_digest'], fp.config_digest(self.cfg))
        cfg2 = json.loads(json.dumps(self.cfg))
        cfg2['protected'] = cfg2['protected'][:-1]
        f2 = self.flasher(cfg=cfg2)
        with self.assertRaisesRegex(FlashError, 'another configuration'):
            f2.deploy('B', r1['digest'])
        self.assert_nothing_opened()


class EmergencyA2A(Base):
    """r3c: config/flash-pair-r3-emergency.example.json recognises only A2 and A (same super)."""
    policy = 'boot-only'

    def setUp(self):
        super().setUp()
        cfg = json.loads(self.cfg_path.read_text())
        a2 = self.tmp / 'A2-boot.img'
        a2.write_bytes(b'z' * BOOT)
        b = cfg['pairs'].pop('B')
        cfg['pairs']['A2'] = dict(b, boot={'path': str(a2), 'sha256': sha(b'z' * BOOT)})
        cfg['candidate'], cfg['rollback'] = 'A2', 'A'
        self.cfg_path.write_text(json.dumps(cfg))
        self.cfg = load_config(self.cfg_path)
        self.f = self.flasher()
        self.dev.parts[BLOCKS['boot']][:] = b'z' * BOOT  # the device is running A2

    def test_a2_to_a_and_back_write_only_boot(self):
        self.assertEqual(self.state(), 'intact:A2')
        self.run_deploy('A')
        self.f.reboot('A')
        self.run_deploy('A2')
        self.f.reboot('A2')
        self.assertEqual(self.dev.opened_for_write, [BLOCKS['boot'], BLOCKS['boot']])

    def test_every_boundary_of_a2_to_a(self):
        points = [('before', 'started', None), ('after', 'started', None), ('before', 'writing', 'boot'),
                  ('after', 'writing', 'boot'), ('before', 'written', 'boot'), ('after', 'written', 'boot'),
                  ('before', 'step-done', 'boot'), ('after', 'step-done', 'boot'),
                  ('before', 'complete', None), ('after', 'complete', None)]
        for point in points:
            for goal in ('A', 'A2'):
                with self.subTest(point=point, goal=goal):
                    self.setUp()
                    f = self.flasher(cls=CrashingFlasher)
                    f.crash = point
                    with self.assertRaises(Crash):
                        self.run_deploy('A', f=f)
                    f.crash = None
                    self.recover_to(goal, f)
                    self.assertNotIn(BLOCKS['super'], self.dev.opened_for_write)

    def test_chain_b3_to_a2_to_a_with_two_configurations(self):
        # Rollback configuration B3/A2 first, then the emergency A2/A; each transaction finishes first.
        b3 = self.tmp / 'B3-boot.img'
        b3.write_bytes(self.images['B']['boot'])
        self.dev.parts[BLOCKS['boot']][:] = self.images['B']['boot']  # running B3
        cfg_rb = json.loads(self.cfg_path.read_text())
        cfg_rb['pairs']['B3'] = dict(cfg_rb['pairs'].pop('A'), boot={'path': str(b3), 'sha256': sha(self.images['B']['boot'])})
        cfg_rb['candidate'], cfg_rb['rollback'] = 'B3', 'A2'
        p = self.tmp / 'rb.json'
        p.write_text(json.dumps(cfg_rb))
        f_rb = self.flasher(cfg=load_config(p))
        self.assertEqual(f_rb.status()['state'], 'intact:B3')
        self.run_deploy('A2', f=f_rb)
        f_rb.reboot('A2')
        self.assertEqual(self.state(), 'intact:A2')
        self.run_deploy('A')  # emergency config; the previous transaction is complete and gets archived
        self.f.reboot('A')
        self.assertEqual(self.dev.opened_for_write, [BLOCKS['boot'], BLOCKS['boot']])
        self.assertEqual(len(list(self.f.state_dir.glob('journal-*.json'))), 1)

    def test_unfinished_rollback_must_finish_with_its_own_configuration(self):
        self.dev.interrupt_on = BLOCKS['boot']
        with self.assertRaises(FlashError):
            self.run_deploy('A')
        cfg_other = json.loads(self.cfg_path.read_text())
        cfg_other['pairs']['A2']['boot']['sha256'] = sha(b'y' * BOOT)
        p = self.tmp / 'other.json'
        p.write_text(json.dumps(cfg_other))
        f_other = self.flasher(cfg=load_config(p))
        with self.assertRaisesRegex(FlashError, 'another configuration'):
            f_other.preflight('A', recover=True)
        self.recover_to('A')


class TransportReal(unittest.TestCase):
    """The real AdbDevice code and the real receiver pipeline (head -c | tee | sha256sum, pipefail),
    run locally through tests/fake_adb.py with fragmented, truncated and failing streams."""
    N = 4 * 1024 * 1024 + 123

    def setUp(self):
        import os
        import random
        import stat
        self.tmp = fd.new_tmp()
        self.root = self.tmp / 'root'
        (self.root / 'dev/block').mkdir(parents=True)
        (self.root / 'tmp').mkdir()
        self.block = '/dev/block/mmcblk0p62'
        self.blockfile = self.root / 'dev/block/mmcblk0p62'
        self.blockfile.write_bytes(b'\0' * self.N)
        self.data = random.Random(7).randbytes(self.N)
        self.adb = self.tmp / 'adb'
        self.adb.write_text(f'#!/bin/sh\nexec {sys.executable} {Path(__file__).resolve().parent / "fake_adb.py"} "$@"\n')
        self.adb.chmod(self.adb.stat().st_mode | stat.S_IEXEC)
        self.env = mock.patch.dict(os.environ, {'FAKE_ROOT': str(self.root), 'FAKE_FRAGMENT': '1'})
        self.env.start()
        self.geom = mock.patch.object(fp, 'EXPECTED_GEOMETRY', {'boot': (self.block, self.N)})
        self.geom.start()
        self.dev = fp.AdbDevice(str(self.adb), 'SER123')

    def tearDown(self):
        self.env.stop()
        self.geom.stop()

    def test_proof_full_image_fragmented(self):
        sent, remote = self.dev.transport_proof(io.BytesIO(self.data), self.N)
        self.assertEqual(sent, sha(self.data))
        self.assertEqual(remote, sha(self.data))
        self.assertEqual(self.blockfile.read_bytes(), b'\0' * self.N, 'the proof writes nothing')

    def test_write_full_image_fragmented(self):
        sent = self.dev.write_block(io.BytesIO(self.data), self.block, self.N, 60, allowed=[self.block])
        self.assertEqual(sent, sha(self.data))
        self.assertEqual(self.blockfile.read_bytes(), self.data)
        self.dev.drop_caches()

    def test_truncated_stream_is_detected(self):
        import os
        with mock.patch.dict(os.environ, {'FAKE_TRUNCATE': str(self.N - 4096)}):
            with self.assertRaisesRegex(FlashError, 'bytes written differ from bytes sent'):
                self.dev.write_block(io.BytesIO(self.data), self.block, self.N, 60, allowed=[self.block])

    def test_receiver_never_passes_more_than_the_limit(self):
        extra = self.data + b'X' * 5000
        sent, out, _ = self.dev.stream(io.BytesIO(extra), self.dev.receiver(self.block, self.N), len(extra), 60)
        self.assertEqual(out.split()[0], sha(self.data))
        self.assertEqual(self.blockfile.stat().st_size, self.N)
        self.assertEqual(self.blockfile.read_bytes(), self.data)

    def test_remote_failure_is_reported(self):
        self.blockfile.chmod(0o444)
        # adb may propagate the remote status (local check fires first) or not (remote check fires)
        with self.assertRaisesRegex(FlashError, 'remote command failed|local adb exited with 1'):
            self.dev.write_block(io.BytesIO(self.data), self.block, self.N, 60, allowed=[self.block])

    def test_local_adb_failure_is_reported(self):
        import os
        with mock.patch.dict(os.environ, {'FAKE_EXIT': '7'}):
            with self.assertRaisesRegex(FlashError, 'local adb exited with 7'):
                self.dev.write_block(io.BytesIO(self.data), self.block, self.N, 60, allowed=[self.block])


class AdbParsing(unittest.TestCase):
    """AdbDevice listings and streaming against canned remote outputs (no adb is executed)."""

    def dev(self, replies):
        d = fp.AdbDevice('adb', 'SER123')
        d.sh = lambda cmd, timeout=0: replies(cmd)
        return d

    def test_listing_without_sentinel_fails(self):
        # Revision 3: sh_listing (holders, dm, descriptors) needs its exit status line and the
        # sentinel; the mount scan has its own protocol (exec-out, see MountScanIntegrity).
        with self.assertRaisesRegex(FlashError, 'did not complete'):
            self.dev(lambda c: 'dm-0').holders('/dev/block/mmcblk0p72')
        with self.assertRaisesRegex(FlashError, 'did not complete'):
            self.dev(lambda c: fp.SENTINEL).holders('/dev/block/mmcblk0p72')
        with self.assertRaisesRegex(FlashError, 'did not complete'):
            self.dev(lambda c: 'dm-0\nA01-RC 0\nA01-END-INCOMPLETE').holders('/dev/block/mmcblk0p72')
        with self.assertRaisesRegex(FlashError, 'remote listing failed'):  # no exit status line
            self.dev(lambda c: f'dm-0\n{fp.SENTINEL}').holders('/dev/block/mmcblk0p72')

    def test_listing_with_unreadable_entry_fails(self):
        d = self.dev(lambda c: f'A01-ERR /proc/12/task/12/fd\nA01-F 1\nA01-RC 0\n{fp.SENTINEL}')
        d.fd_namespaces = {'mnt:[4026532999]'}
        with self.assertRaisesRegex(FlashError, 'could not read'):
            d.open_devnos()
        self.assertEqual(d.fd_namespaces, set())

    def test_listing_exit_status_is_required(self):
        """An `ls` that failed (holders unreadable) no longer reads as 'no holders'."""
        for rc in ('1', '2', '97', '127', 'x', ''):
            with self.subTest(rc=rc):
                with self.assertRaisesRegex(FlashError, 'remote listing failed'):
                    self.dev(lambda c: f'A01-RC {rc}\n{fp.SENTINEL}').holders('/dev/block/mmcblk0p72')
        self.assertEqual(self.dev(lambda c: f'A01-RC 0\n{fp.SENTINEL}').holders('/dev/block/mmcblk0p72'), [])
        seen = []
        self.dev(lambda c: seen.append(c) or f'A01-RC 0\n{fp.SENTINEL}').holders('/dev/block/mmcblk0p72')
        self.assertTrue(seen[0].endswith(f'\necho "A01-RC $?"; echo {fp.SENTINEL}'))

    def test_empty_mount_listing_fails(self):
        d = fp.AdbDevice('adb', 'SER123')
        for out, pattern in ((b'', 'truncated'), (b'A01-END-OK\n', 'expected the process list status'),
                             (scan_output(readable={}), 'no complete mount view')):
            with self.subTest(out=out[:20]):
                d.exec_out = lambda script, timeout=0, out=out: fd.with_nonce(out, script)
                with self.assertRaisesRegex(FlashError, pattern):
                    d.mount_devnos()

    def test_mount_listing_parsed_by_device_number(self):
        d = fp.AdbDevice('adb', 'SER123')
        d.exec_out = lambda script, timeout=0: fd.with_nonce(scan_output(readable={'1': [
            '25 1 179:78 / /data rw - ext4 /dev/block/dm-3 rw', '31 1 253:0 / /vendor ro - ext4 /dev/block/dm-0 ro']}), script)
        self.assertEqual(d.mount_devnos(), {ROOT_DEV, '179:78', '253:0'})
        self.assertEqual(d.mount_namespaces, {fd.INIT_NS})

    def test_open_descriptors_resolved_to_device_numbers(self):
        def replies(c):
            self.assertIn('/fd', c)
            return f'A01-D 6180 b3:48\nA01-D 2180 1:3\nmnt:[4026532999]\nA01-F 3\nA01-RC 0\n{fp.SENTINEL}'
        d = self.dev(replies)
        self.assertEqual(d.open_devnos(), {'179:72'})
        self.assertEqual(d.fd_namespaces, {'mnt:[4026532999]'})

    def test_descriptor_scan_count_and_targets(self):
        for body, pattern in (('A01-D 2180 1:3\nA01-F 2', 'lost or gained'),
                              ('A01-D 2180 1:3\nA01-F 0', 'lost or gained'),
                              ('A01-D 2180 1:3', 'did not reach its end'),
                              ('net:[4026531992]\nA01-F 1', 'unexpected descriptor'),
                              ('mnt:[x]\nA01-F 1', 'unexpected descriptor'),
                              ('A01-D 6180 b3:zz\nA01-F 1', 'unexpected descriptor')):
            with self.subTest(body=body):
                with self.assertRaisesRegex(FlashError, pattern):
                    self.dev(lambda c: f'{body}\nA01-RC 0\n{fp.SENTINEL}').open_devnos()

    def test_dm_enumeration_failure_is_not_absence(self):
        def boom(c):
            raise FlashError('adb failed (1)')
        with self.assertRaises(FlashError):
            self.dev(boom).dm_devices()

    def test_write_target_restricted(self):
        with self.assertRaisesRegex(FlashError, 'not writable under the active policy'):
            self.dev(lambda c: '').write_block(io.BytesIO(b''), '/dev/block/mmcblk0p55', 0, 1,
                                               allowed=['/dev/block/mmcblk0p62'])
        with self.assertRaisesRegex(FlashError, 'not writable under the active policy'):
            self.dev(lambda c: '').write_block(io.BytesIO(b''), '/dev/block/mmcblk0p72', 3949985792, 1,
                                               allowed=['/dev/block/mmcblk0p62'])

    def _stream(self, local_rc, remote_status, remote_sha=None):
        class P:
            def __init__(self, *a, **k):
                self.stdin, self.rc = io.BytesIO(), None
                self.stdin.close = lambda: None

            def wait(self, timeout=None):
                self.rc = local_rc
                return local_rc

            def poll(self):
                return self.rc

            def kill(self):
                pass

        def replies(c):
            if '.status' in c and c.rstrip().endswith('.status') and c.startswith('i=0'):
                return remote_status
            if c.startswith('cat') and c.endswith('.out'):
                return (remote_sha or sha(b'x' * 4096)) + '  -'
            if 'flushbufs' in c:
                return 'A01-FLUSHED'
            return ''
        with mock.patch.object(fp.subprocess, 'Popen', P), \
                mock.patch.object(fp, 'EXPECTED_GEOMETRY', {'boot': ('/dev/block/mmcblk0p62', 4096)}):
            return self.dev(replies).write_block(io.BytesIO(b'x' * 4096), '/dev/block/mmcblk0p62', 4096, 5,
                                                 allowed=['/dev/block/mmcblk0p62'])

    def test_stream_requires_local_success(self):
        with self.assertRaisesRegex(FlashError, 'local adb exited with 7'):
            self._stream(7, '0')

    def test_stream_requires_remote_success(self):
        with self.assertRaisesRegex(FlashError, 'remote command failed'):
            self._stream(0, '1')

    def test_stream_requires_remote_hash_of_written_bytes(self):
        with self.assertRaisesRegex(FlashError, 'bytes written differ from bytes sent'):
            self._stream(0, '0', remote_sha=sha(b'x' * 4095))

    def test_stream_returns_hash_of_bytes_sent(self):
        self.assertEqual(self._stream(0, '0'), sha(b'x' * 4096))


# --- mount scan: processes whose mountinfo cannot be read (installer fix, revision 2) ----------------
US = fp.PROBE_JOIN
ENOENT, EINVAL = fp.ENOENT_TEXT, fp.EINVAL_TEXT


def mi(devno, mnt='/x', opts='rw'):
    """One mountinfo line for a device number."""
    return f'25 1 {devno} / {mnt} {opts},relatime - ext4 /dev/block/x {opts}'


def stat_line(pid, state, starttime=4242, comm='pigz', ppid=415):
    """A /proc/<pid>/stat line: state is field 3, ppid field 4, starttime field 22."""
    rest = [state, str(ppid)] + ['0'] * 17 + [str(starttime)] + ['0'] * 5
    return f'{pid} ({comm}) ' + ' '.join(rest)


def status_text(pid, state='Z (zombie)', threads=1, tgid=None, comm='pigz', ppid=415, sep='\n'):
    return sep.join([f'Name:\t{comm}', f'State:\t{state}', f'Tgid:\t{tgid or pid}', f'Pid:\t{pid}',
                     f'PPid:\t{ppid}', 'TracerPid:\t0', f'Threads:\t{threads}'])


def zombie_ev(pid, proc='/proc', **over):
    """Evidence record (key -> (exit status, output)) of a zombie without mount namespace, as the
    scan prints it; keyword arguments replace one probe (output None = several lines; None drops it)."""
    b = f'{proc}/{pid}'
    ev = {'read1': (1, '0'), 'exist1': (0, ''), 'err': (1, f'cat: {b}/mountinfo: {EINVAL}'),
          'stat1': (0, stat_line(pid, 'Z')), 'status': (0, status_text(pid, sep=US)), 'task': (0, pid),
          'mnt': (1, f'cat: {b}/ns/mnt: {ENOENT}'), 'root': (1, f'cat: {b}/root: {ENOENT}'), 'fd': (0, ''),
          'stat2': (0, stat_line(pid, 'Z')), 'end': (0, '')}
    for key, value in over.items():
        if value is None:
            ev.pop(key)
        else:
            ev[key] = value
    return ev


def active_ev(pid, err=EINVAL, state='S', proc='/proc'):
    """A live process whose mountinfo read failed (namespace and root present, descriptors open)."""
    b = f'{proc}/{pid}'
    return zombie_ev(pid, proc, err=(1, f'cat: {b}/mountinfo: {err}'), stat1=(0, stat_line(pid, state)),
                     stat2=(0, stat_line(pid, state)), status=(0, status_text(pid, state=state, sep=US)),
                     mnt=(1, f'cat: {b}/ns/mnt: {EINVAL}'), root=(1, f'cat: {b}/root: Is a directory'),
                     fd=(0, US.join('012')))


def probe_lines(pid, ev):
    return [f'A01-X {pid} {k} {rc} ' + ('!' if out is None else '=' + out) for k, (rc, out) in ev.items()]


# --- revision 3 scan protocol (raw bytes; see fp.mount_scan_script) ---------------------------------
ROOT_LINE = '1 1 0:2 / / rw - rootfs rootfs rw'  # the namespace root entry (TWRP runs on rootfs)
ROOT_DEV = '0:2'


def ns_of(pid):
    return f'mnt:[{4026531840 + int(pid)}]'


def tree(*lines, root=True):
    """mountinfo bytes of a complete view: the namespace root entry and every line as its child."""
    out = [ROOT_LINE] if root else []
    for i, line in enumerate(lines):
        f = line.split(' ')
        f[0], f[1] = str(100 + i), '1'
        out.append(' '.join(f))
    return ''.join(l + '\n' for l in out).encode()


def view(pid, tid, ns, data, after=None, end_rc=0, **over):
    """A01-M begin / data / end bytes with the measured size, lines, SHA-256 and flag (overridable)."""
    try:  # the flag the shell computes; data the parser rejects is given 0 here (the parser judges it)
        flag = int(any(e[0] == e[1] and e[4] == b'/' for e in fp.parse_mountinfo(data, 'test')))
    except fp.FlashError:
        flag = 0
    meta = {'label': ns, 'size': len(data), 'lines': data.count(b'\n'), 'sha': sha(data), 'flag': flag}
    meta.update(over)
    head = f"A01-M {pid} {tid} begin {meta['label']} {meta['size']} {meta['lines']} {meta['sha']} {meta['flag']}\n"
    return head.encode() + data + f'A01-M {pid} {tid} end {end_rc} ={ns if after is None else after}\n'.encode()


def spec_of(pid, spec):
    if isinstance(spec, list):
        spec = {'data': tree(*spec)}
    return dict({'ns': fd.INIT_NS if pid == '1' else ns_of(pid)}, **spec)


def emit_view(pid, tid, spec, covered):
    """The view the scan prints for this task, replaying its coverage rule (C)."""
    ns = spec['ns']
    if ns in covered:
        return b''
    if 'raw' in spec:
        out = spec['raw']
    elif spec.get('fail'):
        return f'A01-M {pid} {tid} fail\n'.encode()
    else:
        out = view(pid, tid, ns, spec.get('data', b''), spec.get('after'), spec.get('end_rc', 0), **spec.get('over', {}))
    head = out.split(b'\n', 1)[0].split(b' ')
    if head[-1] == b'1' and spec.get('end_rc', 0) == 0 and spec.get('after', ns) == ns:
        covered.add(ns)
    return out


def scan_output(probed=None, readable=None, list_rc=0, pids=None, done=True, nonce='@NONCE@'):
    """The raw bytes of a complete revision 3 scan.

    readable: {pid: [mountinfo lines] (a complete view of the process's own namespace: INIT_NS for
    pid 1, ns_of(pid) otherwise) | spec dict}; spec keys: ns, data (view bytes), fail, raw (the view
    bytes as printed), after/end_rc/over (view end and metadata overrides), tids (task list, default
    [pid]), task_rc + gone (failed task listing), threads {tid: spec dict | {'gone': (rc, text)}}.
    probed: {pid: evidence} of processes whose namespace could not be read (A01-X records)."""
    readable = {'1': [mi('179:999', '/')]} if readable is None else readable
    probed = probed or {}
    every = sorted(set(readable) | set(probed), key=int)
    out = [f'A01-S list {list_rc}\n', 'A01-S pids' + ''.join(f' {p}' for p in (every if pids is None else pids)) + '\n']
    covered = set()
    for pid in every:
        if pid in probed:
            out += [f'A01-P {pid} ns 1 =\n'] + [l + '\n' for l in probe_lines(pid, probed[pid])]
            continue
        spec = spec_of(pid, readable[pid])
        out += [f"A01-P {pid} ns 0 ={spec['ns']}\n", emit_view(pid, pid, spec, covered)]
        if 'task_rc' in spec:
            rc, text = spec['gone']
            out += [f"A01-P {pid} task {spec['task_rc']} =\n", f'A01-P {pid} gone {rc} ={text}\n']
            continue
        tids = spec.get('tids', [pid])
        out.append(f'A01-P {pid} task 0 =' + US.join(tids) + '\n')
        for tid in tids:
            if tid == pid:
                continue
            th = spec.get('threads', {}).get(tid, {'ns': spec['ns']})
            if 'gone' in th:
                rc, text = th['gone']
                out += [f'A01-T {pid} {tid} ns 1 =\n', f'A01-T {pid} {tid} gone {rc} ={text}\n']
                continue
            th = dict({'data': spec.get('data', b'')}, **th)
            out += [f"A01-T {pid} {tid} ns 0 ={th['ns']}\n", emit_view(pid, tid, th, covered)]
    if done:
        out.append(f'A01-S done {nonce}\nA01-END-OK\n')
    return b''.join(x if isinstance(x, bytes) else x.encode() for x in out)


def zombie_scan(**over):
    return scan_output({'508': zombie_ev('508', **over)})


class MountScanClassification(unittest.TestCase):
    """The real parser and classifier on canned listings: only positive, consistent evidence produced
    by commands that exited with the expected status leaves a process out; everything else stops."""

    def dev(self, out):
        d = fp.AdbDevice('adb', 'SER123')
        d.exec_out = lambda script, timeout=0: fd.with_nonce(out, script)
        return d

    def accepted(self, out):
        d = self.dev(out)
        return d, d.mount_devnos()

    def blocked(self, out, pattern):
        d = self.dev(out)
        d.exited_tasks, d.mount_namespaces = ['stale'], {'stale'}
        with self.assertRaisesRegex(FlashError, pattern):
            d.mount_devnos()
        self.assertEqual(d.exited_tasks, [])  # nothing from a failed scan reaches a report
        self.assertEqual(d.mount_namespaces, set())

    def test_proven_zombie_without_namespace_is_left_out_with_evidence(self):
        d, devs = self.accepted(zombie_scan())
        self.assertEqual(devs, {ROOT_DEV, '179:999'})
        self.assertEqual(d.exited_tasks, [{
            'pid': 508, 'class': 'zombie-without-mount-namespace',
            'evidence': {'comm': 'pigz', 'ppid': 415, 'state': 'Z', 'starttime': 4242,
                         'mountinfo_error': f'cat: /proc/508/mountinfo: {EINVAL}', 'threads': 1, 'tasks': [508],
                         'ns_mnt': 'ENOENT', 'root': 'ENOENT', 'fds': 0}}])

        vanished = zombie_ev('508', end=(1, f'ls: /proc/508/: {ENOENT}'), fd=None)
        with self.assertRaisesRegex(FlashError, r'process 508: incomplete probe'):
            fp.classify_unreadable_task('508', vanished)

    def test_comm_with_spaces_and_parentheses(self):
        s = stat_line('508', 'Z', comm='a b) (c')
        d, _ = self.accepted(zombie_scan(stat1=(0, s), stat2=(0, s)))
        self.assertEqual(d.exited_tasks[0]['evidence']['comm'], 'a b) (c')

    def test_valid_output_with_an_error_status_is_rejected_for_every_probe(self):
        """Codex finding: ls/cat printed the expected text and exited non-zero."""
        good = zombie_ev('508')
        for key in ('stat1', 'status', 'task', 'fd', 'stat2'):
            for rc in (1, 2, 126, 127, 141, 255):
                with self.subTest(key=key, rc=rc):
                    self.blocked(zombie_scan(**{key: (rc, good[key][1])}), f'the {key} probe did not succeed')
        for key in ('exist1', 'end'):
            for rc in (1, 2):
                with self.subTest(key=key, rc=rc):
                    self.blocked(zombie_scan(**{key: (rc, '')}), rf'existence check \({key}\) failed')

    def test_expected_failures_need_the_documented_status(self):
        """cat exits 1 on an error; ls exits 1 (toybox) or 2 (GNU). Success, or any other status
        (126/127: not executable/not found, signals), is not the documented failure."""
        msgs = {'read1': '0', 'err': f'cat: /proc/508/mountinfo: {EINVAL}',
                'mnt': f'cat: /proc/508/ns/mnt: {ENOENT}', 'root': f'cat: /proc/508/root: {ENOENT}'}
        patterns = {'read1': 'first mountinfo read', 'err': 'not exactly EINVAL',
                    'mnt': 'mount namespace is not proven absent', 'root': 'root directory is not proven absent'}
        for key, msg in msgs.items():
            for rc in (0, 2, 126, 127, 130):
                with self.subTest(key=key, rc=rc):
                    self.blocked(zombie_scan(**{key: (rc, msg)}), patterns[key])
        gone = f'ls: /proc/508/: {ENOENT}'
        for rc in (0, 3, 126, 127):
            with self.subTest(end=rc):
                self.blocked(zombie_scan(end=(rc, gone)), r'existence check \(end\)')

    def test_partial_output_with_an_error_is_rejected(self):
        self.blocked(zombie_scan(task=(1, '508')), 'the task probe did not succeed')
        self.blocked(zombie_scan(task=(2, f'508{US}509')), 'the task probe did not succeed')
        self.blocked(zombie_scan(fd=(1, '0')), 'the fd probe did not succeed')
        self.blocked(zombie_scan(fd=(2, '')), 'the fd probe did not succeed')
        self.blocked(zombie_scan(status=(1, US.join(status_text('508').split('\n')[:3]))), 'the status probe')
        self.blocked(zombie_scan(read1=(1, '120')), 'first mountinfo read')
        self.blocked(zombie_scan(stat1=(1, stat_line('508', 'Z')[:20])), 'the stat1 probe')

    def test_absence_of_namespace_and_root_needs_exactly_enoent(self):
        for key, path, what in (('mnt', '/proc/508/ns/mnt', 'mount namespace'), ('root', '/proc/508/root', 'root directory')):
            cases = {
                'permission denied': (1, f'cat: {path}: Permission denied'),
                'I/O error': (1, f'cat: {path}: Input/output error'),
                'unexpected silent failure': (1, ''),
                'silent failure 2': (2, ''),
                'other errno': (1, f'cat: {path}: No such device'),
                'ENOENT of another path': (1, f'cat: /proc/509/{path[10:]}: {ENOENT}'),
                'ENOENT from another tool': (1, f'readlink: {path}: {ENOENT}'),
                'ENOENT with extra text': (1, f'cat: {path}: {ENOENT} (retry)'),
                'several lines': (1, None),
                'resolves': (0, ''),
            }
            for name, value in cases.items():
                with self.subTest(key=key, case=name):
                    self.blocked(zombie_scan(**{key: value}), f'its {what} is not proven absent')

    def test_access_failures_are_not_disappearance(self):
        for key in ('exist1', 'end'):
            for value in ((1, 'ls: /proc/508/: Permission denied'), (2, "ls: cannot access '/proc/508/': Input/output error"),
                          (1, ''), (0, 'ls: /proc/508/: Permission denied'), (1, 'ls: /proc/509/: ' + ENOENT),
                          (1, f'cat: /proc/508/: {ENOENT}'), (1, None)):
                with self.subTest(key=key, value=value):
                    self.blocked(zombie_scan(**{key: value}), rf'existence check \({key}\) failed')

    def test_proven_disappearance(self):
        failing = dict(read1=(1, '0'), err=(1, f'cat: /proc/508/mountinfo: {ENOENT}'), stat1=(1, ''), status=(1, ''),
                       task=(2, ''), mnt=(1, 'cat: /proc/508/ns/mnt: Permission denied'), root=(1, ''), fd=(2, ''),
                       stat2=(1, ''))
        for rc, end in ((1, f'ls: /proc/508/: {ENOENT}'), (2, f"ls: cannot access '/proc/508/': {ENOENT}")):
            with self.subTest(end=end):
                d, _ = self.accepted(zombie_scan(exist1=(rc, end), end=(rc, end), **failing))
                self.assertEqual(d.exited_tasks, [{'pid': 508, 'class': 'vanished', 'evidence': {
                    'stage': 'before-probe', 'mountinfo_status': 1, 'end': end}}])
                d, _ = self.accepted(zombie_scan(end=(rc, end), **failing))
                self.assertEqual(d.exited_tasks[0]['evidence']['stage'], 'during-probe')

    def test_gone_then_present_is_pid_reuse(self):
        self.blocked(zombie_scan(exist1=(1, f'ls: /proc/508/: {ENOENT}')), 'pid reused')

    def test_active_process_with_unreadable_mountinfo_blocks(self):
        for state in ('S', 'R', 'D', 'T', 't', 'X', 'x', 'I'):
            with self.subTest(state=state):
                self.blocked(scan_output({'508': active_ev('508', state=state)}), 'not a zombie')
        self.blocked(scan_output({'508': active_ev('508', err='Permission denied')}), 'not a zombie')
        # Even a zombie whose read failed with anything but EINVAL is not accepted.
        for err in ('Permission denied', ENOENT, 'Input/output error', 'Operation not permitted'):
            with self.subTest(err=err):
                self.blocked(zombie_scan(err=(1, f'cat: /proc/508/mountinfo: {err}')), 'not exactly EINVAL')
        self.blocked(zombie_scan(err=(1, '')), 'not exactly EINVAL')

    def test_pid_reused_during_the_check_blocks(self):
        self.blocked(zombie_scan(stat2=(0, stat_line('508', 'Z', starttime=9999))), 'reused')

    def test_stat_of_another_pid_blocks(self):
        for key in ('stat1', 'stat2'):
            with self.subTest(key=key):
                self.blocked(zombie_scan(**{key: (0, stat_line('509', 'Z'))}), 'another pid')

    def test_state_changed_during_the_query_blocks(self):
        for s1, s2 in (('R', 'Z'), ('S', 'Z'), ('D', 'Z'), ('Z', 'S')):
            with self.subTest(states=(s1, s2)):
                self.blocked(zombie_scan(stat1=(0, stat_line('508', s1)), stat2=(0, stat_line('508', s2))), 'not a zombie')

    def test_status_evidence(self):
        st = status_text('508').split('\n')
        cases = {
            'threads 2': (status_text('508', threads=2), 'status Threads'),
            'threads twice': ('\n'.join(st + ['Threads:\t1']), 'status Threads'),
            'threads missing': ('\n'.join(st[:-1]), 'status Threads'),
            'state S': (status_text('508', state='S (sleeping)'), 'status State'),
            'state missing': ('\n'.join(s for s in st if not s.startswith('State')), 'status State'),
            'tgid of another process': (status_text('508', tgid='400'), 'status Tgid'),
            'pid missing': ('\n'.join(s for s in st if not s.startswith('Pid')), 'status Pid'),
        }
        for name, (text, pattern) in cases.items():
            with self.subTest(case=name):
                self.blocked(zombie_scan(status=(0, text.replace('\n', US))), pattern)

    def test_zombie_leader_with_live_threads_blocks(self):
        self.blocked(zombie_scan(status=(0, status_text('508', threads=3, sep=US)), task=(0, US.join(['508', '509', '510']))),
                     'status Threads')
        self.blocked(zombie_scan(task=(0, f'508{US}509')), 'task list')
        self.blocked(zombie_scan(task=(0, '509')), 'task list')

    def test_descriptor_evidence(self):
        self.blocked(zombie_scan(fd=(0, '3')), 'descriptor table')
        self.blocked(zombie_scan(fd=(0, US.join('01'))), 'descriptor table')

    def test_output_spanning_lines_is_rejected_for_every_probe(self):
        for key in fp.EXITED_PROBE_KEYS:
            rc = zombie_ev('508')[key][0]
            with self.subTest(key=key):
                self.blocked(zombie_scan(**{key: (rc, None)}), 'process 508')

    def test_incomplete_or_interrupted_probe_blocks(self):
        for key in fp.EXITED_PROBE_KEYS:
            with self.subTest(missing=key):
                # Revision 3 parses the probes in their fixed order: the missing one is named.
                self.blocked(zombie_scan(**{key: None}), f'expected probe {key} of process 508')

    def test_scan_completeness(self):
        """Revision 3 grammar: every record in its place, the run's nonce, the sentinel, nothing after it."""
        z = zombie_ev('508')
        good = zombie_scan()
        end = b'A01-S done @NONCE@\nA01-END-OK\n'
        before_end = good[:-len(end)]
        probes = good[good.index(b'A01-X 508'):good.index(b'A01-S done')]
        cases = {
            'no done': (scan_output({'508': z}, done=False), 'truncated'),
            'no sentinel': (good[:-len(b'A01-END-OK\n')], 'truncated'),
            'sentinel without line feed': (good[:-1], 'truncated'),
            'process list failed': (scan_output({'508': z}, list_rc=2), 'process list .* could not be read'),
            'process list status garbled': (good.replace(b'A01-S list 0', b'A01-S list x'), 'expected the process list status'),
            'listed pid not covered': (scan_output({'508': z}, pids=['1', '508', '600']), 'expected the namespace of process 600'),
            'covered pid not listed': (scan_output({'508': z}, pids=['1']), 'expected the end of the scan'),
            'pids out of order': (scan_output({'508': z}, pids=['508', '1']), 'expected the namespace of process 508'),
            'repeated pid in list': (good.replace(b'A01-S pids 1 508', b'A01-S pids 1 1 508'), 'repeated pid'),
            'unknown marker': (before_end + b'A01-Y 508 179:1 x\n' + end, 'expected the end of the scan'),
            'record after the sentinel': (good + mi('179:7').encode() + b'\n', 'bytes after the sentinel'),
            'bytes after the sentinel': (good + b'x', 'bytes after the sentinel'),
            'repeated sentinel': (good + b'A01-END-OK\n', 'bytes after the sentinel'),
            'stale nonce (another run)': (good.replace(b'@NONCE@', b'0123456789abcdef'), 'expected the end of the scan'),
            'probe without status': (good.replace(b'A01-X 508 err 1 ', b'A01-X 508 err x '), 'expected probe err'),
            'probe without marker': (good.replace(b'A01-X 508 fd 0 =', b'A01-X 508 fd 0 '), 'expected probe fd'),
            'probe with bad key': (good.replace(b'A01-X 508 fd ', b'A01-X 508 bogus '), 'expected probe fd'),
            'probe with bad pid': (good.replace(b'A01-X 508 err', b'A01-X 5o8 err'), 'expected probe err'),
            'repeated probe': (good.replace(b'A01-X 508 fd 0 =\n', b'A01-X 508 fd 0 =\nA01-X 508 fd 0 =\n'), 'expected probe stat2'),
            'probes of a process repeated': (before_end + probes + end, 'expected the end of the scan'),
            'probe records out of order': (good.replace(b'A01-X 508 mnt', b'A01-X 508 MNT').replace(
                b'A01-X 508 root', b'A01-X 508 mnt').replace(b'A01-X 508 MNT', b'A01-X 508 root'), 'expected probe mnt'),
            'carriage return in a record': (good.replace(b'A01-P 1 ns 0', b'A01-P 1 ns 0\r'), 'expected the namespace of process 1'),
            'carriage return before a line feed': (good.replace(b'A01-P 1 task 0 =1\n', b'A01-P 1 task 0 =1\r\n'), 'unparsable task list'),
            'invalid UTF-8 in a record': (good.replace(b'A01-X 508 end 0 =', b'A01-X 508 end 0 =\xff'), 'invalid text'),
            'no mounts': (scan_output({'508': z}, readable={}), 'no complete mount view'),
        }
        for name, (out, pattern) in cases.items():
            with self.subTest(case=name):
                self.blocked(out, pattern)
        self.accepted(good)

    def test_zombie_does_not_hide_mounts_of_other_namespaces(self):
        _, devs = self.accepted(scan_output({'508': zombie_ev('508')}, readable={
            '1': [mi('179:999', '/')], '300': [mi('179:42', '/data'), mi('253:0', '/vendor', 'ro')]}))
        self.assertEqual(devs, {ROOT_DEV, '179:999', '179:42', '253:0'})

    def test_every_unreadable_process_is_judged(self):
        self.blocked(scan_output({'508': zombie_ev('508'), '600': active_ev('600')}), 'process 600')
        gone = f'ls: /proc/700/: {ENOENT}'
        d, _ = self.accepted(scan_output({'508': zombie_ev('508'), '600': zombie_ev('600'),
                                          '700': zombie_ev('700', exist1=(1, gone), end=(1, gone))}))
        self.assertEqual([(t['pid'], t['class']) for t in d.exited_tasks],
                         [(508, 'zombie-without-mount-namespace'), (600, 'zombie-without-mount-namespace'),
                          (700, 'vanished')])

    def test_bad_proc_root_refused(self):
        for root in ('/proc; rm -rf /', '/proc $(x)', 'proc', "/proc'", '/proc"'):
            with self.subTest(root=root):
                with self.assertRaisesRegex(FlashError, 'bad proc root'):
                    fp.mount_scan_script(root)
                with self.assertRaisesRegex(FlashError, 'bad proc root'):
                    fp.fd_scan_script(root)
        for work, nonce in (('/tmp/x', 'a' * 16), ('/tmp/a01-scan-' + 'b' * 16, 'a' * 16), ("/tmp/'/a01-scan-" + 'a' * 16, 'a' * 16)):
            with self.subTest(work=work):
                with self.assertRaisesRegex(FlashError, 'bad scan work directory'):
                    fp.mount_scan_script('/proc', work, nonce)
        for nonce in ('A' * 16, 'a' * 15, "a'" * 8, ''):
            with self.subTest(nonce=nonce):
                with self.assertRaisesRegex(FlashError, 'bad scan nonce'):
                    fp.mount_scan_script('/proc', None, nonce)
                with self.assertRaisesRegex(FlashError, 'bad scan nonce'):
                    fp.parse_mount_scan(b'', nonce)

    def test_script_has_no_pipeline_glob_or_unchecked_emission(self):
        s = fp.mount_scan_script('/proc', None, 'a' * 16)
        self.assertLess(len(s.encode()), fp.SCAN_MAX_SCRIPT)
        self.assertTrue(s.startswith('exec 2>/dev/null; set -f; LC_ALL=C;'))
        self.assertIsNone(re.search(r'(?<!\|)\|(?!\|)', s), 'no pipeline')
        for token in ('grep', 'head', 'tr ', 'test ', 'eval', 'dd '):
            with self.subTest(token=token):
                self.assertNotIn(token, s)
        # Every printf is either the checked emitter o() or a command substitution (NL, US).
        self.assertEqual(re.findall(r'printf [^;]*', s), ['printf \'\\nx\')', 'printf \'\\037\')', 'printf "$@" || exit 97'])
        self.assertIn('cat "$W/m" || exit 97', s)
        self.assertEqual(s.count('cat "$W/m"'), 1)
        self.assertTrue(s.endswith("o 'A01-S done %s\\n' 'aaaaaaaaaaaaaaaa'; o 'A01-END-OK\\n'"))
        self.assertIn("trap 'rm -rf \"$W\"' EXIT", s)
        for key in fp.EXITED_PROBE_KEYS:
            self.assertIn(f' {key} ', s)
        f = fp.fd_scan_script('/proc')
        self.assertIsNone(re.search(r'(?<!\|)\|(?!\|)', f), 'no pipeline')
        self.assertEqual(re.findall(r'printf [^;]*', f), ['printf "$@" || exit 97', 'printf \'A01-F %s\\n\' "$c"'])


SHIM = r'''#!/bin/sh
# Test shim for cat/ls/tr/readlink: runs the real tool from $A01_REAL unless $A01_FAULTS has a line
# "<tool> <last argument|*> <invocation number|*> <fault> [argument...]" for this call. The real tool is
# found through PATH=$A01_REAL, so it sees argv[0] = <tool> (GNU tools print argv[0] in their messages).
t=${0##*/}
for a; do :; done
k=$(printf '%s' "$t:$a" | /usr/bin/tr -c 'A-Za-z0-9' _)
c=$(( $(/bin/cat "$A01_STATE/$k" 2>/dev/null || echo 0) + 1 ))
echo "$c" > "$A01_STATE/$k"
PATH=$A01_REAL
if [ -f "$A01_FAULTS" ]; then
  while read -r ft fp fn fk fa <&3; do
    [ "$ft" = "$t" ] || continue
    [ "$fp" = '*' ] || [ "$fp" = "$a" ] || continue
    [ "$fn" = '*' ] || [ "$fn" = "$c" ] || continue
    case $fk in
      rc) "$t" "$@"; exit "$fa";;
      partial) "$t" "$@" > "$A01_STATE/out.$$" 2>/dev/null; /usr/bin/head -n 1 "$A01_STATE/out.$$"; exit "${fa:-1}";;
      err) echo "$t: $a: $fa" >&2; exit 1;;
      err2) echo "$t: $a: $fa" >&2; echo "$t: $a: $fa" >&2; exit 1;;
      extra) "$t" "$@"; r=$?; echo "$fa"; exit "$r";;
      silent) exit "${fa:-1}";;
      alt) exec /bin/cat "$a.alt";;
      vanish) /bin/rm -rf "${a%/*}"; exec "$t" "$@";;
    esac
  done 3< "$A01_FAULTS"  # fd 3: the tool keeps the caller's stdin (tr in a pipeline)
fi
exec "$t" "$@"
'''
TOOLS = Path(os.environ.get('A01_OFFLINE_TOOLS', str(Path.home() / 'Galaxy-A01' / 'tools-offline')))


def shell_environments():
    """(name, shell, directory of the real cat/ls/printf) available on this host."""
    envs = [(f'{sh}+gnu', shutil.which(sh), '/bin') for sh in ('dash', 'bash') if shutil.which(sh)]
    mksh, toy = TOOLS / 'root' / 'bin' / 'mksh', TOOLS / 'toybin'
    if mksh.exists() and (toy / 'cat').exists():
        envs.append(('mksh+toybox', str(mksh), str(toy)))
        if shutil.which('dash'):
            envs.append(('dash+toybox', shutil.which('dash'), str(toy)))
    return envs


class ShellDevice(fp.AdbDevice):
    """The real mount scan (mount_scan_script + sh_listing + parser) run by a local shell over a fake
    /proc tree, with cat/ls shims that inject exit statuses, partial output, errors and races."""

    def __init__(self, env, proc, shim, faults, state):
        super().__init__('adb', 'SER123')
        self.env, self.proc_root, self.shim, self.faults, self.state = env, str(proc), str(shim), str(faults), str(state)
        self.scan_work_root = str(Path(state).parent)
        self.last_rc = None

    def environ(self):
        name, shell, real = self.env
        return dict(os.environ, PATH=f'{self.shim}:{real}:/usr/bin:/bin', A01_REAL=real, A01_FAULTS=self.faults,
                    A01_STATE=self.state, LC_ALL='C')

    def sh(self, command, timeout=120):
        """adb shell: the remote exit status is propagated (shell protocol v2)."""
        r = subprocess.run([self.env[1], '-c', command], capture_output=True, env=self.environ(), timeout=60)
        if r.returncode:
            raise FlashError(f'shell failed ({r.returncode}): {r.stderr[-300:]!r}')
        return r.stdout.decode(errors='replace').strip()

    def exec_out(self, script, timeout=120):
        """adb exec-out: raw stdout (stderr merged), the remote exit status is NOT propagated."""
        r = subprocess.run([self.env[1], '-c', script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           env=self.environ(), timeout=60)
        self.last_rc = r.returncode
        return r.stdout


def load_installer(rel, name):
    """A preserved installer revision (scripts/r3d/ or scripts/r3d-varredura1/)."""
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / rel / 'flash_pair.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ZOMBIE_FAULT = 'cat @R/508/mountinfo * err Invalid argument'


@unittest.skipUnless(os.name == 'posix' and Path('/bin/cat').exists(), 'needs a POSIX host')
class MountScanRealShell(unittest.TestCase):
    """mount_scan_script executed by real shells and tools (dash/bash with GNU coreutils; mksh 59c and
    dash with toybox 0.8.9 when present offline) with faults injected into every relevant probe."""
    ENVS = shell_environments()

    def setUp(self):
        self.tmp = fd.new_tmp()
        self.shim = self.tmp / 'shim'
        self.shim.mkdir()
        for tool in ('cat', 'ls', 'tr', 'readlink', 'stat', 'sha256sum'):
            (self.shim / tool).write_bytes(SHIM.encode())
            (self.shim / tool).chmod(0o755)
        self.count = 0

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def add(root, pid, kind='zombie', state=None, threads=1, tasks=None, fds=0, comm='pigz', ppid=415,
            starttime=4242, mountinfo='', alt_stat=None, ns=None, thread_ns=None):
        """A fake /proc/<pid>. A live process has ns/mnt as a symlink to its namespace (readlink
        answers like the kernel), the same for every task (thread_ns: {tid: ns | None for no ns})."""
        state = state or ('Z' if kind == 'zombie' else 'S')
        p = root / pid
        (p / 'task').mkdir(parents=True)
        (p / 'fd').mkdir()
        (p / 'stat').write_bytes((stat_line(pid, state, starttime, comm, ppid) + '\n').encode())
        (p / 'status').write_bytes((status_text(pid, state=state, threads=threads, comm=comm, ppid=ppid) + '\n').encode())
        mountinfo = mountinfo.encode() if isinstance(mountinfo, str) else mountinfo
        ns = ns or (fd.INIT_NS if pid == '1' else ns_of(pid))
        for t in tasks or [pid]:
            (p / 'task' / t).mkdir()
            tns = (thread_ns or {}).get(t, ns if kind != 'zombie' else None)
            if tns:
                (p / 'task' / t / 'ns').mkdir()
                os.symlink(tns, p / 'task' / t / 'ns' / 'mnt')
                (p / 'task' / t / 'mountinfo').write_bytes(mountinfo)
        for i in range(fds):
            (p / 'fd' / str(i)).write_bytes(b'')
        if kind != 'zombie':
            (p / 'ns').mkdir()
            os.symlink(ns, p / 'ns' / 'mnt')
            (p / 'root').mkdir()
        (p / 'mountinfo').write_bytes(mountinfo)
        if alt_stat:
            (p / 'stat.alt').write_bytes((stat_line(pid, alt_stat[0], alt_stat[1], comm, ppid) + '\n').encode())

    def devices(self, build=None, faults=(), envs=None):
        out = []
        for env in envs or self.ENVS:
            self.count += 1
            root = self.tmp / f"{env[0].replace('+', '_')}-{self.count}"
            root.mkdir()
            self.add(root, '1', 'live', comm='init', ppid=0, mountinfo=tree(mi('179:999', '/')))
            if build:
                build(root)
            ffile, state = self.tmp / f'faults-{self.count}', self.tmp / f'state-{self.count}'
            ffile.write_bytes(''.join(line.replace('@R', str(root)) + '\n' for line in faults).encode())
            state.mkdir()
            out.append((env[0], ShellDevice(env, root, self.shim, ffile, state)))
        return out

    def zombie(self, root, **kw):
        self.add(root, '508', 'zombie', **kw)

    def assert_blocked(self, pattern, build=None, faults=()):
        for name, dev in self.devices(build or self.zombie, faults):
            with self.subTest(env=name):
                with self.assertRaisesRegex(FlashError, pattern):
                    dev.mount_devnos()
                self.assertEqual(dev.exited_tasks, [])

    def test_environments_present(self):
        names = [e[0] for e in self.ENVS]
        self.assertIn('dash+gnu', names)
        if os.environ.get('A01_REQUIRE_TOYBOX') == '1':
            self.assertIn('mksh+toybox', names)

    def test_proven_zombie_is_left_out(self):
        for name, dev in self.devices(self.zombie, [ZOMBIE_FAULT]):
            with self.subTest(env=name):
                self.assertEqual(dev.mount_devnos(), {ROOT_DEV, '179:999'})
                self.assertEqual([(t['pid'], t['class']) for t in dev.exited_tasks],
                                 [(508, 'zombie-without-mount-namespace')])
                self.assertEqual(dev.mount_namespaces, {fd.INIT_NS})
                ev = dev.exited_tasks[0]['evidence']
                self.assertEqual((ev['ns_mnt'], ev['root'], ev['fds'], ev['tasks']), ('ENOENT', 'ENOENT', 0, [508]))

    def test_codex_ls_task_valid_output_error_status(self):
        self.assert_blocked('the task probe did not succeed', faults=['ls @R/508/task * rc 2', ZOMBIE_FAULT])

    def test_ls_task_partial_output_with_error(self):
        self.assert_blocked('the task probe did not succeed', lambda r: self.zombie(r, tasks=['508', '509']),
                            ['ls @R/508/task * partial 1', ZOMBIE_FAULT])

    def test_task_list_failure_of_a_live_process_blocks(self):
        """Revision 3 lists the threads of every process whose namespace was read: a failing listing
        (valid output with an error status, or a partial one that hides a thread in another namespace)
        blocks unless the process is proven gone."""
        def live(root):
            self.add(root, '300', 'live', tasks=['300', '301'], mountinfo=tree(mi('179:998', '/')),
                     thread_ns={'301': ns_of('301')})
        for fault in ('ls @R/300/task * rc 2', 'ls @R/300/task * partial 1'):
            with self.subTest(fault=fault):
                self.assert_blocked(r'process 300: its threads could not be listed and it is not proven gone', live, [fault])
        for name, dev in self.devices(live):  # control: without the fault, thread 301 is inventoried
            with self.subTest(env=name, control=True):
                dev.mount_devnos()
                self.assertEqual(dev.mount_namespaces, {fd.INIT_NS, ns_of('300'), ns_of('301')})

    def test_namespace_reads_need_status_zero_and_coverage_is_decided_like_the_parser(self):
        """readlink of a thread's namespace and of the namespace after a view: valid output with an
        error status is a failure. A view whose namespace could not be confirmed after the read does
        not cover, so the next task of that namespace is read; a covered namespace is not read again."""
        def one(root):
            self.add(root, '300', 'live', mountinfo=tree(mi('179:998', '/')))

        def two(root):
            self.add(root, '300', 'live', tasks=['300', '301'], mountinfo=tree(mi('179:998', '/')))
        self.assert_blocked('thread 301 of process 300: its mount namespace could not be read and it is not proven gone',
                            two, ['readlink @R/300/task/301/ns/mnt 1 rc 2'])
        self.assert_blocked(re.escape('without a complete view') +'.*' + re.escape(f'{ns_of("300")} (process 300)'),
                            one, ['readlink @R/300/ns/mnt 2 rc 2'])
        for faults in ([], ['readlink @R/300/ns/mnt 2 silent 1'], ['readlink @R/300/ns/mnt 2 rc 2']):
            for name, dev in self.devices(two, faults):
                with self.subTest(env=name, faults=faults):
                    nonce = 'c' * 16
                    out = dev.exec_out(fp.mount_scan_script(dev.proc_root, f'{dev.scan_work_root}/a01-scan-{nonce}', nonce))
                    scan = fp.parse_mount_scan(out, nonce, dev.proc_root)
                    views = [(v['pid'], v['tid'], v['result']) for v in scan['views'] if v['pid'] == '300']
                    self.assertEqual(views, [('300', '300', 'complete')] if not faults else
                                     [('300', '300', 'restricted'), ('300', '301', 'complete')])
                    self.assertIn(ns_of('300'), scan['covered'])

    def test_codex_cat_stat_valid_output_error_status(self):
        self.assert_blocked('the stat1 probe did not succeed', faults=['cat @R/508/stat 1 rc 2', ZOMBIE_FAULT])
        self.assert_blocked('the stat2 probe did not succeed', faults=['cat @R/508/stat 2 rc 2', ZOMBIE_FAULT])

    def test_status_valid_output_error_status(self):
        """The Threads evidence (formerly grep) now comes from cat status, whose status must be 0."""
        self.assert_blocked('the status probe did not succeed', faults=['cat @R/508/status * rc 2', ZOMBIE_FAULT])
        self.assert_blocked('the status probe did not succeed', faults=['cat @R/508/status * partial 1', ZOMBIE_FAULT])

    def test_descriptor_listing_partial_or_failing(self):
        self.assert_blocked('the fd probe did not succeed', lambda r: self.zombie(r, fds=2),
                            ['ls @R/508/fd * partial 1', ZOMBIE_FAULT])
        self.assert_blocked('the fd probe did not succeed', faults=['ls @R/508/fd * rc 2', ZOMBIE_FAULT])
        self.assert_blocked('the fd probe did not succeed', faults=['ls @R/508/fd * err Permission denied', ZOMBIE_FAULT])

    def test_unreadable_descriptor_inventory_is_not_absence(self):
        def descriptors(root):
            directory = root / '1' / 'task' / '1' / 'fd'
            directory.mkdir()
            os.symlink('/dev/null', directory / '7')
            os.symlink('/proc/a01-nonexistent', root / '300')
        for fault, pattern in (
                ('ls @R/ * rc 2', r'shell failed \(97\)'),
                ('ls @R/1/task * rc 2', 'could not read'),
                ('ls @R/300/ * rc 127', 'could not read'),
                ('ls @R/1/task/1/fd * partial 1', 'could not read'),
                ('readlink @R/1/task/1/fd/7 * rc 2', 'could not read'),
                ('stat @R/1/task/1/fd/7 * rc 2', 'could not read')):
            for name, dev in self.devices(descriptors, [fault]):
                with self.subTest(env=name, fault=fault):
                    with self.assertRaisesRegex(FlashError, pattern):
                        dev.open_devnos()
        for name, dev in self.devices(descriptors):
            with self.subTest(env=name, control=True):
                self.assertEqual(dev.open_devnos(), set())

    def test_namespace_and_root_errors_are_not_absence(self):
        for fault, pattern in (('cat @R/508/ns/mnt * err Permission denied', 'mount namespace is not proven absent'),
                               ('cat @R/508/ns/mnt * err Input/output error', 'mount namespace is not proven absent'),
                               ('cat @R/508/ns/mnt * silent 1', 'mount namespace is not proven absent'),
                               ('cat @R/508/root * err Permission denied', 'root directory is not proven absent'),
                               ('cat @R/508/root * silent 2', 'root directory is not proven absent')):
            with self.subTest(fault=fault):
                self.assert_blocked(pattern, faults=[fault, ZOMBIE_FAULT])

    def test_existing_namespace_or_root_blocks(self):
        def with_ns(r):
            self.zombie(r)
            (r / '508' / 'ns').mkdir()
            (r / '508' / 'ns' / 'mnt').write_bytes(b'')
        self.assert_blocked('mount namespace is not proven absent', with_ns, [ZOMBIE_FAULT])

        def with_root(r):
            self.zombie(r)
            (r / '508' / 'root').mkdir()
        self.assert_blocked('root directory is not proven absent', with_root, [ZOMBIE_FAULT])

    def test_existence_check_failures_are_not_disappearance(self):
        self.assert_blocked(r'existence check \(exist1\)', faults=['ls @R/508/ 1 err Permission denied', ZOMBIE_FAULT])
        self.assert_blocked(r'existence check \(end\)', faults=['ls @R/508/ 2 err Permission denied', ZOMBIE_FAULT])
        self.assert_blocked(r'existence check \(end\)', faults=['ls @R/508/ 2 silent 2', ZOMBIE_FAULT])
        self.assert_blocked(r'existence check \(exist1\)', faults=['ls @R/508/ 1 rc 2', ZOMBIE_FAULT])

    def test_proven_disappearance_before_and_during_the_probe(self):
        for faults, stage in ((['cat @R/508/mountinfo 1 vanish'], 'before-probe'),
                              (['cat @R/508/mountinfo 2 vanish', ZOMBIE_FAULT], 'during-probe')):
            for name, dev in self.devices(self.zombie, faults):
                with self.subTest(env=name, stage=stage):
                    self.assertEqual(dev.mount_devnos(), {ROOT_DEV, '179:999'})
                    self.assertEqual([(t['pid'], t['class'], t['evidence']['stage']) for t in dev.exited_tasks],
                                     [(508, 'vanished', stage)])
                    self.assertTrue(dev.exited_tasks[0]['evidence']['end'].endswith(ENOENT))

    def test_process_list_failure_blocks(self):
        self.assert_blocked('process list .* could not be read', faults=['ls @R/ * rc 2', ZOMBIE_FAULT])
        self.assert_blocked('process list .* could not be read', faults=['ls @R/ * partial 2', ZOMBIE_FAULT])

    def test_active_process_with_unreadable_mountinfo_blocks(self):
        """Revision 3: a live process whose namespace cannot be read is judged by the zombie evidence
        (it is not one); a live process alone in its namespace whose view cannot be read leaves
        that namespace uncovered."""
        def live(r):
            self.add(r, '508', 'live', fds=3, mountinfo=tree(mi('179:42', '/data')))
        self.assert_blocked('not a zombie', live, ['readlink @R/508/ns/mnt * silent 1',
                                                   'cat @R/508/mountinfo * err Invalid argument'])
        self.assert_blocked('not a zombie', live, ['readlink @R/508/ns/mnt * err Permission denied',
                                                   'cat @R/508/mountinfo * err Permission denied'])
        for fault in ('cat @R/508/mountinfo * err Invalid argument', 'cat @R/508/mountinfo * err Permission denied',
                      'cat @R/508/mountinfo * rc 1', 'stat * * rc 1', 'sha256sum * * rc 1', 'sha256sum * * silent 1'):
            with self.subTest(fault=fault):
                self.assert_blocked(r'without a complete view.*mnt:\[4026532348\] \(process 508\)', live, [fault])

    def test_pid_reused_and_state_changed(self):
        self.assert_blocked('reused', lambda r: self.zombie(r, alt_stat=('Z', 9999)), ['cat @R/508/stat 2 alt', ZOMBIE_FAULT])
        self.assert_blocked('not a zombie', lambda r: self.zombie(r, state='R', alt_stat=('Z', 4242)),
                            ['cat @R/508/stat 2 alt', ZOMBIE_FAULT])

    def test_output_spanning_lines_is_not_cut_to_its_first_line(self):
        """A probe whose first line alone would be valid evidence is still rejected when more follows."""
        self.assert_blocked('the stat1 probe did not succeed', faults=['cat @R/508/stat 1 extra garbage', ZOMBIE_FAULT])
        self.assert_blocked('the stat2 probe did not succeed', faults=['cat @R/508/stat 2 extra garbage', ZOMBIE_FAULT])
        self.assert_blocked('mount namespace is not proven absent',
                            faults=[f'cat @R/508/ns/mnt * err2 {ENOENT}', ZOMBIE_FAULT])
        self.assert_blocked('root directory is not proven absent', faults=[f'cat @R/508/root * err2 {ENOENT}', ZOMBIE_FAULT])
        self.assert_blocked(r'existence check \(end\)', faults=[f'ls @R/508/ 2 err2 {ENOENT}', ZOMBIE_FAULT])

    def test_zombie_leader_with_live_threads(self):
        self.assert_blocked('status Threads', lambda r: self.zombie(r, threads=3, tasks=['508', '509', '510']),
                            [ZOMBIE_FAULT])

    def test_mounts_of_every_namespace_are_collected(self):
        def build(r):
            self.add(r, '300', 'live', mountinfo=tree(mi('179:42', '/data'), mi('253:0', '/vendor', 'ro')))
            self.zombie(r)
        for name, dev in self.devices(build, [ZOMBIE_FAULT]):
            with self.subTest(env=name):
                self.assertEqual(dev.mount_devnos(), {ROOT_DEV, '179:999', '179:42', '253:0'})
                self.assertEqual(dev.mount_namespaces, {fd.INIT_NS, ns_of('300')})

    def test_rejected_installer_accepted_the_codex_cases(self):
        """Reproduces the Codex findings on 65f2c030 (scripts/r3d-varredura1) and shows the fix refuses them;
        the fix no longer runs tr at all, so a failing tr cannot affect it."""
        old = load_installer('r3d-varredura1', 'flash_pair_varredura1')
        gnu = [e for e in self.ENVS if e[0].endswith('+gnu')]

        def with_ns(r):
            self.zombie(r)
            (r / '508' / 'ns').mkdir()
            (r / '508' / 'ns' / 'mnt').write_bytes(b'')
        cases = {
            'ls task status 2': (self.zombie, ['ls @R/508/task * rc 2'], 'block'),
            'cat stat status 2': (self.zombie, ['cat @R/508/stat * rc 2'], 'block'),
            'readlink failure taken as absence': (with_ns, ['readlink @R/508/ns/mnt * silent 1'], 'block'),
            'tr status 2 (tr not used by the fix)': (self.zombie, ['tr * * rc 2'], 'accept'),
        }
        for case, (build, faults, new) in cases.items():
            for name, dev in self.devices(build, faults + [ZOMBIE_FAULT], envs=gnu):
                with self.subTest(case=case, env=name):
                    olddev = old.AdbDevice('adb', 'SER123')
                    olddev.proc_root, olddev.sh = dev.proc_root, dev.sh
                    olddev.mount_devnos()
                    self.assertEqual([t['class'] for t in olddev.exited_tasks], ['zombie-without-mount-namespace'])
                    if new == 'block':
                        with self.assertRaises(FlashError):
                            dev.mount_devnos()
                    else:
                        dev.mount_devnos()
                        self.assertEqual([t['class'] for t in dev.exited_tasks], ['zombie-without-mount-namespace'])

    def test_r3d_installer_blocked_on_the_same_zombie(self):
        """Reproduces the field report: the r3d scan stops on a zombie (mountinfo EINVAL)."""
        old = load_installer('r3d', 'flash_pair_r3d')
        for name, dev in self.devices(self.zombie, [ZOMBIE_FAULT], envs=[e for e in self.ENVS if e[0].endswith('+gnu')]):
            with self.subTest(env=name):
                olddev, seen = old.AdbDevice('adb', 'SER123'), []

                def sh(cmd, timeout=0, dev=dev, seen=seen):
                    seen.append('/proc/[0-9]*/mountinfo' in cmd)  # the r3d scan names /proc itself
                    return dev.sh(cmd.replace('/proc/', f'{dev.proc_root}/'), timeout)
                olddev.sh = sh
                with self.assertRaisesRegex(old.FlashError, r"could not read: \['A01-ERR .*/508/mountinfo'\]"):
                    olddev.mount_devnos()
                self.assertEqual(seen, [True])


class ScanAsserts(unittest.TestCase):
    """mount_devnos over canned raw bytes (the nonce of each run is substituted for @NONCE@)."""

    def dev(self, out):
        d = fp.AdbDevice('adb', 'SER123')
        d.exec_out = lambda script, timeout=0: fd.with_nonce(out, script)
        return d

    def accepted(self, out):
        d = self.dev(out)
        return d, d.mount_devnos()

    def blocked(self, out, pattern=''):
        d = self.dev(out)
        d.exited_tasks, d.mount_namespaces = ['stale'], {'stale'}
        with self.assertRaisesRegex(FlashError, pattern):
            d.mount_devnos()
        self.assertEqual((d.exited_tasks, d.mount_namespaces), ([], set()))


NS_X, NS_Y = ns_of('600'), ns_of('700')


class MountScanIntegrity(ScanAsserts):
    """Revision 3, on canned bytes: each view's bytes are checked against their own metadata, every
    record must be in its place, and every mount namespace in use needs a complete view."""

    def base(self, **extra):
        readable = {'1': [mi('179:999', '/')], '300': {'ns': NS_Y, 'data': tree(mi('179:42', '/data'), mi('259:46', '/x'))}}
        readable.update(extra)
        return readable

    def test_empty_view_with_status_zero_blocks(self):
        """Codex finding 1.1: a chrooted process's mountinfo read with status 0 and zero bytes."""
        self.blocked(scan_output(readable=self.base(**{'600': {'ns': NS_X, 'data': b''}})),
                     r'without a complete view.*mnt:\[4026532440\] \(process 600\)')

    def test_restricted_non_empty_view_blocks(self):
        restricted = tree(mi('179:42', '/data'), root=False)  # no namespace root entry: chroot elsewhere
        self.blocked(scan_output(readable=self.base(**{'600': {'ns': NS_X, 'data': restricted}})),
                     r'mnt:\[4026532440\] \(process 600\)')
        # A "/" entry that is not self-parented (the chroot is a mount point) is not the namespace root.
        self.blocked(scan_output(readable=self.base(**{'600': {'ns': NS_X, 'data': b'40 30 0:9 / / rw - tmpfs t rw\n'}})),
                     r'mnt:\[4026532440\] \(process 600\)')

    def test_namespace_with_processes_of_different_roots(self):
        restricted = tree(mi('179:77', '/only-in-chroot'), root=False)
        for order, (first, second) in {'restricted first': (restricted, tree(mi('179:78', '/z'))),
                                       'complete first': (tree(mi('179:78', '/z')), restricted)}.items():
            with self.subTest(order=order):
                out = scan_output(readable=self.base(**{'600': {'ns': NS_X, 'data': first}, '601': {'ns': NS_X, 'data': second}}))
                scan = fp.parse_mount_scan(fd.with_nonce(out, 'a01-scan-' + 'c' * 16), 'c' * 16)
                self.assertIn(NS_X, scan['covered'])
                got = [(v['pid'], v['result']) for v in scan['views'] if v['ns'] == NS_X]
                # Once a complete view covers the namespace, the scan reads no further view of it.
                self.assertEqual(got, [('600', 'restricted'), ('601', 'complete')] if order == 'restricted first'
                                 else [('600', 'complete')])
                self.assertIn('179:78', scan['devs'])
                if order == 'restricted first':
                    self.assertIn('179:77', scan['devs'])  # restricted views still contribute their mounts

    def test_namespace_without_a_complete_representative_blocks(self):
        r = tree(mi('179:77', '/a'), root=False)
        self.blocked(scan_output(readable=self.base(**{p: {'ns': NS_X, 'data': r} for p in ('600', '601', '602')})),
                     r'mnt:\[4026532440\] \(process 600, process 601, process 602\)')

    def test_view_that_cannot_be_read_does_not_cover(self):
        self.blocked(scan_output(readable=self.base(**{'600': {'ns': NS_X, 'fail': True}})), r'mnt:\[4026532440\]')

    def test_thread_in_another_namespace(self):
        """A non-leader thread can unshare its mount namespace (CLONE_NEWNS implies CLONE_FS)."""
        def thread(data):
            return self.base(**{'1': {'data': tree(mi('179:999', '/')), 'tids': ['1', '7'],
                                      'threads': {'7': {'ns': NS_X, 'data': data}}}})
        self.blocked(scan_output(readable=thread(tree(mi('179:55', '/t'), root=False))),
                     r'mnt:\[4026532440\] \(thread 7 of process 1\)')
        self.blocked(scan_output(readable=thread(b'')), r'thread 7 of process 1')
        _, devs = self.accepted(scan_output(readable=thread(tree(mi('179:55', '/t')))))
        self.assertIn('179:55', devs)

    def test_threads_in_the_same_namespace_are_not_read_again(self):
        out = scan_output(readable=self.base(**{'1': {'data': tree(mi('179:999', '/')), 'tids': ['1', '7', '8']}}))
        self.assertEqual(out.count(b'A01-M 1 '), 2)  # begin and end of the leader's view only
        self.accepted(out)

    def test_gone_thread_and_process_need_enoent(self):
        gone_t = f'ls: /proc/1/task/7/: {ENOENT}'
        for text, rc, ok in ((gone_t, 1, True), (f"ls: cannot access '/proc/1/task/7/': {ENOENT}", 2, True),
                             ('ls: /proc/1/task/7/: Permission denied', 1, False), (gone_t, 0, False), ('', 1, False),
                             (f'ls: /proc/1/task/8/: {ENOENT}', 1, False), (gone_t, 127, False)):
            out = scan_output(readable=self.base(**{'1': {'data': tree(mi('179:999', '/')), 'tids': ['1', '7'],
                                                          'threads': {'7': {'gone': (rc, text)}}}}))
            with self.subTest(thread=(rc, text)):
                if ok:
                    self.accepted(out)
                else:
                    self.blocked(out, 'thread 7 of process 1: .* not proven gone')
        for text, rc, ok in ((f'ls: /proc/300/: {ENOENT}', 1, True), ('ls: /proc/300/: Permission denied', 1, False),
                             (f'ls: /proc/300/: {ENOENT}', 0, False)):
            out = scan_output(readable=self.base(**{'300': {'ns': NS_Y, 'data': tree(mi('179:42', '/data')),
                                                            'task_rc': 1, 'gone': (rc, text)}}))
            with self.subTest(process=(rc, text)):
                if ok:
                    self.accepted(out)
                else:
                    self.blocked(out, 'process 300: its threads could not be listed and it is not proven gone')

    def test_task_list_must_name_the_process_once(self):
        for tids in (['7'], ['1', '1'], ['1', 'x'], ['1', '']):
            with self.subTest(tids=tids):
                out = scan_output(readable=self.base(**{'1': {'data': tree(mi('179:999', '/')), 'tids': tids,
                                                              'threads': {t: {'ns': fd.INIT_NS} for t in tids}}}))
                self.blocked(out, 'unparsable task list|expected')

    def test_record_without_its_data_blocks(self):
        good = scan_output(readable=self.base())
        head = good.index(b'A01-M 300 300 begin')
        body = good.index(b'\n', head) + 1
        end = good.index(b'A01-M 300 300 end')
        self.blocked(good[:body] + good[end:], 'expected the end of the view|truncated')
        # The revision 2 success marker means nothing in revision 3.
        self.blocked(good.replace(b'A01-P 300 task', b'A01-S ok 300\nA01-P 300 task'), 'expected the task list of process 300')

    def test_metadata_must_match_the_bytes_received(self):
        data = tree(mi('179:42', '/data'), mi('259:46', '/x'))
        restricted = tree(mi('179:42', '/data'), root=False)
        cases = {
            'size + 1': (data, {'size': len(data) + 1}, 'expected the end of the view'),
            'size - 1': (data, {'size': len(data) - 1}, 'expected the end of the view'),
            'size 0': (data, {'size': 0}, 'expected the end of the view'),
            'size beyond the capture': (data, {'size': 1000000}, r'view of 300/300 truncated'),
            'lines + 1': (data, {'lines': data.count(b'\n') + 1}, '3 lines received, 4 declared'),
            'lines - 1': (data, {'lines': data.count(b'\n') - 1}, '3 lines received, 2 declared'),
            'digest of other bytes': (data, {'sha': sha(data + b'x')}, 'SHA-256 differs'),
            'digest not hex': (data, {'sha': 'g' * 64}, 'expected the view of 300/300'),
            'namespace label': (data, {'label': NS_X}, r'labeled mnt:\[4026532440\]'),
            'complete flag without the root entry': (restricted, {'flag': 1}, 'contradicts its data'),
            'restricted flag with the root entry': (data, {'flag': 0}, 'contradicts its data'),
        }
        for name, (d, over, pattern) in cases.items():
            with self.subTest(case=name):
                self.blocked(scan_output(readable=self.base(**{'300': {'ns': NS_Y, 'data': d, 'over': over}})), pattern)

        malformed_ns = {'ns': 'not-a-mount-namespace', 'data': data}
        self.blocked(scan_output(readable=self.base(**{'300': malformed_ns})),
                     r'process 300: unparsable mount namespace')

    def test_data_bound_to_the_wrong_task_blocks(self):
        good = scan_output(readable=self.base())
        v1 = good[good.index(b'A01-M 1 1 begin'):good.index(b'A01-P 1 task')]
        v300 = good[good.index(b'A01-M 300 300 begin'):good.index(b'A01-P 300 task')]
        cases = {
            'views swapped': good.replace(v1, b'@1@').replace(v300, v1).replace(b'@1@', v300),
            'view relabeled to another pid': good.replace(b'A01-M 300 300 ', b'A01-M 301 300 '),
            'view relabeled to another thread': good.replace(b'A01-M 300 300 ', b'A01-M 300 301 '),
            'view moved after the task list': good.replace(v300, b'').replace(b'A01-P 300 task 0 =300\n',
                                                                               b'A01-P 300 task 0 =300\n' + v300),
            'view repeated': good.replace(v300, v300 + v300),
            'view of a covered namespace': good.replace(b'A01-P 1 task 0 =1\n', b'A01-P 1 task 0 =1\n' + v1),
            'end of another view': good.replace(b'A01-M 300 300 end', b'A01-M 1 1 end'),
        }
        self.accepted(good)
        for name, out in cases.items():
            with self.subTest(case=name):
                self.blocked(out)

    def test_namespace_change_during_the_read(self):
        for over in ({'after': NS_X}, {'end_rc': 1}, {'after': ''}):
            with self.subTest(over=over):
                self.blocked(scan_output(readable=self.base(**{'300': dict({'ns': NS_Y, 'data': tree(mi('259:46', '/x'))}, **over)})),
                             r'mnt:\[4026532540\] \(process 300\)')

    def test_complete_flag_requires_one_closed_tree(self):
        cases = {
            'orphan parent': ROOT_LINE + '\n40 39 179:5 / /o rw - ext4 /dev/x rw\n',
            'repeated id': ROOT_LINE + '\n40 1 179:5 / /o rw - ext4 /dev/x rw\n40 1 179:6 / /p rw - ext4 /dev/y rw\n',
            'two roots': ROOT_LINE + '\n40 40 179:5 / /o rw - ext4 /dev/x rw\n',
            'root repeated': ROOT_LINE + '\n' + ROOT_LINE + '\n',
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                self.blocked(scan_output(readable=self.base(**{'300': {'ns': NS_Y, 'data': text.encode()}})),
                             'not one complete mount tree')

    def test_unparsable_mountinfo_blocks(self):
        for text in ('garbage\n', ROOT_LINE + '\n40 1 x:5 / /o rw - ext4 /dev/x rw\n', ROOT_LINE + '\n40 1 179:5 / /o rw ext4\n',
                     ROOT_LINE + '\n40 1 179:5 / /o - ext4 /dev/x rw\n', ROOT_LINE + '\n4a 1 179:5 / /o rw - ext4 /dev/x rw\n',
                     ROOT_LINE + '\n40 1 179:5 / /o rw - ext4 /dev/x\n'):
            with self.subTest(text=text[-30:]):
                self.blocked(scan_output(readable=self.base(**{'300': {'ns': NS_Y, 'data': text.encode()}})),
                             'unparsable mountinfo line')
        self.blocked(scan_output(readable=self.base(**{'300': {'ns': NS_Y, 'data': tree(mi('259:46', '/x'))[:-1]}})),
                     'does not end with a line feed')

    def test_nsfs_mount_requires_its_namespace(self):
        held = '120 1 0:4 mnt:[4026532999] /run/held rw - nsfs nsfs rw'
        self.blocked(scan_output(readable=self.base(**{'1': [mi('179:999', '/'), held]})),
                     r'mnt:\[4026532999\] \(nsfs mount /run/held seen by 1/1\)')
        _, devs = self.accepted(scan_output(readable=self.base(**{'1': [mi('179:999', '/'), held],
                                                                   '900': {'ns': 'mnt:[4026532999]', 'data': tree(mi('179:9', '/h'))}})))
        self.assertIn('179:9', devs)
        self.accepted(scan_output(readable=self.base(**{'1': [mi('179:999', '/'), '121 1 0:4 net:[4026532008] /run/n rw - nsfs nsfs rw']})))

    def test_transport_normalization_is_detected(self):
        good = scan_output(readable=self.base())
        self.accepted(good)
        for name, out in {'LF to CRLF': good.replace(b'\n', b'\r\n'), 'trailing line feed stripped': good.rstrip(),
                          'CR LF to LF inside view data': scan_output(readable=self.base(**{'300': {'ns': NS_Y, 'raw': view(
                              '300', '300', NS_Y, tree(mi('259:46', '/x')).replace(b'\n', b'\r\n')).replace(b'\r\n', b'\n')}}))}.items():
            with self.subTest(case=name):
                self.blocked(out)

    def test_every_single_line_lost_or_repeated_is_detected(self):
        """Selective loss: dropping or repeating any one line (records and view data) blocks."""
        good = scan_output({'508': zombie_ev('508')}, readable=self.base(**{
            '1': {'data': tree(mi('179:999', '/')), 'tids': ['1', '7', '9'],
                  'threads': {'7': {'ns': NS_X, 'data': tree(mi('179:55', '/t'))},
                              '9': {'gone': (1, f'ls: /proc/1/task/9/: {ENOENT}')}}}}))
        self.accepted(good)
        lines = good.split(b'\n')[:-1]
        for i in range(len(lines)):
            with self.subTest(dropped=i, line=lines[i][:40]):
                self.blocked(b''.join(l + b'\n' for j, l in enumerate(lines) if j != i))
            with self.subTest(repeated=i, line=lines[i][:40]):
                self.blocked(b''.join(l + b'\n' for l in lines[:i + 1] + lines[i:]))

    def test_every_truncation_is_detected(self):
        good = scan_output({'508': zombie_ev('508')}, readable=self.base())
        self.accepted(good)
        for n in range(len(good)):
            with self.subTest(length=n):
                self.blocked(good[:n])


def shim_env(test, env, root, faults=()):
    """Environment that runs the scan through the cat/ls/readlink/stat/sha256sum shims of
    MountScanRealShell, with faults (@R = root) - used to make a fake zombie answer EINVAL."""
    shim = test.tmp / 'shim'
    if not shim.exists():
        shim.mkdir()
        for tool in ('cat', 'ls', 'tr', 'readlink', 'stat', 'sha256sum'):
            (shim / tool).write_bytes(SHIM.encode())
            (shim / tool).chmod(0o755)
    ffile = test.tmp / f'faults-{root.name}'
    ffile.write_bytes(''.join(line.replace('@R', str(root)) + '\n' for line in faults).encode())
    state = test.tmp / f'state-{root.name}'
    state.mkdir(exist_ok=True)
    return {'PATH': f'{shim}:{env[2]}:/usr/bin:/bin', 'A01_REAL': env[2], 'A01_FAULTS': str(ffile),
            'A01_STATE': str(state), 'LC_ALL': 'C'}


def piped_run(shell, environ, script, full=False, delay=0.0):
    """Run script with stdout on a NON-BLOCKING pipe (as the Codex found it). full=True: nobody
    drains the pipe until the script has exited (deterministic pressure: every write beyond the pipe
    capacity fails with EAGAIN); otherwise it is drained `delay` seconds per 4 KiB while the script
    runs. Returns (exit status, bytes received)."""
    r, w = os.pipe()
    fcntl.fcntl(w, fcntl.F_SETFL, fcntl.fcntl(w, fcntl.F_GETFL) | os.O_NONBLOCK)
    proc = subprocess.Popen([shell, '-c', script], stdout=w, stderr=subprocess.DEVNULL, env=environ)
    os.close(w)
    if full:
        proc.wait(timeout=60)
    chunks = []
    while True:
        if delay:
            time.sleep(delay)
        b = os.read(r, 4096 if delay else 65536)
        if not b:
            break
        chunks.append(b)
    os.close(r)
    return proc.wait(timeout=60), b''.join(chunks)


def limited_run(shell, environ, script, limit, out_path):
    """Run script with stdout on a regular file under RLIMIT_FSIZE=limit and SIGXFSZ ignored: the
    write that crosses byte `limit` is cut there and the next one fails with EFBIG - an emission
    failure placed at an exact byte. Returns (exit status, bytes received)."""
    import resource
    import signal

    def limit_writes():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
    with open(out_path, 'wb') as f:
        rc = subprocess.run([shell, '-c', script], stdout=f, stderr=subprocess.DEVNULL, env=environ,
                            preexec_fn=limit_writes, timeout=60).returncode
    return rc, Path(out_path).read_bytes()


def record_kind(line):
    """Short name of a scan record (for the coverage summaries of MountScanEmission)."""
    f = line.rstrip(b'\n').split(b' ')
    if not line.startswith(b'A01-'):
        return 'view data'
    if f[0] in (b'A01-M', b'A01-T') and len(f) > 3:
        return f'{f[0].decode()} {f[3].decode()}'
    if f[0] in (b'A01-X', b'A01-P', b'A01-S') and len(f) > 2:
        return f'{f[0].decode()} {f[2 if f[0] != b"A01-S" else 1].decode()}'
    return f[0].decode()


@unittest.skipUnless(os.name == 'posix' and Path('/bin/cat').exists() and fcntl is not None, 'needs a POSIX host')
class MountScanEmission(unittest.TestCase):
    """Codex finding 1.2 with real shells and tools (dash/bash/mksh, GNU and toybox utilities).

    * Exact placement: stdout is a regular file under RLIMIT_FSIZE (SIGXFSZ ignored), so the write
      that crosses byte N is cut at N and fails (EFBIG). N is put at the first, second, middle and
      last byte of every record of a complete scan (probe values, view metadata, view data, view end,
      task lists, the final marker), so every emission of the script fails once, whole or partially.
    * Real pressure: stdout is a NON-BLOCKING pipe that nobody drains until the script has exited;
      the status probe of an exited process (pid 2) is padded over a 9 KiB window, so the pipe fills
      at many different points (EAGAIN on whole records, partial writes of long ones).
    Every failed run must end with status 97, emit nothing after the failure (its output is a prefix
    of the complete output), never print the final marker, remove its work directory and be rejected
    by the parser; a run that did not fail must be complete and verified."""
    ENVS = shell_environments()
    FAULTS = [ZOMBIE_FAULT, ZOMBIE_FAULT.replace('/508/', '/2/')]

    def setUp(self):
        self.tmp = fd.new_tmp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def build(self, root, pad):
        MountScanRealShell.add(root, '1', 'live', comm='init', ppid=0, mountinfo=tree(mi('179:999', '/')))
        MountScanRealShell.add(root, '2', 'zombie')
        (root / '2' / 'status').write_bytes((status_text('2') + '\nPad:\t' + 'p' * pad + '\n').encode())
        MountScanRealShell.add(root, '300', 'live', mountinfo=tree(mi('179:42', '/data'), *[mi(f'179:{i}', f'/m{i}') for i in range(40)],
                                                                   '7000 1 259:46 / /target-data rw - ext4 /dev/block/x rw'))
        MountScanRealShell.add(root, '508', 'zombie')

    def prepare(self, env, pad):
        root = self.tmp / f"{env[0].replace('+', '_')}-{pad}"
        shutil.rmtree(root, ignore_errors=True)
        root.mkdir()
        self.build(root, pad)
        return root, shim_env(self, env, root, self.FAULTS)

    def script(self, root):
        nonce = secrets.token_hex(8)
        return nonce, fp.mount_scan_script(str(root), f'{self.tmp}/a01-scan-{nonce}', nonce)

    def complete(self, env, root, environ):
        """The complete output (nonce normalized) of an undisturbed run, verified."""
        nonce, script = self.script(root)
        r = subprocess.run([env[1], '-c', script], capture_output=True, env=environ, timeout=60)  # blocking pipe
        rc, out = r.returncode, r.stdout
        self.assertEqual(rc, 0)
        scan = fp.parse_mount_scan(out, nonce, str(root))
        self.assertIn('259:46', scan['devs'])
        self.assertEqual(scan['covered'], {fd.INIT_NS, ns_of('300')})
        self.assertEqual([t['class'] for t in scan['exited']], ['zombie-without-mount-namespace'] * 2)
        return out.replace(nonce.encode(), b'N' * 16)

    def judge(self, env, rc, out, nonce, root, full, where, prefix=True):
        """Assertions for one run; returns 'complete' or the kind of record the output was cut in."""
        msg = f'{env[0]}, {where}'
        norm = out.replace(nonce.encode(), b'N' * 16)
        self.assertEqual(sorted(p.name for p in self.tmp.glob('a01-scan-*')), [], f'work directory left ({msg})')
        if rc == 0 and norm == full:
            fp.parse_mount_scan(out, nonce, str(root))
            return 'complete'
        if rc == 0:
            # only possible below the largest view: its copy into the work directory failed, so that
            # view is reported as unreadable and its namespace stays uncovered
            self.assertFalse(prefix, msg)
            with self.assertRaisesRegex(FlashError, 'without a complete view|no complete mount view', msg=msg):
                fp.parse_mount_scan(out, nonce, str(root))
            return 'view copy failed'
        self.assertEqual(rc, 97, f'the emission failure must end the script with 97 ({msg})')
        self.assertNotIn(b'A01-END-OK\n', out, f'sentinel emitted after a failure ({msg})')
        with self.assertRaises(FlashError, msg=msg):
            fp.parse_mount_scan(out, nonce, str(root))
        if not prefix:
            return 'early failure'
        # Up to the failing record the output is exactly the complete one; of the failing record only
        # some of its bytes (a prefix, or a torn subsequence when a tool lost one piece of its output
        # and wrote a later piece); nothing of any later record.
        fullx = full.replace(b'N' * 16, nonce.encode())
        d = next((i for i, (a, b) in enumerate(zip(out, fullx)) if a != b), min(len(out), len(fullx)))
        start = fullx.rfind(b'\n', 0, d) + 1
        record = fullx[start:fullx.index(b'\n', start) + 1]
        rest = iter(record)
        self.assertTrue(all(c in rest for c in out[start:]) and len(out) - start < len(record),
                        f'bytes beyond the failing record were emitted ({msg}): {out[start:][:120]!r}')
        torn = out[start:] != record[:len(out) - start]
        return record_kind(record) + (' (torn)' if torn else ' (partial)' if start < len(out) else '')

    def test_failure_at_every_record_boundary_stops_the_scan_and_is_detected(self):
        for env in self.ENVS:
            # pid 2's status is padded so that every view begins past its own size: then the copy of a
            # view into the work directory can fail (file size limit) only where the output has
            # already failed, except in the (begin offset, size) window of process 1's small view
            root, environ = self.prepare(env, 1600)
            full = self.complete(env, root, environ)
            views = [(m.start(), int(m.group(1))) for m in re.finditer(rb'A01-M [0-9]+ [0-9]+ begin \S+ ([0-9]+) ', full)]
            points, start = set(), 0
            for line in full.splitlines(keepends=True):
                end = start + len(line)
                points |= {start, start + 1, end - 1} | ({(start + end) // 2} if len(line) > 8 else set())
                start = end
            kinds = {}
            for n in sorted(points):
                nonce, script = self.script(root)
                rc, out = limited_run(env[1], environ, script, n, self.tmp / 'out')
                with self.subTest(env=env[0], limit=n):
                    # inside a (begin offset, size) window the view copy fails first and that view is
                    # reported as unreadable: the output differs there, the other invariants hold
                    kind = self.judge(env, rc, out, nonce, root, full, f'write limit {n}',
                                      prefix=not any(o < n < size for o, size in views))
                    kinds[kind] = kinds.get(kind, 0) + 1
            with self.subTest(env=env[0]):
                print(f'\n    [{env[0]}] write failure at {len(points)} byte positions of {len(full)}: {dict(sorted(kinds.items()))}',
                      end='', flush=True)
                self.assertNotIn('complete', kinds)
                for must in ('A01-X status (partial)', 'A01-M begin', 'A01-M begin (partial)', 'view data',
                             'view data (partial)', 'A01-M end (partial)', 'A01-S done', 'A01-S done (partial)'):
                    self.assertIn(must, kinds, f'{env[0]}: no failure in {must}')

    def test_existing_work_directory_stops_the_scan(self):
        """The private work directory must be created by this scan: an existing one (left over or
        planted) ends the scan with status 96 before any output, and is left alone (not ours)."""
        for env in self.ENVS:
            with self.subTest(env=env[0]):
                root, environ = self.prepare(env, 0)
                nonce, script = self.script(root)
                work = self.tmp / f'a01-scan-{nonce}'
                work.mkdir()
                r = subprocess.run([env[1], '-c', script], capture_output=True, env=environ, timeout=60)
                self.assertEqual((r.returncode, r.stdout), (96, b''))
                with self.assertRaises(FlashError):
                    fp.parse_mount_scan(r.stdout, nonce, str(root))
                self.assertTrue(work.is_dir())
                work.rmdir()

    def test_non_blocking_pipe_filled_at_many_points(self):
        for env in self.ENVS:
            root, environ = self.prepare(env, 0)
            base = len(self.complete(env, root, environ))
            kinds = {}
            for pad in range(65536 - base - 4500, 65536 - base + 4500, 97):
                root, environ = self.prepare(env, pad)
                full = self.complete(env, root, environ)
                nonce, script = self.script(root)
                rc, out = piped_run(env[1], environ, script, full=True)
                with self.subTest(env=env[0], pad=pad):
                    kind = self.judge(env, rc, out, nonce, root, full, f'pipe, pad {pad}')
                    kinds[kind] = kinds.get(kind, 0) + 1
            with self.subTest(env=env[0]):
                print(f'\n    [{env[0]}] non-blocking pipe filled, {sum(kinds.values())} runs: {dict(sorted(kinds.items()))}',
                      end='', flush=True)
                self.assertTrue(any(k.endswith('(partial)') for k in kinds), f'{env[0]}: no partial write was exercised')
                self.assertGreater(len(kinds), 2, f'{env[0]}: the pipe filled at too few kinds of records')

    def test_slow_reader_never_yields_an_incomplete_accepted_scan(self):
        """Pipe drained slowly while the scan runs: revision 3 either blocks or returns a complete,
        verified scan. Revision 2 runs alongside for comparison only (its deterministic reproduction
        is tests/repro_codex_r3.py)."""
        old = load_installer('r3d-varredura2', 'flash_pair_varredura2')
        for env in self.ENVS:
            root = self.tmp / f"slow-{env[0].replace('+', '_')}"
            root.mkdir()
            self.build(root, 70000)
            environ = shim_env(self, env, root, self.FAULTS)
            stats = {'old: accepted without 259:46': 0, 'old: other': 0, 'new: accepted without 259:46': 0,
                     'new: blocked': 0, 'new: complete': 0}
            for i in range(10):
                _, out = piped_run(env[1], environ, old.mount_scan_script(str(root)) + f'; echo {old.SENTINEL}',
                                   delay=0.0005 * (1 + i % 3))
                olddev = old.AdbDevice('adb', 'SER123')
                olddev.proc_root = str(root)
                olddev.sh = lambda c, timeout=0, out=out: out.decode(errors='replace').strip()
                try:
                    stats['old: other' if '259:46' in olddev.mount_devnos() else 'old: accepted without 259:46'] += 1
                except old.FlashError:
                    stats['old: other'] += 1
                nonce = secrets.token_hex(8)
                _, out = piped_run(env[1], environ, fp.mount_scan_script(str(root), f'{self.tmp}/a01-scan-{nonce}', nonce),
                                   delay=0.0005 * (1 + i % 3))
                try:
                    devs = fp.parse_mount_scan(out, nonce, str(root))['devs']
                    stats['new: complete' if '259:46' in devs else 'new: accepted without 259:46'] += 1
                except FlashError:
                    stats['new: blocked'] += 1
            with self.subTest(env=env[0]):
                print(f'\n    [{env[0]}] slow non-blocking reader, 10 runs each: {stats}', end='', flush=True)
                self.assertEqual(stats['new: accepted without 259:46'], 0)


def _devno(path):
    st = os.stat(path)
    return f'{os.major(st.st_dev)}:{os.minor(st.st_dev)}'


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'geteuid') and os.geteuid() == 0 and hasattr(os, 'unshare')
                     and shutil.which('mount') and shutil.which('unshare'), 'needs root on Linux (real mount namespaces)')
class MountScanRealNamespaces(unittest.TestCase):
    """Real mount namespaces, chroots, threads and nsfs references on the host kernel, scanned through
    a directory of symlinks to the processes involved. Only processes and namespaces of the test are
    touched; every mount lives in a private namespace that disappears with its processes.

    No ordinary Linux userland sees its namespace root (it pivots or moves its root, as Android's
    init does outside recovery), so every view here is restricted and the scan must block - which
    these tests demand, naming each namespace and where it was found. Revision 2 accepted every case."""
    ENVS = shell_environments()

    def setUp(self):
        self.tmp = fd.new_tmp()
        self.tmp.chmod(0o755)
        self.kids = []

    def tearDown(self):
        for pid in self.kids:
            try:
                os.kill(pid, 9)
            except OSError:
                pass
            try:
                os.waitpid(pid, 0)
            except OSError:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def child(self, body):
        """Fork a child that runs body(report) in a private mount namespace, reports, then sleeps."""
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            try:
                os.close(r)
                os.unshare(os.CLONE_NEWNS)
                subprocess.run(['mount', '--make-rprivate', '/'], check=True)
                body(lambda text: os.write(w, (text + '\n').encode()))
                os.close(w)
                time.sleep(120)
            finally:
                os._exit(0)
        os.close(w)
        self.kids.append(pid)
        with os.fdopen(r) as f:
            report = f.read().split()
        return pid, report

    @staticmethod
    def tmpfs(name):
        d = tempfile.mkdtemp(prefix=f'a01-ns-{name}-')
        subprocess.run(['mount', '-t', 'tmpfs', f'a01{name}', d], check=True)
        return d

    def proc(self, pids):
        d = Path(tempfile.mkdtemp(prefix='proc-', dir=self.tmp))
        d.chmod(0o755)
        for p in pids:
            os.symlink(f'/proc/{p}', d / str(p))
        return d

    def scan(self, env, proc):
        nonce = secrets.token_hex(8)
        r = subprocess.run([env[1], '-c', fp.mount_scan_script(str(proc), f'{self.tmp}/a01-scan-{nonce}', nonce)],
                           capture_output=True, env={'PATH': f'{env[2]}:/usr/bin:/bin', 'LC_ALL': 'C'}, timeout=120)
        self.assertEqual(r.returncode, 0)
        return nonce, r.stdout

    @staticmethod
    def views(out, pid):
        return [l.split() for l in out.split(b'\n') if l.startswith(f'A01-M {pid} '.encode()) and b' begin ' in l]

    @staticmethod
    def old_scan(proc, env):
        old = load_installer('r3d-varredura2', 'flash_pair_varredura2')
        d = old.AdbDevice('adb', 'SER123')
        d.proc_root = str(proc)
        d.sh = lambda c, timeout=0: subprocess.run([env[1], '-c', c], capture_output=True, timeout=120,
                                                   env={'PATH': f'{env[2]}:/usr/bin:/bin', 'LC_ALL': 'C'}).stdout.decode().strip()
        return d.mount_devnos()

    def test_chroot_with_empty_view(self):
        """Codex 1.1 on the real kernel: zero bytes with status 0 hide a tmpfs."""
        def body(report):
            d = self.tmpfs('empty')
            os.mkdir(f'{d}/sub')
            report(_devno(d))
            report(os.readlink('/proc/self/ns/mnt'))
            os.chroot(f'{d}/sub')
        pid, (dev, ns) = self.child(body)
        proc = self.proc([1, pid])  # with the host's init, as the Codex ran it (revision 2 needs one mount)
        for env in self.ENVS:
            with self.subTest(env=env[0]):
                nonce, out = self.scan(env, proc)
                (v,) = self.views(out, pid)
                self.assertEqual(v[4:9], [ns.encode(), b'0', b'0', sha(b'').encode(), b'0'])
                with self.assertRaisesRegex(FlashError, re.escape(f'{ns} (process {pid})')):
                    fp.parse_mount_scan(out, nonce, str(proc))
                self.assertNotIn(dev, self.old_scan(proc, env))  # revision 2 accepted it, without the tmpfs

    def test_chroot_into_a_mount_point_gives_a_restricted_non_empty_view(self):
        def body(report):
            d = self.tmpfs('outer')
            os.makedirs(f'{d}/sub/inner')
            subprocess.run(['mount', '-t', 'tmpfs', 'a01inner', f'{d}/sub/inner'], check=True)
            report(_devno(d))
            report(os.readlink('/proc/self/ns/mnt'))
            os.chroot(f'{d}/sub')
        pid, (hidden, ns) = self.child(body)
        proc = self.proc([pid])
        for env in self.ENVS:
            with self.subTest(env=env[0]):
                nonce, out = self.scan(env, proc)
                (v,) = self.views(out, pid)
                self.assertGreater(int(v[5]), 0)
                self.assertEqual(v[8], b'0')
                self.assertIn(b'a01inner', out)
                self.assertNotIn(b'a01outer', out)
                with self.assertRaisesRegex(FlashError, re.escape(f'{ns} (process {pid})')):
                    fp.parse_mount_scan(out, nonce, str(proc))
                self.assertNotIn(hidden, self.old_scan(proc, env))

    def test_namespace_with_processes_of_different_roots(self):
        """Two processes of one namespace, one chrooted: no complete view, both are named."""
        def body(report):
            d = self.tmpfs('shared')
            os.mkdir(f'{d}/sub')
            report(os.readlink('/proc/self/ns/mnt'))
            q = os.fork()
            if q == 0:
                os.closerange(3, 1024)  # not the report pipe: the parent's report must end now
                os.chroot(f'{d}/sub')
                time.sleep(120)
                os._exit(0)
            report(str(q))
        pid, (ns, q) = self.child(body)
        self.kids.append(int(q))
        proc = self.proc([pid, int(q)])
        a, b = sorted([str(pid), q])
        for env in self.ENVS:
            with self.subTest(env=env[0]):
                nonce, out = self.scan(env, proc)
                self.assertEqual(len(self.views(out, pid)) + len(self.views(out, q)), 2)
                with self.assertRaisesRegex(FlashError, re.escape(f'{ns} (process {a}, process {b})')):
                    fp.parse_mount_scan(out, nonce, str(proc))

    def test_thread_with_its_own_namespace(self):
        """A non-leader thread unshares and mounts a tmpfs; only the per-thread inventory sees it."""
        code = ('import os, subprocess, tempfile, threading, time\n'
                'def t():\n'
                '    os.unshare(os.CLONE_NEWNS)\n'
                '    subprocess.run(["mount", "--make-rprivate", "/"], check=True)\n'
                '    d = tempfile.mkdtemp(prefix="a01-ns-thread-")\n'
                '    subprocess.run(["mount", "-t", "tmpfs", "a01thread", d], check=True)\n'
                '    st, tid = os.stat(d), threading.get_native_id()\n'
                '    print(tid, os.readlink(f"/proc/self/task/{tid}/ns/mnt"), f"{os.major(st.st_dev)}:{os.minor(st.st_dev)}", flush=True)\n'
                '    time.sleep(120)\n'
                'threading.Thread(target=t, daemon=True).start()\n'
                'time.sleep(120)\n')
        p = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE, text=True)
        self.kids.append(p.pid)
        tid, ns, dev = p.stdout.readline().split()
        self.assertNotEqual(ns, os.readlink(f'/proc/{p.pid}/ns/mnt'))
        proc = self.proc([p.pid])
        for env in self.ENVS:
            with self.subTest(env=env[0]):
                nonce, out = self.scan(env, proc)
                self.assertIn(f'A01-T {p.pid} {tid} ns 0 ={ns}'.encode(), out)
                with self.assertRaisesRegex(FlashError, re.escape(f'{ns} (thread {tid} of process {p.pid})')):
                    fp.parse_mount_scan(out, nonce, str(proc))
                self.assertNotIn(dev, self.old_scan(proc, env))  # revision 2 read only the leader

    def test_namespace_held_by_an_nsfs_bind_mount(self):
        def body(report):
            d = self.tmpfs('nsfs')
            open(f'{d}/held', 'w').close()
            subprocess.run(['unshare', f'--mount={d}/held', 'true'], check=True)
            report(f'mnt:[{os.stat(f"{d}/held").st_ino}]')  # the inode of a mounted nsfs file is the namespace id
        pid, (ns,) = self.child(body)
        self.assertRegex(ns, r'mnt:\[\d+\]')
        proc = self.proc([pid])
        for env in self.ENVS:
            with self.subTest(env=env[0]):
                nonce, out = self.scan(env, proc)
                self.assertIn(f' {ns} '.encode(), out)
                with self.assertRaisesRegex(FlashError, re.escape(f'{ns} (nsfs mount ')):
                    fp.parse_mount_scan(out, nonce, str(proc))

    def test_block_descriptor_outside_dev_and_after_unlink(self):
        # O_PATH obtains a reference to the test inode without opening a physical block device.
        alias = self.tmp / 'block-alias'
        os.mknod(alias, stat.S_IFBLK | 0o600, os.makedev(240, 96))
        descriptor = os.open(alias, os.O_PATH)
        try:
            proc = self.proc([os.getpid()])
            for deleted in (False, True):
                if deleted:
                    alias.unlink()
                for env in self.ENVS:
                    with self.subTest(env=env[0], deleted=deleted):
                        dev = ShellDevice(env, proc, self.tmp, self.tmp / 'no-faults', self.tmp)
                        dev.environ = lambda env=env: {'PATH': f'{env[2]}:/usr/bin:/bin', 'LC_ALL': 'C'}
                        self.assertIn('240:96', dev.open_devnos())
        finally:
            os.close(descriptor)

    def test_namespace_held_only_by_a_descriptor_is_reported(self):
        def body(report):
            r, w = os.pipe()
            q = os.fork()
            if q == 0:
                os.unshare(os.CLONE_NEWNS)
                os.write(w, b'x')
                time.sleep(120)
                os._exit(0)
            os.read(r, 1)
            held = os.open(f'/proc/{q}/ns/mnt', os.O_RDONLY)
            report(os.readlink(f'/proc/self/fd/{held}'))
            os.kill(q, 9)
            os.waitpid(q, 0)
        pid, (ns,) = self.child(body)
        proc = self.proc([pid])
        for env in self.ENVS:
            with self.subTest(env=env[0]):
                d = ShellDevice(env, proc, self.tmp, self.tmp / 'no-faults', self.tmp)
                d.environ = lambda env=env: {'PATH': f'{env[2]}:/usr/bin:/bin', 'LC_ALL': 'C'}
                d.open_devnos()
                self.assertIn(ns, d.fd_namespaces)


@unittest.skipUnless(os.name == 'posix' and Path('/proc/self/stat').exists(), 'needs Linux /proc')
class MountScanRealKernelExits(unittest.TestCase):
    """Real zombies, a vanished pid and a zombie leader with a live thread, scanned next to a
    synthetic process 1 whose view is complete (no host process sees its namespace root)."""
    ENVS = shell_environments()

    def test_real_exited_processes(self):
        tmp = fd.new_tmp()
        zombie = subprocess.Popen(['sh', '-c', 'exit 0'])
        leader = subprocess.Popen([sys.executable, '-c', 'import ctypes, threading, time\n'
                                   'threading.Thread(target=time.sleep, args=(60,)).start()\n'
                                   'ctypes.CDLL(None).pthread_exit(None)\n'])
        gone = subprocess.Popen(['true'])
        gone.wait()
        try:
            for _ in range(100):
                states = [fp.parse_proc_stat(Path(f'/proc/{p.pid}/stat').read_text())['state'] for p in (zombie, leader)]
                if states == ['Z', 'Z']:
                    break
                time.sleep(0.05)
            for env in self.ENVS:
                for name, pid, verdict in (('zombie', zombie.pid, 'zombie-without-mount-namespace'),
                                           ('vanished', gone.pid, 'vanished'),
                                           ('zombie leader with a live thread', leader.pid, None)):
                    with self.subTest(env=env[0], case=name):
                        proc = tmp / f"{env[0].replace('+', '_')}-{name.replace(' ', '_')}"
                        proc.mkdir()
                        MountScanRealShell.add(proc, '1', 'live', comm='init', ppid=0, mountinfo=tree(mi('179:999', '/')))
                        os.symlink(f'/proc/{pid}', proc / str(pid))
                        nonce = secrets.token_hex(8)
                        r = subprocess.run([env[1], '-c', fp.mount_scan_script(str(proc), f'{tmp}/a01-scan-{nonce}', nonce)],
                                           capture_output=True, env={'PATH': f'{env[2]}:/usr/bin:/bin', 'LC_ALL': 'C'}, timeout=60)
                        if name == 'zombie' and os.geteuid() != 0:
                            # Linux gives a zombie's fd directory to root (no mm left); the installer
                            # runs as uid 0 (TWRP). Without root the probe fails and the scan blocks.
                            with self.assertRaisesRegex(FlashError, 'the fd probe did not succeed'):
                                fp.parse_mount_scan(r.stdout, nonce, str(proc))
                        elif verdict:
                            scan = fp.parse_mount_scan(r.stdout, nonce, str(proc))
                            self.assertEqual([t['class'] for t in scan['exited']], [verdict])
                        else:
                            with self.assertRaisesRegex(FlashError, 'status Threads'):
                                fp.parse_mount_scan(r.stdout, nonce, str(proc))
        finally:
            leader.kill()
            leader.wait()
            zombie.wait()
            shutil.rmtree(tmp, ignore_errors=True)


class ScanPreflight(Base):
    """The fix seen from preflight/deploy: a proven zombie no longer blocks and is reported; every
    real occupancy and every unexpected probe failure still blocks before any digest, reservation or write."""

    def nothing_reserved(self):
        self.assertFalse(self.f.preflight_path.exists())
        self.assertIsNone(self.dev.lock)
        self.assertEqual(self.dev.writes, [])

    def test_zombie_preflight_passes_and_the_report_lists_it(self):
        self.dev.scan_bytes = zombie_scan()
        report = self.f.preflight('B')
        tasks = report['occupancy']['exited_tasks']
        self.assertEqual([(t['pid'], t['class']) for t in tasks], [(508, 'zombie-without-mount-namespace')])
        self.assertEqual(json.loads(self.f.preflight_path.read_text())['occupancy'], report['occupancy'])
        self.assertEqual(report['version'], 3)

    def test_report_without_exited_tasks(self):
        self.assertEqual(self.f.preflight('B')['occupancy'], {'exited_tasks': []})

    def test_occupancy_is_covered_by_the_digest(self):
        self.dev.scan_bytes = zombie_scan()
        report = self.f.preflight('B')
        tampered = dict(report, occupancy={'exited_tasks': []})
        self.f.preflight_path.write_bytes((json.dumps(tampered, indent=2) + '\n').encode())
        with self.assertRaisesRegex(FlashError, 'modified'):
            self.f.deploy('B', report['digest'])
        self.assertEqual(self.dev.writes, [])

    def test_deploy_after_the_zombie_was_reaped(self):
        self.dev.scan_bytes = zombie_scan()
        report = self.f.preflight('B')
        self.dev.scan_bytes = scan_output()
        self.f.deploy('B', report['digest'])
        self.assertEqual(self.state(), 'intact:B')

    def test_deploy_recheck_blocks_a_new_failing_probe(self):
        self.dev.scan_bytes = zombie_scan()
        report = self.f.preflight('B')
        self.dev.scan_bytes = zombie_scan(task=(2, '508'))
        with self.assertRaisesRegex(FlashError, 'task probe'):
            self.f.deploy('B', report['digest'])
        self.assertEqual(self.dev.writes, [])

    def test_no_unexpected_failure_yields_a_digest_or_reservation(self):
        good = zombie_ev('508')
        cases = {}
        for key, (rc, out) in good.items():
            cases[f'{key}: unexpected status'] = {key: (rc + 2 if rc else 2, out)}
            cases[f'{key}: several lines'] = {key: (rc, None)}
            cases[f'{key}: missing'] = {key: None}
        cases['mnt: permission denied'] = {'mnt': (1, 'cat: /proc/508/ns/mnt: Permission denied')}
        cases['root: I/O error'] = {'root': (1, 'cat: /proc/508/root: Input/output error')}
        cases['end: permission denied'] = {'end': (1, 'ls: /proc/508/: Permission denied')}
        for name, over in cases.items():
            with self.subTest(case=name):
                self.setUp()
                self.dev.scan_bytes = zombie_scan(**over)
                with self.assertRaises(FlashError):
                    self.f.preflight('B')
                self.nothing_reserved()
        for name, lines in {'active EINVAL': scan_output({'508': active_ev('508')}),
                            'active EACCES': scan_output({'508': active_ev('508', err='Permission denied')}),
                            'scan without end': zombie_scan()[:-len(b'A01-END-OK\n')],
                            'process list failed': scan_output({'508': good}, list_rc=1),
                            'unreadable entry (A01-ERR)': zombie_scan().replace(b'A01-S done', b'A01-ERR /proc/508/mountinfo\nA01-S done')
                            }.items():
            with self.subTest(case=name):
                self.setUp()
                self.dev.scan_bytes = lines
                with self.assertRaises(FlashError):
                    self.f.preflight('B')
                self.nothing_reserved()

    def test_real_occupancy_still_blocks_with_a_zombie_present(self):
        dn = None

        def mounts(*lines):
            return lambda: setattr(self.dev, 'scan_bytes', scan_output({'508': zombie_ev('508')}, readable={
                '1': [mi('179:999', '/')], '300': [*lines] or [mi('179:998', '/x')]}))

        cases = {
            'userdata rw in another namespace': (lambda: mounts(mi(dn['userdata'], '/data'))(), 'mounted'),
            'super ro': (lambda: mounts(mi(dn['super'], '/s', 'ro'))(), 'mounted'),
            'boot rw': (lambda: mounts(mi(dn['boot'], '/b'))(), 'mounted'),
            'metadata ro': (lambda: mounts(mi(dn['metadata'], '/metadata', 'ro'))(), 'mounted'),
            'logical partition mounted': (lambda: (self.dev.dms.update({'dm-0': {
                'name': 'vendor', 'devno': '253:0', 'holders': [], 'slaves': ['mmcblk0p72']}}),
                mounts(mi('253:0', '/vendor', 'ro'))()), 'dm-0:vendor'),
            'super holders': (lambda: (mounts()(), self.dev.holders_of.update({BLOCKS['super']: ['dm-0']})), 'holders'),
            'super open': (lambda: (mounts()(), self.dev.opened.add(dn['super'])), 'holds'),
            'boot open': (lambda: (mounts()(), self.dev.opened.add(dn['boot'])), 'holds'),
            'logical partition open': (lambda: (mounts()(), self.dev.dms.update({'dm-1': {
                'name': 'system', 'devno': '253:1', 'holders': [], 'slaves': ['mmcblk0p72']}}),
                self.dev.opened.add('253:1')), 'holds'),
        }
        for name, (arrange, pattern) in cases.items():
            with self.subTest(case=name):
                self.setUp()
                dn = {n: self.dev.devnos[BLOCKS[n]] for n in ('boot', 'super', 'userdata', 'metadata')}
                arrange()
                with self.assertRaisesRegex(FlashError, pattern):
                    self.f.preflight('B')
                self.nothing_reserved()

    @unittest.skipUnless(os.name == 'posix' and shutil.which('dash') and Path('/bin/cat').exists(),
                         'needs dash and coreutils')
    def test_real_script_output_through_preflight(self):
        """The real script's output (dash + coreutils, fake /proc, injected faults) through the whole preflight."""
        rs = MountScanRealShell('test_environments_present')
        rs.setUp()
        try:
            env = [e for e in rs.ENVS if e[0] == 'dash+gnu']
            for faults, ok in (([ZOMBIE_FAULT], True), (['ls @R/508/task * rc 2', ZOMBIE_FAULT], False),
                               (['cat @R/508/ns/mnt * err Permission denied', ZOMBIE_FAULT], False),
                               (['cat @R/508/stat 2 rc 2', ZOMBIE_FAULT], False)):
                with self.subTest(faults=faults):
                    self.setUp()
                    (_, sdev), = rs.devices(rs.zombie, faults, envs=env)
                    nonce = 'f' * 16
                    out = sdev.exec_out(fp.mount_scan_script(sdev.proc_root, f'{sdev.scan_work_root}/a01-scan-{nonce}', nonce))
                    self.dev.scan_bytes = out.replace(nonce.encode(), b'@NONCE@')
                    self.dev.scan_proc_root = sdev.proc_root
                    if ok:
                        report = self.f.preflight('B')
                        self.assertEqual(report['occupancy']['exited_tasks'][0]['pid'], 508)
                    else:
                        with self.assertRaises(FlashError):
                            self.f.preflight('B')
                        self.nothing_reserved()
        finally:
            rs.tearDown()

    def test_revision3_scan_failures_yield_no_digest_reservation_or_write(self):
        good = scan_output({'508': zombie_ev('508')})
        held = '120 1 0:4 mnt:[4026532999] /run/held rw - nsfs nsfs rw'
        cases = {
            'empty view of a chrooted process': scan_output(readable={'1': [mi('179:999', '/')],
                                                                      '600': {'ns': ns_of('600'), 'data': b''}}),
            'only a restricted view': scan_output(readable={'1': {'data': tree(mi('179:999', '/'), root=False)}}),
            'thread in an uncovered namespace': scan_output(readable={'1': {'data': tree(mi('179:999', '/')), 'tids': ['1', '7'],
                                                                            'threads': {'7': {'ns': ns_of('7'), 'data': b''}}}}),
            'nsfs reference to an uncovered namespace': scan_output(readable={'1': [mi('179:999', '/'), held]}),
            'emission stopped halfway': good[:len(good) // 2],
            'no sentinel': good[:-len(b'A01-END-OK\n')],
            'data changed after it was measured': good.replace(b'179:999', b'179:998'),
            'output of another run': good.replace(b'@NONCE@', b'0123456789abcdef'),
        }
        for name, out in cases.items():
            with self.subTest(case=name):
                self.setUp()
                self.dev.scan_bytes = out
                with self.assertRaises(FlashError):
                    self.f.preflight('B')
                self.nothing_reserved()
        self.setUp()
        self.dev.fd_spaces = {'mnt:[4026532999]'}
        with self.assertRaisesRegex(FlashError, r"held by open descriptors were not inspected: \['mnt:\[4026532999\]'\]"):
            self.f.preflight('B')
        self.nothing_reserved()

    def test_revision3_deploy_recheck_failures_write_nothing(self):
        """The occupancy checks run again at deploy (snapshot) and right before the first byte."""
        good = scan_output({'508': zombie_ev('508')})
        bad = {
            'uncovered namespace': scan_output(readable={'1': [mi('179:999', '/')], '600': {'ns': ns_of('600'), 'data': b''}}),
            'truncated scan': good[:-5],
            'digest mismatch': good.replace(b'179:999', b'179:998'),
            'userdata mounted in another namespace': scan_output(readable={'1': [mi('179:999', '/')],
                                                                           '300': [mi('@USERDATA@', '/data')]}),
        }
        for stage in (1, 2):  # 1: deploy's snapshot; 2: the re-check right before the first write
            for name, out in list(bad.items()) + [('namespace held by a descriptor', None)]:
                with self.subTest(stage=stage, case=name):
                    self.setUp()
                    self.dev.scan_bytes = good
                    report = self.f.preflight('B')
                    calls, real = [], self.dev.mount_devnos

                    def flaky(out=out, calls=calls, real=real):
                        calls.append(1)
                        if len(calls) == stage:
                            if out is None:
                                self.dev.fd_spaces = {'mnt:[4026532999]'}
                            else:
                                self.dev.scan_bytes = out.replace(b'@USERDATA@', self.dev.devnos[BLOCKS['userdata']].encode())
                        return real()
                    self.dev.mount_devnos = flaky
                    with self.assertRaises(FlashError):
                        self.f.deploy('B', report['digest'])
                    self.assertEqual(self.dev.writes, [])
                    self.assertEqual(self.dev.opened_for_write, [])
                    self.assertGreaterEqual(len(calls), stage)


class ConfigSchema(unittest.TestCase):
    def setUp(self):
        self.tmp = fd.new_tmp()
        self.cfg_path, _ = fd.make_fixture(self.tmp)
        self.base = json.loads(self.cfg_path.read_text())

    def load(self, mutate, geometry=fd.GEOMETRY):
        cfg = json.loads(json.dumps(self.base))
        mutate(cfg)
        self.cfg_path.write_text(json.dumps(cfg))
        with mock.patch.object(fp, 'EXPECTED_GEOMETRY', geometry):
            return load_config(self.cfg_path)

    def test_valid(self):
        self.load(lambda c: None)

    def test_real_geometry_enforced(self):
        real = {'boot': ('/dev/block/mmcblk0p62', 67108864), 'super': ('/dev/block/mmcblk0p72', 3949985792)}
        self.assertEqual(fp.EXPECTED_GEOMETRY, real)
        with self.assertRaisesRegex(FlashError, 'size must be 67108864'):
            self.load(lambda c: None, geometry=real)

    def test_rejections(self):
        cases = {
            'boot must be': lambda c: c['blocks'].update(boot='/dev/block/mmcblk0p61'),
            'bad block entry': lambda c: c['blocks'].update(vbmeta='/dev/block/x;reboot'),
            'same block': lambda c: c['blocks'].update(metadata=c['blocks']['userdata']),
            'candidate pair must be written super': lambda c: c['pairs']['B'].update(order=['boot', 'super']),
            'rollback pair must be written boot': lambda c: c['pairs']['A'].update(order=['super', 'boot']),
            'config lacks candidate': lambda c: c.pop('candidate'),
            'same pair': lambda c: (c['pairs']['B']['boot'].update(sha256=c['pairs']['A']['boot']['sha256']),
                                    c['pairs']['B']['super'].update(sha256=c['pairs']['A']['super']['sha256'])),
            'shared super with different lp_sizes': lambda c: (
                c['pairs']['B']['super'].update(sha256=c['pairs']['A']['super']['sha256'],
                                                lp_sizes={'vendor': 512})),
            'invalid adb serial': lambda c: c.update(serial='x y'),
            'bad protected': lambda c: c.update(protected=['misc']),
            'bad identity': lambda c: c['identity'].update({'ro.x': 'a b'}),
            'bad lp entry': lambda c: c['pairs']['B']['super'].update(lp_sizes={'vendor': 1000}),
        }
        for message, mutate in cases.items():
            with self.subTest(message=message):
                with self.assertRaisesRegex(FlashError, message):
                    self.load(mutate)


class CliModes(unittest.TestCase):
    """The real CLI under plain python, -O and -OO."""
    MODES = ([], ['-O'], ['-OO'])

    def test_help(self):
        for mode in self.MODES:
            with self.subTest(mode=mode):
                r = subprocess.run([sys.executable, '-B', *mode, str(ROOT / 'scripts' / 'flash_pair.py'), '--help'],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn('Pair installer for the v0.3.0 DS Full kernel', r.stdout)
                for cmd in ('status', 'preflight', 'deploy', 'reconcile', 'reboot'):
                    self.assertIn(cmd, r.stdout)

    def test_invalid_config_stops_with_exit_1(self):
        bad = fd.new_tmp() / 'bad.json'
        bad.write_text('{}')
        for mode in self.MODES:
            with self.subTest(mode=mode):
                r = subprocess.run([sys.executable, '-B', *mode, str(ROOT / 'scripts' / 'flash_pair.py'),
                                    '--config', str(bad), 'status'], capture_output=True, text=True)
                self.assertEqual(r.returncode, 1)
                self.assertIn('STOP: config lacks', r.stderr)

    def test_full_flow_through_main(self):
        for mode in self.MODES:
            with self.subTest(mode=mode):
                r = subprocess.run([sys.executable, '-B', *mode, str(ROOT / 'tests' / 'cli_flow.py')],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr[-2000:])
                self.assertIn('CLI-FLOW-OK', r.stdout)

    def test_source_has_no_assert_and_no_misc_write(self):
        src = (ROOT / 'scripts' / 'flash_pair.py').read_text()
        self.assertNotIn('\n    assert ', src)
        self.assertNotIn('__doc__', src)
        self.assertNotIn('of=/dev/block/bootdevice/by-name/misc', src)
        self.assertEqual(src.count('by-name/misc'), 1, 'misc is only read for the BCB check')
        self.assertNotIn('|| true', src)


class ShippedExampleConfigs(unittest.TestCase):
    """Current and historical public examples load with their intended write policies."""
    R3 = {'flash-pair-r3-deploy.example.json': ('B3', 'A'), 'flash-pair-r3-rollback.example.json': ('B3', 'A2'),
          'flash-pair-r3-emergency.example.json': ('A2', 'A')}
    R3D = {name.replace('-r3-', '-r3d-'): pair for name, pair in R3.items()}
    R2 = ('flash-pair-deploy.example.json', 'flash-pair-rollback.example.json')

    def load(self, name):
        cfg = json.loads((ROOT / 'config' / name).read_text())
        cfg['expected_vbmeta'] = '0' * 64
        cfg['serial'] = 'R58N000000X'
        path = Path(fd.new_tmp()) / name
        path.write_text(json.dumps(cfg))
        return load_config(path)

    def test_all_examples_are_listed(self):
        self.assertEqual({p.name for p in (ROOT / 'config').glob('*.json')}, set(self.R3) | set(self.R3D) | set(self.R2))

    def test_r3_examples_are_boot_only_with_the_v020_super(self):
        for name, (cand, rb) in (self.R3 | self.R3D).items():
            with self.subTest(name=name):
                cfg = self.load(name)
                self.assertEqual(cfg['write_policy'], 'boot-only')
                self.assertEqual(fp.allowed_parts(cfg), ('boot',))
                self.assertEqual((cfg['candidate'], cfg['rollback']), (cand, rb))
                self.assertEqual(cfg['known_super_sha256'],
                                 'b8a15295e1105a8c44e79c9af1e9d3f90a937621f4887239010a450e7711af09')
                for pair in cfg['pairs'].values():
                    self.assertEqual(pair['order'], ['boot'])
                    self.assertEqual(pair['super']['sha256'], cfg['known_super_sha256'])

    def test_emergency_recognises_only_a2_and_a(self):
        for examples in (self.R3, self.R3D):
            for name in examples:
                if name.endswith('-emergency.example.json'):
                    with self.subTest(name=name):
                        self.assertEqual(set(self.load(name)['pairs']), {'A2', 'A'})

    def test_b3_is_pinned_to_each_snapshot(self):
        revisions = (
            (self.R3, 'r3c', '446d007a0637172bfa945dd2400f57e4a10e394be44368f783dbc15ae17e4db6'),
            (self.R3D, 'r3d', '2e09ca0f1732605bbb26e4f5815bb38670f09a36ad194604b7faf469d755fd21'),
        )
        for examples, revision, digest in revisions:
            for name, (candidate, _) in examples.items():
                if candidate == 'B3':
                    with self.subTest(name=name):
                        b3 = self.load(name)['pairs']['B3']['boot']
                        self.assertEqual(b3['sha256'], digest)
                        self.assertIn(f'off-ds-full-{revision}', b3['path'])

    def test_r2_examples_are_explicitly_legacy(self):
        for name in self.R2:
            with self.subTest(name=name):
                self.assertEqual(self.load(name)['write_policy'], 'boot+super-legacy')


if __name__ == '__main__':
    unittest.main()
