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
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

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
        with self.assertRaisesRegex(FlashError, 'did not complete'):
            self.dev(lambda c: '25 1 179:78 / /data rw').mount_devnos()

    def test_listing_with_unreadable_entry_fails(self):
        with self.assertRaisesRegex(FlashError, 'could not read'):
            self.dev(lambda c: f'A01-ERR /proc/12/mountinfo\n{fp.SENTINEL}').mount_devnos()

    def test_empty_mount_listing_fails(self):
        with self.assertRaisesRegex(FlashError, 'cannot be trusted'):
            self.dev(lambda c: fp.SENTINEL).mount_devnos()

    def test_mount_listing_parsed_by_device_number(self):
        d = self.dev(lambda c: f'25 1 179:78 / /data rw - ext4 /dev/block/dm-3 rw\n31 1 253:0 / /vendor ro\n{fp.SENTINEL}')
        self.assertEqual(d.mount_devnos(), {'179:78', '253:0'})

    def test_open_descriptors_resolved_to_device_numbers(self):
        def replies(c):
            if c.startswith('for p in'):
                return f'/dev/block/by-name/super\n/dev/null\n{fp.SENTINEL}'
            if '/dev/block/by-name/super' in c:
                return 'b3:48'
            return 'none'
        self.assertEqual(self.dev(replies).open_devnos(), {'179:72'})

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
    """r3c: every config/*.example.json loads (placeholders filled) with the intended write policy."""
    R3 = {'flash-pair-r3-deploy.example.json': ('B3', 'A'), 'flash-pair-r3-rollback.example.json': ('B3', 'A2'),
          'flash-pair-r3-emergency.example.json': ('A2', 'A')}
    R2 = ('flash-pair-deploy.example.json', 'flash-pair-rollback.example.json')

    def load(self, name):
        cfg = json.loads((ROOT / 'config' / name).read_text())
        cfg['expected_vbmeta'] = '0' * 64
        cfg['serial'] = 'R58N000000X'
        path = Path(fd.new_tmp()) / name
        path.write_text(json.dumps(cfg))
        return load_config(path)

    def test_all_examples_are_listed(self):
        self.assertEqual({p.name for p in (ROOT / 'config').glob('*.json')}, set(self.R3) | set(self.R2))

    def test_r3_examples_are_boot_only_with_the_v020_super(self):
        for name, (cand, rb) in self.R3.items():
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
        cfg = self.load('flash-pair-r3-emergency.example.json')
        self.assertEqual(set(cfg['pairs']), {'A2', 'A'})

    def test_r2_examples_are_explicitly_legacy(self):
        for name in self.R2:
            with self.subTest(name=name):
                self.assertEqual(self.load(name)['write_policy'], 'boot+super-legacy')


if __name__ == '__main__':
    unittest.main()
