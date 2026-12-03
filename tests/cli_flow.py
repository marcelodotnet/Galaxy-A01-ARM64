"""End-to-end CLI flow through flash_pair.main() with the simulated device.

Run as a subprocess by test_flash_pair.CliModes under plain python, -O and -OO, so that the argument
parser, every command and every check are exercised with docstrings and asserts stripped.
Prints CLI-FLOW-OK on success; any FlashError propagates as a non-zero exit.
"""
import contextlib
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_device as fd  # noqa: E402
from fake_device import fp  # noqa: E402

fp.EXPECTED_GEOMETRY = fd.GEOMETRY
tmp = fd.new_tmp()
cfg_path, images = fd.make_fixture(tmp)
dev = fd.FakeDevice(images)
cfg = json.loads(cfg_path.read_text())


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = fp.main(['--config', str(cfg_path), *argv], device_factory=lambda adb, serial: dev, lock_root=tmp / 'locks')
    if rc != 0:
        raise SystemExit(f'rc {rc} for {argv}')
    return json.loads(out.getvalue())


def expect_stop(*argv):
    try:
        run(*argv)
    except fp.FlashError as exc:
        return str(exc)
    raise SystemExit(f'expected a stop for {argv}')


if run('status')['state'] != 'intact:A':
    raise SystemExit('initial state')
auth = run('preflight', '--target', 'B')['digest']
if run('deploy', '--target', 'B', '--confirm', auth)['status'] != 'complete':
    raise SystemExit('deploy B')
if dev.writes != [fd.BLOCKS['super'], fd.BLOCKS['boot']] or dev.reboots != 0:
    raise SystemExit('order or reboot during deploy')
expect_stop('reboot', '--target', 'A')
run('reboot', '--target', 'B')
# Interrupted rollback: boot written, super interrupted -> unknown-super, no reboot, recover, reboot.
dev.interrupt_on = fd.BLOCKS['super']
auth = run('preflight', '--target', 'A')['digest']
expect_stop('deploy', '--target', 'A', '--confirm', auth)
if run('status')['state'] != 'unknown-super':
    raise SystemExit('state after interruption')
for t in ('A', 'B'):
    expect_stop('reboot', '--target', t)
auth = run('preflight', '--target', 'A', '--recover')['digest']
run('deploy', '--target', 'A', '--confirm', auth, '--recover')
run('reboot', '--target', 'A')
if dev.reboots != 2:
    raise SystemExit('reboot count')
print('CLI-FLOW-OK optimize=%d' % sys.flags.optimize)
