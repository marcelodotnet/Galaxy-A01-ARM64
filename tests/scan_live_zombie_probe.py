#!/usr/bin/env python3
"""Run the installer's real mount scan (mount_scan_script + parser + classifier) against real kernel
processes, with real shells and tools, reading /proc only.

Usage (WSL): python3 -B scan_live_zombie_probe.py <repository> [tools-offline dir]
Creates only processes of its own: a plain zombie child, a zombie thread-group leader with a live
thread, a live sleeper, and a pid that no longer exists. The scan reads them through a directory of
symlinks to /proc/<pid>, so unrelated host processes do not enter the result. Toolsets: dash and bash
with GNU coreutils, and - when the offline Ubuntu packages are extracted - mksh 59c and dash with
toybox 0.8.9 as cat/ls/printf. Run as root, it also scans the same (root-owned) zombie as an
unprivileged user (setpriv), where /proc/<pid>/ns/mnt and root answer EACCES instead of ENOENT: an
access failure, which must block, not count as absence.

Revision 3: the scan needs one complete view (the self-parented "/" entry) per mount namespace, and no
process of an ordinary Linux host sees its namespace root, so every real view here is restricted. Each
case therefore also lists a synthetic process 1 that carries the complete view of the host namespace
(as TWRP's init would on the device); the real processes are judged as the kernel shows them. The
case 'without the synthetic init' shows that a real restricted view alone blocks.
"""
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(sys.argv[1])
TOOLS = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(str(Path.home() / 'Galaxy-A01' / 'tools-offline'))
sys.path.insert(0, str(ROOT / 'scripts'))
import flash_pair as fp  # noqa: E402


def state(pid):
    try:
        return fp.parse_proc_stat(Path(f'/proc/{pid}/stat').read_text())['state']
    except OSError:
        return None


