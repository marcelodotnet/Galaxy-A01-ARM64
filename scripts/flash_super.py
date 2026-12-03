"""Write a verified super image from TWRP over ADB, with preflight, rollback and partial-write recovery.

The tool never formats, reboots or writes any partition other than `super`. All safety checks raise
FlashError explicitly, so they stay active under `python -O` and `-OO`. Device identity, block paths,
image hashes and protected partitions come from a private JSON configuration kept outside Git.

  python3 scripts/flash_super.py --config private.json status
  python3 scripts/flash_super.py --config private.json preflight --target v0.2.0
  python3 scripts/flash_super.py --config private.json deploy --target v0.2.0 --confirm <image sha256>

Rollback is the same operation with the previous image as target (for example `--target v0.1.0`).
If a write was interrupted, the active super matches no known image; `preflight` and `deploy` then
require `--recover-partial` and an unfinished write journal, and accept either known image.

A deploy consumes one preflight report. The report must be intact, recent, made in the same recovery
session and for the same target. Immediately before writing, deploy repeats every preflight
measurement and requires identical results for the device identity, idle state, BCB command, local
image hash, active super, boot, vbmeta, protected partitions, both GPT copies, userdata and metadata.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

PREFLIGHT_MAX_AGE = 1800
BCB_COMMAND_BYTES = 32
PROBE = bytes(range(256)) * 4096 + bytes([0, 13, 10, 26, 255])


class FlashError(Exception):
    """Raised for any condition that must stop the operation."""


def require(condition, message):
    """Explicit check that, unlike assert, cannot be removed by python -O or -OO."""
    if not condition:
        raise FlashError(str(message))


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':')).encode()


def file_sha256(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def load_config(path):
    cfg = json.loads(Path(path).read_text())
    for key in ('identity', 'blocks', 'sizes', 'expected', 'protected', 'gpt', 'images', 'state_dir'):
        require(key in cfg, f'config lacks {key}')
    for name in ('super', 'boot', 'vbmeta', 'userdata', 'metadata'):
        require(name in cfg['blocks'], f'config lacks block {name}')
    for name in ('boot', 'vbmeta'):
        require(re.fullmatch(r'[0-9a-f]{64}', cfg['expected'].get(name, '')), f'config lacks expected {name} hash')
    for key in ('disk', 'primary_sectors', 'backup_start', 'backup_sectors'):
        require(key in cfg['gpt'], f'config lacks gpt {key}')
    require(len(cfg['images']) >= 2, 'config needs the candidate and the rollback image')
    for name, image in cfg['images'].items():
        require(re.fullmatch(r'[0-9a-f]{64}', image.get('sha256', '')), f'image {name} lacks sha256')
        require(isinstance(image.get('lp_sizes'), dict) and image['lp_sizes'], f'image {name} lacks lp_sizes')
    require(len({i['sha256'] for i in cfg['images'].values()}) == len(cfg['images']), 'image hashes must be distinct')
    return cfg


class AdbDevice:
    """TWRP device reached through adb. Every remote failure raises FlashError."""

    def __init__(self, adb, serial):
        self.adb, self.serial = adb, serial

    def _run(self, args, timeout, stdin=None):
        try:
            proc = subprocess.run([self.adb, '-s', self.serial, *args], capture_output=True, timeout=timeout, input=stdin)
        except subprocess.TimeoutExpired:
            raise FlashError(f'adb timed out; assess the device before any retry: {args[:2]}') from None
        require(proc.returncode == 0, f'adb failed ({proc.returncode}): {args[:2]} {proc.stderr[-300:]!r}')
        return proc.stdout

    def sh(self, command, timeout=120):
        return self._run(['shell', command], timeout).decode(errors='replace').strip()

    def state(self):
        return self._run(['get-state'], 30).decode().strip()

    def getprop(self, name):
        return self.sh(f'getprop {name}', 30)

    def uid(self):
        return self.sh('id -u', 30)

    def boot_id(self):
        return self.sh('cat /proc/sys/kernel/random/boot_id', 30)

    def readlink(self, path):
        return self.sh(f'readlink -f {path}', 30)

    def size(self, block):
        return int(self.sh(f'blockdev --getsize64 {block}', 30))

    def sha256(self, block, timeout=900):
        out = self.sh(f'sha256sum {block}', timeout).split()
        require(out and re.fullmatch(r'[0-9a-f]{64}', out[0]), f'unexpected sha256sum output for {block}')
        return out[0]

    def read(self, block, skip_sectors, count_sectors):
        data = self._run(['exec-out', f'dd if={block} bs=512 skip={skip_sectors} count={count_sectors} 2>/dev/null'], 120)
        require(len(data) == count_sectors * 512, f'short read from {block}')
        return data

    def mounted(self, blocks):
        """Return mountinfo lines in any mount namespace that reference the given block devices."""
        numbers = [self.sh(f'cat /sys/class/block/{Path(b).name}/dev', 30) for b in blocks]
        for n in numbers:
            require(re.fullmatch(r'\d+:\d+', n), f'bad device number {n!r}')
        pattern = '|'.join(f' {n} ' for n in numbers)
        proc = subprocess.run([self.adb, '-s', self.serial, 'shell', f"grep -H -E '{pattern}' /proc/[0-9]*/mountinfo"],
                              capture_output=True, text=True, timeout=60)
        require(proc.returncode in (0, 1, 2), 'mountinfo scan failed')
        return [line for line in proc.stdout.splitlines() if line.strip()]

    def holders(self, block):
        return self.sh(f'ls -A /sys/class/block/{Path(block).name}/holders', 30)

    def dm_devices(self):
        names = {}
        for path in self.sh('ls -d /sys/block/dm-* 2>/dev/null || true', 30).split():
            names[path.rsplit('/', 1)[1]] = (self.sh(f'cat {path}/dm/name', 30), self.sh(f'ls -A {path}/holders', 30))
        return names

    def open_fds_to(self, paths):
        proc = subprocess.run([self.adb, '-s', self.serial, 'shell', 'ls -l /proc/[0-9]*/fd/* 2>/dev/null'],
                              capture_output=True, text=True, timeout=60)
        return [l for l in proc.stdout.splitlines() if ' -> ' in l and l.split(' -> ', 1)[1] in paths]

    def lpdump(self, block, slot):
        return self.sh(f'lpdump --slot={slot} {block}', 60)

    def stream(self, local, command, expected_bytes, timeout):
        """Pipe a local file into a remote command; return remote stdout and stderr after a zero exit status."""
        tag = '/tmp/a01-flash-' + hashlib.sha256(f'{command}{time.time()}'.encode()).hexdigest()[:12]
        self.sh(f'test ! -e {tag}.status', 30)
        remote = f'{command} >{tag}.out 2>{tag}.err; r=$?; echo "$r" >{tag}.status; exit "$r"'
        sent, errors = 0, []
        with open(local, 'rb') as src:
            proc = subprocess.Popen([self.adb, '-s', self.serial, 'exec-in', remote], stdin=subprocess.PIPE,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            def feed():
                nonlocal sent
                try:
                    while chunk := src.read(1 << 20):
                        sent += proc.stdin.write(chunk)
                    proc.stdin.flush()
                except OSError as exc:
                    errors.append(type(exc).__name__)

            writer = threading.Thread(target=feed, daemon=True)
            writer.start()
            try:
                writer.join(timeout=timeout)
                require(not writer.is_alive() and not errors and sent == expected_bytes,
                        f'incomplete stream ({sent} of {expected_bytes} bytes); treat the target as partially written')
                status = self.sh(f'i=0; while [ ! -s {tag}.status ] && [ "$i" -lt 120 ]; do sleep 1; i=$((i+1)); done; cat {tag}.status', 150)
                proc.stdin.close()
                proc.wait(timeout=30)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=10)
        require(status == '0', f'remote command failed with status {status!r}')
        return self.sh(f'cat {tag}.out', 30), self.sh(f'cat {tag}.err', 30)

    def probe(self, local):
        size = Path(local).stat().st_size
        out, _ = self.stream(local, f'dd bs=1048576 iflag=count_bytes count={size} | sha256sum', size, 60)
        return out.split()[0] if out.split() else ''

    def write_super(self, local, block, size):
        _, err = self.stream(local, f'dd of={block} bs=1048576 iflag=count_bytes count={size} conv=fsync', size, 1200)
        require(re.search(rf'(?m)^{size} bytes\b', err), 'dd did not report the exact byte count')


class Flasher:
    def __init__(self, cfg, device, clock=time.time):
        self.cfg, self.dev, self.clock = cfg, device, clock
        self.state_dir = Path(cfg['state_dir'])
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.journal_path = self.state_dir / 'write-journal.json'

    # --- measurements -------------------------------------------------------------------
    def identity(self):
        require(self.dev.state() == 'recovery', 'device is not in recovery')
        require(self.dev.uid() == '0', 'recovery shell is not root')
        for prop, value in self.cfg['identity'].items():
            require(self.dev.getprop(prop) == value, f'{prop} differs from {value}')
        for name, block in self.cfg['blocks'].items():
            require(self.dev.readlink(f'/dev/block/bootdevice/by-name/{name}') == self.dev.readlink(block),
                    f'by-name/{name} does not resolve to {block}')
            if name in self.cfg['sizes']:
                require(self.dev.size(block) == self.cfg['sizes'][name], f'{name} size differs from configuration')

    def idle(self):
        blocks = self.cfg['blocks']
        data = [blocks['userdata'], blocks['metadata']]
        require(not self.dev.mounted(data), 'userdata or metadata is mounted; unmount them in TWRP first')
        for block in data:
            require(not self.dev.holders(block), f'{block} has holders')
        require(not self.dev.holders(blocks['super']), 'super has holders')
        dms = self.dev.dm_devices()
        for name, (label, holders) in dms.items():
            require(not holders, f'{name} ({label}) has holders')
        require(not self.dev.mounted([blocks['super'], *(f'/dev/block/{d}' for d in dms)]), 'a logical partition is mounted')
        busy = {blocks['super'], '/dev/block/bootdevice/by-name/super', *(f'/dev/block/{d}' for d in dms),
                *(f'/dev/block/mapper/{label}' for label, _ in dms.values())}
        require(not self.dev.open_fds_to(busy), 'a process holds super or a logical partition open')

    def snapshot(self):
        self.identity()
        self.idle()
        blocks, gpt = self.cfg['blocks'], self.cfg['gpt']
        snap = {
            'boot_id': self.dev.boot_id(),
            'bcb_command': self.dev.read('/dev/block/bootdevice/by-name/misc', 0, 4)[:BCB_COMMAND_BYTES].hex(),
            'super': self.dev.sha256(blocks['super']),
            'boot': self.dev.sha256(blocks['boot']),
            'vbmeta': self.dev.sha256(blocks['vbmeta']),
            'protected': {n: self.dev.sha256(f'/dev/block/bootdevice/by-name/{n}') for n in self.cfg['protected']},
            'gpt_primary': hashlib.sha256(self.dev.read(gpt['disk'], 0, gpt['primary_sectors'])).hexdigest(),
            'gpt_backup': hashlib.sha256(self.dev.read(gpt['disk'], gpt['backup_start'], gpt['backup_sectors'])).hexdigest(),
            'userdata': self.dev.sha256(blocks['userdata'], 2400),
            'metadata': self.dev.sha256(blocks['metadata']),
        }
        require(snap['bcb_command'] == '00' * BCB_COMMAND_BYTES, 'BCB holds a pending command; clear it in TWRP first')
        require(snap['boot'] == self.cfg['expected']['boot'], 'boot differs from the expected image')
        require(snap['vbmeta'] == self.cfg['expected']['vbmeta'], 'vbmeta differs from the expected image')
        return snap

    def classify(self, super_sha):
        return next((name for name, image in self.cfg['images'].items() if image['sha256'] == super_sha), None)

    def journal(self):
        return json.loads(self.journal_path.read_text()) if self.journal_path.exists() else None

    def check_target(self, target, recover_partial, active_sha):
        require(target in self.cfg['images'], f'unknown target {target}')
        image = self.cfg['images'][target]
        require(Path(image['path']).stat().st_size == self.cfg['sizes']['super'], 'target image size differs from super')
        require(file_sha256(image['path']) == image['sha256'], 'local target image hash differs from configuration')
        active = self.classify(active_sha)
        if active is None:
            journal = self.journal()
            require(recover_partial, 'active super matches no known image; use --recover-partial after an interrupted write')
            require(journal is not None and journal.get('status') == 'writing',
                    'active super matches no known image and no unfinished write is journaled')
        else:
            require(not recover_partial, '--recover-partial is only for a super that matches no known image')
            require(active != target, f'target {target} is already active')
        return active

    # --- operations -------------------------------------------------------------------------
    def preflight(self, target, recover_partial=False):
        snap = self.snapshot()
        active = self.check_target(target, recover_partial, snap['super'])
        body = {'version': 1, 'created': self.clock(), 'target': target, 'target_sha256': self.cfg['images'][target]['sha256'],
                'active': active, 'recover_partial': recover_partial, 'snapshot': snap}
        report = dict(body, digest=hashlib.sha256(canonical(body)).hexdigest())
        (self.state_dir / 'preflight.json').write_text(json.dumps(report, indent=2) + '\n')
        return report

    def load_preflight(self, target, confirm, recover_partial):
        path = self.state_dir / 'preflight.json'
        require(path.exists(), 'no unused preflight report; run preflight first')
        report = json.loads(path.read_text())
        body = {k: v for k, v in report.items() if k != 'digest'}
        require(report.get('digest') == hashlib.sha256(canonical(body)).hexdigest(), 'preflight report was modified')
        require(report.get('version') == 1, 'unknown preflight version')
        require(report.get('target') == target, 'preflight was made for another target')
        require(report.get('recover_partial') == recover_partial, 'preflight was made with a different recovery mode')
        require(target in self.cfg['images'], f'unknown target {target}')
        image_sha = self.cfg['images'][target]['sha256']
        require(confirm == image_sha == report.get('target_sha256'), 'confirmation hash differs from the target image')
        age = self.clock() - report['created']
        require(0 <= age <= PREFLIGHT_MAX_AGE, f'preflight is {int(age)} s old; run it again')
        return path, report

    def deploy(self, target, confirm, recover_partial=False):
        path, report = self.load_preflight(target, confirm, recover_partial)
        now = self.snapshot()
        require(now['boot_id'] == report['snapshot']['boot_id'], 'recovery restarted since preflight')
        for key, value in report['snapshot'].items():
            require(now[key] == value, f'{key} changed since preflight')
        self.check_target(target, recover_partial, now['super'])
        probe = self.state_dir / 'transport-probe.bin'
        probe.write_bytes(PROBE)
        require(self.dev.probe(probe) == hashlib.sha256(PROBE).hexdigest(), 'transport probe hash differs')
        path.replace(self.state_dir / f'preflight-used-{int(self.clock())}.json')
        image = self.cfg['images'][target]
        self.journal_path.write_text(json.dumps({'status': 'writing', 'target': target, 'target_sha256': image['sha256'],
                                                 'previous_super_sha256': now['super'], 'started': self.clock()}, indent=2) + '\n')
        self.dev.write_super(image['path'], self.cfg['blocks']['super'], self.cfg['sizes']['super'])
        require(self.dev.sha256(self.cfg['blocks']['super']) == image['sha256'], 'super readback differs from the target image')
        for slot in (0, 1):
            text = self.dev.lpdump(self.cfg['blocks']['super'], slot)
            for name, size in image['lp_sizes'].items():
                require(re.search(rf'super: \d+ \.\. \d+: {name} \({size // 512} sectors\)', text),
                        f'slot {slot} lacks {name} with {size} bytes')
        after = self.snapshot()
        for key in ('boot_id', 'bcb_command', 'boot', 'vbmeta', 'protected', 'gpt_primary', 'gpt_backup', 'userdata', 'metadata'):
            require(after[key] == now[key], f'{key} changed during the write')
        result = {'status': 'complete', 'target': target, 'target_sha256': image['sha256'],
                  'previous_super_sha256': now['super'], 'finished': self.clock()}
        self.journal_path.write_text(json.dumps(result, indent=2) + '\n')
        return result

    def status(self):
        self.identity()
        active = self.classify(self.dev.sha256(self.cfg['blocks']['super']))
        return {'active': active or 'unknown', 'journal': self.journal()}


def main(argv=None):
    ap = argparse.ArgumentParser(description='Write a verified super image from TWRP over ADB.')
    ap.add_argument('--config', required=True)
    sub = ap.add_subparsers(dest='command', required=True)
    sub.add_parser('status')
    for name in ('preflight', 'deploy'):
        p = sub.add_parser(name)
        p.add_argument('--target', required=True)
        p.add_argument('--recover-partial', action='store_true')
        if name == 'deploy':
            p.add_argument('--confirm', required=True)
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    require(cfg.get('adb') and cfg.get('serial'), 'config lacks adb or serial')
    flasher = Flasher(cfg, AdbDevice(cfg['adb'], cfg['serial']))
    if args.command == 'status':
        result = flasher.status()
    elif args.command == 'preflight':
        result = flasher.preflight(args.target, args.recover_partial)
    else:
        result = flasher.deploy(args.target, args.confirm, args.recover_partial)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    try:
        main()
    except FlashError as exc:
        sys.exit(f'STOP: {exc}')