def wait_state(pid, want, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if state(pid) == want:
            return True
        time.sleep(0.05)
    return False


class LocalShell(fp.AdbDevice):
    def __init__(self, env, proc, prefix=()):
        super().__init__('adb', 'SER123')
        self.env, self.proc_root, self.prefix = env, str(proc), list(prefix)

    def sh(self, command, timeout=120):
        _, shell, path = self.env
        r = subprocess.run([*self.prefix, shell, '-c', command], capture_output=True, timeout=60,
                           env={'PATH': path, 'LC_ALL': 'C'})
        if r.returncode:
            raise fp.FlashError(f'shell failed {r.returncode}: {r.stderr[-200:]!r}')
        return r.stdout.decode(errors='replace').strip()

    def exec_out(self, script, timeout=120):
        """As `adb exec-out`: raw bytes, stderr merged, no exit status."""
        _, shell, path = self.env
        return subprocess.run([*self.prefix, shell, '-c', script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=60, env={'PATH': path, 'LC_ALL': 'C'}).stdout


def environments():
    envs = [('dash+gnu', shutil.which('dash'), '/usr/bin:/bin'), ('bash+gnu', shutil.which('bash'), '/usr/bin:/bin')]
    mksh, toy = TOOLS / 'root' / 'bin' / 'mksh', TOOLS / 'toybin'
    if mksh.exists() and (toy / 'cat').exists():
        envs += [('mksh+toybox', str(mksh), f'{toy}:/usr/bin:/bin'), ('dash+toybox', shutil.which('dash'), f'{toy}:/usr/bin:/bin')]
    return envs


def synthetic_init(proc):
    """Process 1 with the complete view of the host's mount namespace (a synthetic /proc entry)."""
    one = proc / '1'
    (one / 'task' / '1').mkdir(parents=True)
    (one / 'ns').mkdir()
    os.symlink(os.readlink('/proc/self/ns/mnt'), one / 'ns' / 'mnt')
    (one / 'mountinfo').write_bytes(b'1 1 0:2 / / rw - rootfs rootfs rw\n100 1 179:999 / / rw - ext4 /dev/block/x rw\n')
    for d, _, files in os.walk(proc / '1'):
        os.chmod(d, 0o755)
        for f in files:
            if not os.path.islink(os.path.join(d, f)):
                os.chmod(os.path.join(d, f), 0o644)


def scan(env, pids, prefix=(), init=True):
    tmp = Path(tempfile.mkdtemp(prefix='a01-live-proc-'))
    tmp.chmod(0o755)
    if init:
        synthetic_init(tmp)
    for pid in pids:
        os.symlink(f'/proc/{pid}', tmp / str(pid))
    dev = LocalShell(env, tmp, prefix)
    dev.scan_work_root = str(Path(tempfile.gettempdir()))
    try:
        devs = dev.mount_devnos()
        return 'PASS', f'{len(devs)} mount device numbers', dev.exited_tasks
    except fp.FlashError as exc:
        return 'BLOCK', str(exc).replace(str(tmp), '<proc>'), dev.exited_tasks
    finally:
        shutil.rmtree(tmp)


def raw(cmd, prefix=(), path='/usr/bin:/bin'):
    r = subprocess.run([*prefix, 'sh', '-c', cmd], capture_output=True, env={'PATH': path, 'LC_ALL': 'C'})
    return r.returncode, (r.stdout + r.stderr).decode(errors='replace').strip()


uid = os.getuid()
user = ['setpriv', '--reuid=1000', '--regid=1000', '--clear-groups'] if uid == 0 and shutil.which('setpriv') else None
print(f'kernel {platform.release()} (WSL2); running as uid {uid}; the device runs 4.9 (same EINVAL/ENOENT/EACCES paths)')
print('environments:', ', '.join(e[0] for e in environments()))
live = subprocess.Popen(['sleep', '60'])
zombie = subprocess.Popen(['sh', '-c', 'exit 0'])  # never waited: stays a zombie child of this process
leader = subprocess.Popen([sys.executable, '-c',
                           'import ctypes, threading, time\n'
                           'threading.Thread(target=time.sleep, args=(60,)).start()\n'
                           'ctypes.CDLL(None).pthread_exit(None)\n'])
gone = subprocess.Popen(['true'])
gone.wait()
try:
    assert wait_state(zombie.pid, 'Z'), 'zombie not formed'
    assert wait_state(leader.pid, 'Z'), 'zombie leader not formed'
    lt = Path(f'/proc/{leader.pid}/status').read_text()
    print('leader status:', [ln for ln in lt.splitlines() if ln.startswith(('State', 'Threads'))],
          'tasks', sorted(os.listdir(f'/proc/{leader.pid}/task')))
    toy = f"{TOOLS / 'toybin'}:/usr/bin:/bin"
    print('raw probe results (status, message) - absence vs access failure:')
    for who, prefix in (('owner', ()),) + ((('uid 1000', user),) if user else ()):
        for name, pid in (('zombie', zombie.pid), ('live sleeper', live.pid)):
            for probe in ('mountinfo', 'ns/mnt', 'root', 'fd'):
                tool = 'ls -1A' if probe == 'fd' else 'cat'
                for tname, path in (('gnu', '/usr/bin:/bin'), ('toybox', toy)):
                    rc, out = raw(f'{tool} /proc/{pid}/{probe} 2>&1 >/dev/null', prefix, path)
                    print(f'    [{who}] {name} {tool.split()[0]} {probe} ({tname}): {rc} {out.replace(str(pid), "<pid>")!r}')
    cases = {
        'live sleeper (readable)': [live.pid],
        'plain zombie': [live.pid, zombie.pid],
        'zombie leader with a live thread': [live.pid, leader.pid],
        'pid gone before the scan': [live.pid, gone.pid],
    }
    print('every case below also lists the synthetic process 1 (complete view of the host namespace),'
          ' except the last one per environment')
    for env in environments():
        for name, pids in cases.items():
            verdict, detail, tasks = scan(env, pids)
            print(f'[{env[0]}] {name}: {verdict} {detail}')
            for t in tasks:
                print(f'    exited_task {t["class"]} {t["evidence"]}')
        verdict, detail, _ = scan(env, [live.pid], init=False)
        print(f'[{env[0]}] live sleeper without the synthetic init (real restricted view only): {verdict} {detail}')
        if user:
            verdict, detail, tasks = scan(env, [live.pid, zombie.pid], user)
            print(f'[{env[0]} as uid 1000] root-owned plain zombie: {verdict} {detail}')
            for t in tasks:
                print(f'    exited_task {t["class"]} {t["evidence"]}')
finally:
    for p in (live, leader):
        p.kill()
        p.wait()
    zombie.wait()
