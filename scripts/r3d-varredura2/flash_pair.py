"""Pair installer for the v0.3.0 DS Full kernel, run against TWRP over ADB.

Revision 3c (after the Codex directed verification of r3b):

* Explicit write policy in the config (config_schema 3). `boot-only` (every r3 config) lets the
  tool write boot and nothing else: it is enforced by load_config, plan, preflight, deploy (right
  before every write, again in the device layer), recover, reconcile and reboot. If super differs
  from known_super_sha256 the tool stops; it never writes or restores super under this policy.
  `boot+super-legacy` exists only for configs written for the r2 pairs.
* Journal schema 3 binds the canonical config digest and the write policy; a legacy or incomplete
  journal, or one written under another config, stops the tool (no migration).
* The deploy confirmation is the preflight report digest, which covers the config digest, the
  policy, the allowed partitions, the identity and the pair digest.
* Transport: `set -o pipefail; head -c SIZE | tee BLOCK | sha256sum` (no dd), so short reads
  cannot end the copy early; the remote hash of the bytes consumed must equal the hash sent, then
  sync + blockdev --flushbufs, drop_caches, and a full readback. `transport-proof` runs the same
  pipeline into /dev/null and writes nothing.

Revision 2 summary follows.

Derived from the v0.2.0 scripts/flash_super.py. Revision 2 (after the Codex NO-GO of 2026-12-02):

* Mutual exclusion per device, at two levels, held from preflight until the pair is complete:
  - a host lock (OS file lock, non-blocking) keyed by the ADB serial in a fixed per-user directory,
    independent of the config's state_dir, held for the whole of every command;
  - a device lock in TWRP's tmpfs (`mkdir /tmp/a01-flash.lock`, atomic), created by preflight with
    the reservation id and released only when the transaction is complete or reconciled. A second
    host, user or state_dir finds it and stops. A TWRP restart clears it (and changes boot_id).
* Single-use preflight reservation: deploy first claims preflight.json by an atomic rename, before
  any check, so a reservation can never be used twice, even if a later check fails.
* Durable journal: every record is written to a unique temporary file, fsync'd, renamed with a
  write-through rename and the directory is synced (POSIX) before the next device operation. A
  persistence failure stops the run. The intent to write a partition is durable before the first
  byte is sent. Each transaction has an id, the device identity and the ORIGINAL preservation
  reference (vbmeta, protected partitions, GPT, BCB, userdata, metadata); every resumption compares
  against that reference, never against a fresh reading.
* Reconciliation without writing: `reconcile` finishes a journal whose pair already reads back
  intact (e.g. stopped after the last readback), after re-measuring both partitions, both LP slots
  and the preservation reference.
* Strict occupancy checks: mounts (every mount namespace), holders, dm mappings (with their
  underlying devices) and open descriptors are compared by device number; every remote listing
  must end with a sentinel and any unreadable entry of a live process stops the run. A process
  whose mountinfo cannot be read is skipped only when it vanished during the scan or is proven to
  have exited without a mount namespace (classify_unreadable_task); those are listed in the
  preflight report. Any inconclusive evidence stops the run.
* Strict parameters: serial, block paths, partition names and sizes are validated against the
  allowed geometry; both pairs are validated locally and must declare super->boot (candidate) and
  boot->super (rollback).
* Streaming: the image is opened once, hashed through that descriptor, and the same descriptor is
  streamed; the bytes sent are hashed again. The local adb process, the remote command and dd's
  byte count must all succeed, the block is re-identified right before writing, and the full
  readback must equal the image hash.
* The only reboot path is `reboot`: both partitions must read back as the same known pair, the
  journal must be complete for that pair (or absent with the pair intact), the device lock must be
  free, BCB clear, both LP slots consistent. It uses the previously validated
  `setprop sys.powerctl reboot,userrequested`. The tool never writes misc/BCB/param.

  python3 flash_pair.py --config private.json status
  python3 flash_pair.py --config private.json preflight --target B [--recover]
  python3 flash_pair.py --config private.json deploy --target B --confirm <preflight digest> [--recover]
  python3 flash_pair.py --config private.json reconcile --target B [--acknowledge-changed userdata,metadata]
  python3 flash_pair.py --config private.json reboot --target B
  python3 flash_pair.py --config private.json transport-proof --target B

Every write needs a separate, explicit human approval. Nothing here runs automatically.
"""
import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

# Kept as a constant: under python -OO every docstring is None.
DESCRIPTION = ('Pair installer for the v0.3.0 DS Full kernel (TWRP over ADB); the config write_policy '
               'boot-only writes only boot.')
VERSION = 3              # preflight report schema
CONFIG_SCHEMA = 3
JOURNAL_SCHEMA = 3
# Partitions each policy may open for writing. boot-only is the v0.3.0 r3 policy: super is only
# ever read and compared with the known installed image.
WRITE_POLICIES = {'boot-only': ('boot',), 'boot+super-legacy': ('super', 'boot')}
PREFLIGHT_MAX_AGE = 1800
BCB_COMMAND_BYTES = 32
PROBE = bytes(range(256)) * 4096 + bytes([0, 13, 10, 26, 255])
PARTS = ('boot', 'super')
REBOOT_COMMAND = 'setprop sys.powerctl reboot,userrequested'
WRITE_TIMEOUT = {'boot': 300, 'super': 1800}
SENTINEL = 'A01-END-OK'
DEVICE_LOCK = '/tmp/a01-flash.lock'
LOCK_ROOT = Path.home() / '.a01-flash-locks'
# SM-A015M (a01q) geometry from the Codex review (by-name map) and v0.2.0/v0.3.0 images: block, bytes.
EXPECTED_GEOMETRY = {'boot': ('/dev/block/mmcblk0p62', 67108864), 'super': ('/dev/block/mmcblk0p72', 3949985792)}
ACKNOWLEDGEABLE = ('userdata', 'metadata')
REFERENCE_KEYS = ('bcb_command', 'vbmeta', 'protected', 'gpt_primary', 'gpt_backup', 'userdata', 'metadata')
UNFINISHED = ('started', 'writing', 'written', 'step-done')
RE_SHA = re.compile(r'[0-9a-f]{64}')
RE_BLOCK = re.compile(r'/dev/block/[A-Za-z0-9_][A-Za-z0-9_./-]*')
RE_NAME = re.compile(r'[a-z0-9_]{1,32}')
RE_SERIAL = re.compile(r'[A-Za-z0-9._:-]{1,64}')
RE_PROP = re.compile(r'[a-z0-9_.]{1,64}')
RE_TXN = re.compile(r'[0-9a-f]{32}')
RE_PROC_ROOT = re.compile(r'/[A-Za-z0-9_./-]*')
# Evidence the mount scan collects for a process whose mountinfo could not be read (in this order).
EXITED_PROBE_KEYS = ('read1', 'exist1', 'err', 'stat1', 'status', 'task', 'mnt', 'root', 'fd', 'stat2', 'end')
ENOENT_TEXT = 'No such file or directory'
EINVAL_TEXT = 'Invalid argument'
PROBE_JOIN = '\x1f'  # the scan joins the lines of a multi-line probe output with ASCII US


class FlashError(Exception):
    """Raised for any condition that must stop the operation."""


def require(condition, message):
    """Explicit check that, unlike assert, cannot be removed by python -O or -OO."""
    if not condition:
        raise FlashError(str(message))


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':')).encode()


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as stream:
        while chunk := stream.read(1 << 22):
            h.update(chunk)
    return h.hexdigest()


def pair_digest(pair):
    return hashlib.sha256(f"{pair['boot']['sha256']}:{pair['super']['sha256']}".encode()).hexdigest()


# --- durable files on the host ------------------------------------------------------------------
def fsync_dir(directory):
    if os.name == 'nt':
        return  # Windows has no directory fsync; the rename uses MOVEFILE_WRITE_THROUGH instead.
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace_durable(src, dst):
    if os.name == 'nt':
        import ctypes
        flags = 0x1 | 0x8  # MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH
        if not ctypes.windll.kernel32.MoveFileExW(str(src), str(dst), flags):
            raise OSError(ctypes.GetLastError(), 'MoveFileExW failed')
    else:
        os.replace(src, dst)
    fsync_dir(Path(dst).parent)


def write_durable(path, data):
    """Unique temp file -> fsync -> write-through rename -> directory sync. Any failure stops."""
    path = Path(path)
    tmp = path.with_name(f'.{path.name}.{os.getpid()}.{secrets.token_hex(6)}.tmp')
    try:
        with open(tmp, 'xb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        replace_durable(tmp, path)
    except OSError as exc:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise FlashError(f'could not persist {path.name} durably ({exc}); nothing further was done') from None


def claim_durable(src, dst):
    """Atomic single-use claim: only one caller can rename src away."""
    require(not Path(dst).exists(), f'{Path(dst).name} already exists')
    try:
        os.rename(src, dst)
    except FileNotFoundError:
        raise FlashError('no unused preflight reservation; run preflight first') from None
    except OSError as exc:
        raise FlashError(f'could not claim the preflight reservation ({exc})') from None
    try:
        fsync_dir(Path(dst).parent)
    except OSError as exc:
        raise FlashError(f'could not persist the preflight claim ({exc})') from None


class HostLock:
    """Non-blocking exclusive OS lock, one file per ADB serial, independent of state_dir."""

    def __init__(self, serial, root=None):
        require(RE_SERIAL.fullmatch(serial or ''), 'invalid adb serial')
        self.root = Path(root or LOCK_ROOT)
        self.path = self.root / f'{serial}.lock'
        self.fh = None

    def __enter__(self):
        self.root.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.path, 'a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.fh.close()
            self.fh = None
            raise FlashError('another installer process holds this device; stop and investigate') from None
        return self

    def __exit__(self, *exc):
        if self.fh is not None:
            try:
                if os.name == 'nt':
                    import msvcrt
                    self.fh.seek(0)
                    msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
            finally:
                self.fh.close()
                self.fh = None
        return False


# --- configuration --------------------------------------------------------------------------------
def load_config(path):
    cfg = json.loads(Path(path).read_text())
    for key in ('identity', 'blocks', 'sizes', 'protected', 'gpt', 'pairs', 'state_dir', 'expected_vbmeta',
                'candidate', 'rollback'):
        require(key in cfg, f'config lacks {key}')
    require(isinstance(cfg['identity'], dict) and cfg['identity'], 'identity must be a non-empty object')
    for prop, value in cfg['identity'].items():
        require(RE_PROP.fullmatch(prop) and re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', str(value)), f'bad identity {prop}')
    for name in ('super', 'boot', 'vbmeta', 'userdata', 'metadata'):
        require(name in cfg['blocks'], f'config lacks block {name}')
    for name, block in cfg['blocks'].items():
        require(RE_NAME.fullmatch(name) and RE_BLOCK.fullmatch(block), f'bad block entry {name}')
    require(len(set(cfg['blocks'].values())) == len(cfg['blocks']), 'two names map to the same block')
    for name in PARTS:
        want_block, want_size = EXPECTED_GEOMETRY[name]
        require(cfg['blocks'][name] == want_block, f'{name} must be {want_block}')
        require(cfg['sizes'].get(name) == want_size, f'{name} size must be {want_size}')
    require(set(cfg['sizes']) == set(PARTS), 'sizes may only list boot and super')
    require(isinstance(cfg['protected'], list) and cfg['protected'], 'protected must be a non-empty list')
    for name in cfg['protected']:
        require(RE_NAME.fullmatch(name) and name not in PARTS and name != 'misc', f'bad protected partition {name}')
    require(RE_SHA.fullmatch(cfg['expected_vbmeta']), 'expected_vbmeta is not a sha256')
    gpt = cfg['gpt']
    require(RE_BLOCK.fullmatch(gpt.get('disk', '')), 'bad gpt disk')
    for key in ('primary_sectors', 'backup_start', 'backup_sectors'):
        require(isinstance(gpt.get(key), int) and gpt[key] > 0, f'bad gpt {key}')
    require(cfg['candidate'] in cfg['pairs'] and cfg['rollback'] in cfg['pairs'] and cfg['candidate'] != cfg['rollback'],
            'candidate and rollback must name two different pairs')
    require(set(cfg['pairs']) == {cfg['candidate'], cfg['rollback']}, 'config must hold exactly the candidate and rollback pairs')
    # r3c: the write policy is explicit and part of the authorization. boot-only is the r3 policy;
    # boot+super-legacy exists only for configurations written for the earlier versions.
    require(cfg.get('config_schema') == CONFIG_SCHEMA, f'config_schema must be {CONFIG_SCHEMA}')
    require(cfg.get('write_policy') in WRITE_POLICIES, f'write_policy must be one of {sorted(WRITE_POLICIES)}')
    if cfg['write_policy'] == 'boot+super-legacy':
        require(cfg['pairs'][cfg['candidate']].get('order') == ['super', 'boot'], 'candidate pair must be written super -> boot')
        require(cfg['pairs'][cfg['rollback']].get('order') == ['boot', 'super'], 'rollback pair must be written boot -> super')
    else:
        supers = {p.get('super', {}).get('sha256') for p in cfg['pairs'].values()}
        require(len(supers) == 1, 'boot-only: every pair must declare the same (installed) super')
        require(cfg.get('known_super_sha256') == next(iter(supers)),
                'boot-only: known_super_sha256 must equal the super declared by the pairs')
        for name, pair in cfg['pairs'].items():
            require(pair.get('order') in (['boot'], ['super', 'boot'], ['boot', 'super']), f'pair {name} bad order')
    seen = {p: set() for p in PARTS}
    for name, pair in cfg['pairs'].items():
        require(RE_NAME.fullmatch(name.lower()), f'bad pair name {name}')
        for part in PARTS:
            img = pair.get(part, {})
            require(RE_SHA.fullmatch(img.get('sha256', '')), f'pair {name} {part} lacks sha256')
            require(img.get('path'), f'pair {name} {part} lacks path')
            seen[part].add(img['sha256'])
        lp = pair['super'].get('lp_sizes')
        require(isinstance(lp, dict) and lp, f'pair {name} lacks lp_sizes')
        for lname, size in lp.items():
            require(RE_NAME.fullmatch(lname) and isinstance(size, int) and size > 0 and size % 512 == 0,
                    f'pair {name} bad lp entry {lname}')
    # r3: pairs may share one image (e.g. the kABI kernel uses the stock super), but never both.
    pa, pb = (cfg['pairs'][cfg['candidate']], cfg['pairs'][cfg['rollback']])
    require(any(pa[p]['sha256'] != pb[p]['sha256'] for p in PARTS), 'candidate and rollback are the same pair')
    for p in PARTS:
        if p == 'super' and pa[p]['sha256'] == pb[p]['sha256']:
            require(pa['super']['lp_sizes'] == pb['super']['lp_sizes'], 'shared super with different lp_sizes')
    if cfg['write_policy'] == 'boot-only':
        require(pa['boot']['sha256'] != pb['boot']['sha256'], 'boot-only pairs must differ in boot')
    if 'serial' in cfg:
        require(RE_SERIAL.fullmatch(str(cfg['serial'])), 'invalid adb serial')
    return cfg


def allowed_parts(cfg):
    return WRITE_POLICIES[cfg['write_policy']]


def config_digest(cfg):
    """Canonical digest of every configuration value that matters for the safety of a write."""
    sec = {k: cfg.get(k) for k in ('config_schema', 'write_policy', 'known_super_sha256', 'identity', 'blocks',
                                    'sizes', 'protected', 'gpt', 'expected_vbmeta', 'candidate', 'rollback', 'serial')}
    sec['pairs'] = {n: {'order': p['order'], 'boot': p['boot']['sha256'], 'super': p['super']['sha256'],
                        'lp_sizes': p['super']['lp_sizes']} for n, p in sorted(cfg['pairs'].items())}
    sec['allowed_parts'] = list(allowed_parts(cfg))
    return hashlib.sha256(canonical(sec)).hexdigest()


# --- mount scan: processes whose mountinfo cannot be read -------------------------------------------
# The listing is POSIX sh using only cat, ls and printf (toybox applets in TWRP). No pipeline, glob,
# grep, tr or head: each command's output is captured into a variable and its exit status is taken
# from that same assignment before anything else runs, then both are printed. Nothing is inferred
# from a command's output when its status is not the expected one.
_MOUNT_SCAN = (
    "set -f; LC_ALL=C; export LC_ALL; R='@ROOT@'; "
    "NL=$(printf '\\nx'); NL=${NL%x}; US=$(printf '\\037'); IFS=$NL; "
    # e PID KEY RC VALUE: one line per probe; a value spanning lines is replaced by '!' (rejected).
    "e() { case $4 in *\"$NL\"*) printf 'A01-X %s %s %s !\\n' \"$1\" \"$2\" \"$3\";; "
    "*) printf 'A01-X %s %s %s =%s\\n' \"$1\" \"$2\" \"$3\" \"$4\";; esac; }; "
    # j TEXT: J = TEXT with its lines joined by US (for listings and /proc/<pid>/status).
    "j() { J=; S=$1; while :; do case $S in *\"$NL\"*) A=${S%%\"$NL\"*}; J=$J$A$US; S=${S#*\"$NL\"};; "
    "*) J=$J$S; return 0;; esac; done; }; "
    "L=$(ls -1A \"$R/\" 2>/dev/null); r=$?; printf 'A01-S list %s\\n' \"$r\"; "
    "P=; for n in $L; do case $n in *[!0-9]*) ;; *) P=\"$P $n\";; esac; done; printf 'A01-S pids%s\\n' \"$P\"; "
    "for n in $L; do case $n in *[!0-9]*) continue;; esac; p=$R/$n; f=$p/mountinfo; "
    "m=$(cat \"$f\" 2>/dev/null); r=$?; "
    "if [ \"$r\" -eq 0 ]; then printf '%s\\n' \"$m\"; printf 'A01-S ok %s\\n' \"$n\"; continue; fi; "
    "e \"$n\" read1 \"$r\" \"${#m}\"; "
    "x=$(ls -1d \"$p/\" 2>&1 >/dev/null); r=$?; e \"$n\" exist1 \"$r\" \"$x\"; "
    "x=$(cat \"$f\" 2>&1 >/dev/null); r=$?; e \"$n\" err \"$r\" \"$x\"; "
    "x=$(cat \"$p/stat\" 2>/dev/null); r=$?; e \"$n\" stat1 \"$r\" \"$x\"; "
    "x=$(cat \"$p/status\" 2>/dev/null); r=$?; j \"$x\"; e \"$n\" status \"$r\" \"$J\"; "
    "x=$(ls -1A \"$p/task\" 2>/dev/null); r=$?; j \"$x\"; e \"$n\" task \"$r\" \"$J\"; "
    "x=$(cat \"$p/ns/mnt\" 2>&1 >/dev/null); r=$?; e \"$n\" mnt \"$r\" \"$x\"; "
    "x=$(cat \"$p/root\" 2>&1 >/dev/null); r=$?; e \"$n\" root \"$r\" \"$x\"; "
    "x=$(ls -1A \"$p/fd\" 2>/dev/null); r=$?; j \"$x\"; e \"$n\" fd \"$r\" \"$J\"; "
    "x=$(cat \"$p/stat\" 2>/dev/null); r=$?; e \"$n\" stat2 \"$r\" \"$x\"; "
    "x=$(ls -1d \"$p/\" 2>&1 >/dev/null); r=$?; e \"$n\" end \"$r\" \"$x\"; "
    "done; printf 'A01-S done\\n'"
)


def mount_scan_script(proc='/proc'):
    """Shell listing of the mountinfo of every process (every mount namespace in use).

    Output, in order:
      A01-S list <rc>             exit status of `ls -1A <proc>/` (must be 0)
      A01-S pids <pid> ...        every numeric entry of that listing
      per pid, either its mountinfo followed by `A01-S ok <pid>` (cat exited 0), or the evidence
      lines `A01-X <pid> <key> <rc> =<value>` for every key of EXITED_PROBE_KEYS, in order
      A01-S done                  the loop finished
    The stat is read before and after the other probes, so a state change or a reused pid shows up
    as a mismatch; the /proc entry is checked before and after them. classify_unreadable_task()
    judges each evidence record.
    """
    require(RE_PROC_ROOT.fullmatch(proc), 'bad proc root')
    return _MOUNT_SCAN.replace('@ROOT@', proc)


def parse_proc_stat(text):
    """pid, comm, state, ppid and starttime of a /proc/<pid>/stat line (comm may hold spaces), or None."""
    text = text.strip()
    start, end = text.find(' ('), text.rfind(')')
    if start < 1 or end < start:
        return None
    pid, rest = text[:start], text[end + 1:].split()
    if not pid.isdigit() or len(rest) < 20 or not rest[19].isdigit():
        return None
    return {'pid': pid, 'comm': text[start + 2:end], 'state': rest[0], 'ppid': rest[1], 'starttime': rest[19]}


def tool_failed(rc, text, tool, path, strerror):
    """True only for the documented failure of cat/ls on `path` with `strerror`: the exact one-line
    message `tool: PATH: ERR` with exit status 1 (toybox, busybox, GNU cat), or GNU ls's
    `ls: cannot access 'PATH': ERR` with exit status 2. Any other status (126/127: not executable or
    not found, 128+n: signal) or text is not that failure."""
    forms = [(1, f'{tool}: {path}: {strerror}')]
    if tool == 'ls':
        forms.append((2, f"ls: cannot access '{path}': {strerror}"))
    return (rc, text) in forms


def classify_unreadable_task(pid, ev, proc='/proc'):
    """Decide whether a process whose mountinfo could not be read may be left out of the mount scan.

    ev maps every EXITED_PROBE_KEYS key to (exit status, output); output is None when it spanned
    several lines. Linux 4.9 (fs/proc_namespace.c mounts_open_common) answers EINVAL when the task
    has no nsproxy or no longer exists. do_exit() drops files (exit_files), fs (exit_fs) and the
    namespaces (exit_task_namespaces) before exit_notify() makes the task a zombie, so a zombie has
    none of them; a zombie thread-group leader can still have live threads, which do. Opening
    /proc/<pid>/ns/mnt or /proc/<pid>/root fails with ENOENT exactly when the namespace or the fs
    is gone (ns_get_path, get_task_root) and with EACCES when access is refused or the task is gone
    (proc_ns_get_link, proc_pid_get_link). A process is left out only when:
      * `ls -1d <proc>/<pid>/` failed with ENOENT after the probe ('vanished'), or
      * the /proc entry exists before and after the probe; both stat reads succeed, name the pid,
        show state Z and the same start time (no pid reuse); both mountinfo reads failed, without
        output, the second with exactly EINVAL; status reads State Z, Tgid = Pid = pid, Threads 1;
        task/ lists only the pid; ns/mnt and root fail with exactly ENOENT; fd/ lists empty - every
        command exiting with the status that its evidence requires: 0 for every listing and read,
        the documented error status (tool_failed) for every expected failure
        ('zombie-without-mount-namespace').
    Anything else, including incomplete, multi-line or unparsable evidence, raises FlashError.
    """
    missing = [k for k in EXITED_PROBE_KEYS if k not in ev]
    require(not missing, f'process {pid}: incomplete probe {missing}; the namespace scan is inconclusive')
    base, mountinfo = f'{proc}/{pid}', f'{proc}/{pid}/mountinfo'

    def inconclusive(reason):
        return FlashError(f'process {pid}: mountinfo unreadable and {reason}; the namespace scan is '
                          'inconclusive, so nothing proceeds (run it again once the process is gone)')

    def existence(key):
        rc, text = ev[key]
        if rc == 0 and text == '':
            return 'present'
        if tool_failed(rc, text, 'ls', f'{base}/', ENOENT_TEXT):
            return 'gone'
        raise inconclusive(f'its existence check ({key}) failed: status {rc}, {text!r}')

    before, after = existence('exist1'), existence('end')
    if after == 'gone':
        return {'pid': int(pid), 'class': 'vanished',
                'evidence': {'stage': 'before-probe' if before == 'gone' else 'during-probe',
                             'mountinfo_status': ev['read1'][0], 'end': ev['end'][1]}}
    if before == 'gone':
        raise inconclusive('its /proc entry was gone and then present again (pid reused)')

    def ok_output(key):
        rc, text = ev[key]
        if rc != 0 or text is None:
            raise inconclusive(f'the {key} probe did not succeed (status {rc}, {text!r})')
        return text

    s1, s2 = parse_proc_stat(ok_output('stat1')), parse_proc_stat(ok_output('stat2'))
    if s1 is None or s2 is None:
        raise inconclusive('its stat could not be parsed before and after the probe')
    if s1['pid'] != pid or s2['pid'] != pid:
        raise inconclusive('its stat names another pid')
    if s1['starttime'] != s2['starttime']:
        raise inconclusive('the pid was reused during the probe')
    if (s1['state'], s2['state']) != ('Z', 'Z'):
        raise inconclusive(f"it is not a zombie (state {s1['state']} then {s2['state']})")
    rc, text = ev['read1']
    if rc != 1 or text != '0':
        raise inconclusive(f'its first mountinfo read was not an empty failure (status {rc}, {text!r} bytes)')
    rc, err = ev['err']
    if not tool_failed(rc, err, 'cat', mountinfo, EINVAL_TEXT):
        raise inconclusive(f'the mountinfo error is not exactly EINVAL (status {rc}, {err!r})')
    fields = {}
    for line in ok_output('status').split(PROBE_JOIN):
        key, sep, value = line.partition(':')
        if sep:
            fields.setdefault(key, []).append(value.strip())
    for key, want in (('State', None), ('Tgid', [pid]), ('Pid', [pid]), ('Threads', ['1'])):
        got = fields.get(key, [])
        if len(got) != 1 or (want is not None and got != want):
            raise inconclusive(f'its status {key} is {got} (thread group not empty or not this pid)')
    if fields['State'][0].split()[:1] != ['Z']:
        raise inconclusive(f"its status State is {fields['State'][0]!r}")
    if ok_output('task').split(PROBE_JOIN) != [pid]:
        raise inconclusive(f"its task list is {ev['task'][1]!r}")
    for key, path, what in (('mnt', f'{base}/ns/mnt', 'mount namespace'), ('root', f'{base}/root', 'root directory')):
        rc, text = ev[key]
        if not tool_failed(rc, text, 'cat', path, ENOENT_TEXT):
            raise inconclusive(f'its {what} is not proven absent (status {rc}, {text!r}; only ENOENT proves it)')
    if ok_output('fd') != '':
        raise inconclusive(f"its descriptor table is not listed as empty ({ev['fd'][1]!r})")
    return {'pid': int(pid), 'class': 'zombie-without-mount-namespace',
            'evidence': {'comm': s1['comm'], 'ppid': int(s1['ppid']), 'state': 'Z', 'starttime': int(s1['starttime']),
                         'mountinfo_error': err, 'threads': 1, 'tasks': [int(pid)], 'ns_mnt': 'ENOENT',
                         'root': 'ENOENT', 'fds': 0}}


# --- device -----------------------------------------------------------------------------------------
class AdbDevice:
    """TWRP device reached through adb. Every remote failure raises FlashError."""
    proc_root = '/proc'

    def __init__(self, adb, serial):
        require(RE_SERIAL.fullmatch(serial or ''), 'invalid adb serial')
        self.adb, self.serial = adb, serial
        self.exited_tasks = []

    def _run(self, args, timeout, stdin=None):
        try:
            proc = subprocess.run([self.adb, '-s', self.serial, *args], capture_output=True, timeout=timeout, input=stdin)
        except subprocess.TimeoutExpired:
            raise FlashError(f'adb timed out; assess the device before any retry: {args[:2]}') from None
        except OSError as exc:
            raise FlashError(f'adb could not run ({exc})') from None
        require(proc.returncode == 0, f'adb failed ({proc.returncode}): {args[:2]} {proc.stderr[-300:]!r}')
        return proc.stdout

    def sh(self, command, timeout=120):
        return self._run(['shell', command], timeout).decode(errors='replace').strip()

    def sh_listing(self, script, timeout=120):
        """Run a listing that must end with the sentinel; return its lines without it."""
        lines = [l.rstrip('\r') for l in self.sh(f'{script}; echo {SENTINEL}', timeout).splitlines()]
        require(lines and lines[-1].strip() == SENTINEL, 'remote listing did not complete')
        body = [l for l in lines[:-1] if l.strip()]
        errs = [l for l in body if l.startswith('A01-ERR ')]
        require(not errs, f'remote listing could not read: {errs[:3]}')
        return body

    def state(self):
        return self._run(['get-state'], 30).decode().strip()

    def getprop(self, name):
        require(RE_PROP.fullmatch(name), 'bad property name')
        return self.sh(f'getprop {name}', 30)

    def uid(self):
        return self.sh('id -u', 30)

    def boot_id(self):
        return self.sh('cat /proc/sys/kernel/random/boot_id', 30)

    def readlink(self, path):
        require(RE_BLOCK.fullmatch(path), 'bad block path')
        return self.sh(f'readlink -f {path}', 30)

    def size(self, block):
        require(RE_BLOCK.fullmatch(block), 'bad block path')
        out = self.sh(f'blockdev --getsize64 {block}', 30)
        require(out.isdigit(), f'unexpected blockdev output for {block}')
        return int(out)

    def devno(self, block):
        require(RE_BLOCK.fullmatch(block), 'bad block path')
        out = self.sh(f'cat /sys/class/block/{Path(block).name}/dev', 30)
        require(re.fullmatch(r'\d+:\d+', out), f'bad device number {out!r}')
        return out

    def sha256(self, block, timeout=900):
        require(RE_BLOCK.fullmatch(block), 'bad block path')
        out = self.sh(f'sha256sum {block}', timeout).split()
        require(out and RE_SHA.fullmatch(out[0]), f'unexpected sha256sum output for {block}')
        return out[0]

    def read(self, block, skip_sectors, count_sectors):
        require(RE_BLOCK.fullmatch(block), 'bad block path')
        data = self._run(['exec-out', f'dd if={block} bs=512 skip={int(skip_sectors)} count={int(count_sectors)} 2>/dev/null'], 120)
        require(len(data) == count_sectors * 512, f'short read from {block}')
        return data

    def mount_devnos(self):
        """major:minor of every mount in every mount namespace (field 3 of mountinfo).

        Processes left out because they vanished or exited without a mount namespace are kept in
        self.exited_tasks (with their evidence) for the preflight report.
        """
        self.exited_tasks = []
        body = self.sh_listing(mount_scan_script(self.proc_root), 120)
        require(len(body) >= 3 and body[-1] == 'A01-S done', 'the mount scan did not reach its end')
        head = body[0].split(' ')
        require(len(head) == 3 and head[:2] == ['A01-S', 'list'] and head[2].isdigit(), 'mount scan without process list')
        require(head[2] == '0', f'the process list of {self.proc_root} could not be read (status {head[2]})')
        pids = body[1].split(' ')
        require(pids[:2] == ['A01-S', 'pids'] and all(p.isdigit() for p in pids[2:]) and len(set(pids[2:])) == len(pids) - 2,
                'mount scan with an unparsable process list')
        devs, probes, read = set(), {}, set()
        for line in body[2:-1]:
            if line.startswith('A01-S '):
                parts = line.split(' ')
                require(len(parts) == 3 and parts[1] == 'ok' and parts[2].isdigit() and parts[2] not in read,
                        f'unparsable scan line {line[:80]!r}')
                read.add(parts[2])
                continue
            if line.startswith('A01-X '):
                parts = line.split(' ', 4)
                require(len(parts) == 5 and parts[1].isdigit() and parts[2] in EXITED_PROBE_KEYS and parts[3].isdigit()
                        and (parts[4] == '!' or parts[4].startswith('=')), f'unparsable probe line {line[:80]!r}')
                record = probes.setdefault(parts[1], {})
                require(parts[2] not in record, f'repeated probe {parts[2]} for process {parts[1]}')
                record[parts[2]] = (int(parts[3]), None if parts[4] == '!' else parts[4][1:])
                continue
            require(not line.startswith('A01-'), f'unknown scan marker {line[:80]!r}')
            fields = line.split()
            require(len(fields) >= 3 and re.fullmatch(r'\d+:\d+', fields[2]), f'unparsable mountinfo line {line[:80]!r}')
            devs.add(fields[2])
        require(not read & set(probes), f'processes both read and probed: {sorted(read & set(probes))}')
        require(read | set(probes) == set(pids[2:]), 'the mount scan does not cover exactly the listed processes')
        exited = [classify_unreadable_task(pid, ev, self.proc_root)
                  for pid, ev in sorted(probes.items(), key=lambda kv: int(kv[0]))]
        require(devs, 'no mount was listed; the scan cannot be trusted')
        self.exited_tasks = exited
        return devs

    def holders(self, block):
        require(RE_BLOCK.fullmatch(block), 'bad block path')
        return self.sh_listing(f'ls -A /sys/class/block/{Path(block).name}/holders', 30)

    def dm_devices(self):
        """{dm-N: {'name':..., 'devno':..., 'holders': [...], 'slaves': [...]}}"""
        out = {}
        for path in self.sh_listing('for d in /sys/block/dm-*; do [ -e "$d" ] && echo "$d"; done; true', 30):
            name = path.rsplit('/', 1)[1]
            require(re.fullmatch(r'dm-\d+', name), f'bad dm entry {path}')
            out[name] = {'name': self.sh(f'cat {path}/dm/name', 30), 'devno': self.sh(f'cat {path}/dev', 30),
                         'holders': self.sh_listing(f'ls -A {path}/holders', 30),
                         'slaves': self.sh_listing(f'ls -A {path}/slaves', 30)}
        return out

    def open_devnos(self):
        """major:minor of every block device held open by any process."""
        body = self.sh_listing('for p in /proc/[0-9]*; do for f in "$p"/fd/*; do [ -e "$p" ] || continue; '
                               't=$(readlink "$f" 2>/dev/null) || { [ -e "$p" ] && [ -L "$f" ] && echo "A01-ERR $f"; continue; }; '
                               'case "$t" in /dev/*) echo "$t";; esac; done; done', 120)
        devs = set()
        for target in sorted(set(body)):
            require(re.fullmatch(r'/dev/[A-Za-z0-9_./:-]+( \(deleted\))?', target), f'unexpected descriptor target {target!r}')
            target = target.split(' ')[0]
            info = self.sh(f'if [ -b "{target}" ]; then stat -L -c "%t:%T" "{target}"; else echo none; fi', 30)
            if info != 'none':
                require(re.fullmatch(r'[0-9a-f]+:[0-9a-f]+', info), f'bad stat output {info!r}')
                hi, lo = info.split(':')
                devs.add(f'{int(hi, 16)}:{int(lo, 16)}')
        return devs

    def lpdump(self, block, slot):
        require(RE_BLOCK.fullmatch(block), 'bad block path')
        return self.sh(f'lpdump --slot={int(slot)} {block}', 60)

    # device lock in TWRP tmpfs
    def lock_owner(self):
        out = self.sh(f'if [ -d {DEVICE_LOCK} ]; then cat {DEVICE_LOCK}/owner 2>/dev/null || echo A01-BROKEN; '
                      f'else echo A01-NONE; fi', 30)
        require(out in ('A01-NONE', 'A01-BROKEN') or RE_TXN.fullmatch(out), f'unexpected device lock content {out!r}')
        require(out != 'A01-BROKEN', f'{DEVICE_LOCK} exists without an owner (an installer stopped while creating '
                                     'or releasing it); restart TWRP to clear it, then run status')
        return None if out == 'A01-NONE' else out

    def lock_create(self, owner):
        require(RE_TXN.fullmatch(owner), 'bad lock owner')
        out = self.sh(f'mkdir {DEVICE_LOCK} 2>/dev/null && echo {owner} > {DEVICE_LOCK}/owner && echo A01-LOCKED '
                      f'|| echo A01-BUSY', 30)
        require(out == 'A01-LOCKED', 'the device is reserved by another installer (device lock present)')

    def lock_release(self, owner):
        require(RE_TXN.fullmatch(owner), 'bad lock owner')
        out = self.sh(f'[ "$(cat {DEVICE_LOCK}/owner 2>/dev/null)" = {owner} ] && rm {DEVICE_LOCK}/owner && '
                      f'rmdir {DEVICE_LOCK} && echo A01-FREE || echo A01-NOTOWNER', 30)
        require(out == 'A01-FREE', 'device lock is not held by this transaction')

    def stream(self, src, command, expected_bytes, timeout):
        """Feed an open binary file into a remote command. Returns (sha256 of bytes sent, stdout, stderr)."""
        tag = '/tmp/a01-flash-' + secrets.token_hex(8)
        self.sh(f'test ! -e {tag}.status', 30)
        remote = f'{command} >{tag}.out 2>{tag}.err; r=$?; echo "$r" >{tag}.status; exit "$r"'
        sent, errors, h = 0, [], hashlib.sha256()
        try:
            proc = subprocess.Popen([self.adb, '-s', self.serial, 'exec-in', remote], stdin=subprocess.PIPE,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            raise FlashError(f'adb could not run ({exc})') from None

        def feed():
            nonlocal sent
            try:
                while chunk := src.read(1 << 20):
                    h.update(chunk)
                    proc.stdin.write(chunk)
                    sent += len(chunk)
                proc.stdin.flush()
            except OSError as exc:
                errors.append(type(exc).__name__)

        writer = threading.Thread(target=feed, daemon=True)
        writer.start()
        status, rc = None, None
        try:
            writer.join(timeout=timeout)
            require(not writer.is_alive() and not errors and sent == expected_bytes,
                    f'incomplete stream ({sent} of {expected_bytes} bytes); treat the target as partially written')
            proc.stdin.close()
            try:
                rc = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                raise FlashError('local adb did not exit; treat the target as partially written') from None
            status = self.sh(f'i=0; while [ ! -s {tag}.status ] && [ "$i" -lt 120 ]; do sleep 1; i=$((i+1)); done; '
                             f'cat {tag}.status', 150)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
        require(rc == 0, f'local adb exited with {rc}; treat the target as partially written')
        require(status == '0', f'remote command failed with status {status!r}; treat the target as partially written')
        return h.hexdigest(), self.sh(f'cat {tag}.out', 30), self.sh(f'cat {tag}.err', 30)

    @staticmethod
    def receiver(sink, size):
        """Remote receiving pipeline, identical for the transport proof and for the write.

        TWRP 3.7.0_12 ships toybox 0.8.4 (dd has iflag=count_bytes but no fullblock) and mksh. `head -c`
        keeps reading across short reads until exactly `size` bytes or EOF and never passes more than
        `size` bytes on; `tee` writes everything it receives to the sink; `sha256sum` hashes exactly
        the bytes that reached the sink. pipefail makes any stage failure the pipeline's status.
        """
        require(isinstance(size, int) and size > 0, 'bad size')
        require(sink == '/dev/null' or RE_BLOCK.fullmatch(sink), 'bad sink')
        return f'set -o pipefail; head -c {size} | tee {sink} | sha256sum'

    def _remote_hash(self, out):
        tok = out.split()
        require(tok and RE_SHA.fullmatch(tok[0]), f'unexpected sha256sum output {out[:80]!r}')
        return tok[0]

    def probe(self, src, size):
        sent, out, _ = self.stream(src, self.receiver('/dev/null', size), size, 60)
        return sent, self._remote_hash(out)

    def transport_proof(self, src, size, timeout=300):
        """Full image through the deploy pipeline into /dev/null: no partition is opened."""
        sent, out, _ = self.stream(src, self.receiver('/dev/null', size), size, timeout)
        return sent, self._remote_hash(out)

    def write_block(self, src, block, size, timeout, allowed=()):
        """Stream an open image straight into a block device. Returns sha256 of the bytes sent.

        The remote hash of the bytes written must equal the hash of the bytes sent; then the block is
        flushed (sync + blockdev --flushbufs). The caller drops caches and reads the partition back.
        """
        require(block in allowed, f'{block} is not writable under the active policy')
        require(any(block == b and size == s for b, s in EXPECTED_GEOMETRY.values()), f'{block} is not a writable target')
        sent, out, _ = self.stream(src, self.receiver(block, size), size, timeout)
        require(self._remote_hash(out) == sent, 'bytes written differ from bytes sent; treat the target as partially written')
        out = self.sh(f'sync && blockdev --flushbufs {block} && echo A01-FLUSHED', 120)
        require(out == 'A01-FLUSHED', f'could not flush {block}')
        return sent

    def drop_caches(self):
        out = self.sh('sync && echo 3 > /proc/sys/vm/drop_caches && echo A01-DROPPED', 60)
        require(out == 'A01-DROPPED', 'could not drop the page cache before readback')

    def reboot_system(self):
        self.sh(REBOOT_COMMAND, 30)


# --- installer ------------------------------------------------------------------------------------
class PairFlasher:
    def __init__(self, cfg, device, clock=time.time, serial=None, lock_root=None):
        self.cfg, self.dev, self.clock = cfg, device, clock
        self.serial = str(serial or cfg.get('serial') or 'offline')
        require(RE_SERIAL.fullmatch(self.serial), 'invalid adb serial')
        # One state directory per device below the configured root.
        self.state_dir = Path(cfg['state_dir']) / self.serial
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.journal_path = self.state_dir / 'journal.json'
        self.preflight_path = self.state_dir / 'preflight.json'
        self.lock_root = lock_root
        self.last_occupancy = None

    def locked(self):
        return HostLock(self.serial, self.lock_root)

    # --- persistent journal -----------------------------------------------------------------
    def journal(self):
        if not self.journal_path.exists():
            return None
        try:
            return json.loads(self.journal_path.read_text())
        except (OSError, ValueError) as exc:
            raise FlashError(f'journal unreadable ({exc}); stop and investigate') from None

    def _journal(self, **fields):
        cur = self.journal() or {'history': []}
        cur.update(fields)
        cur['history'] = cur.get('history', []) + [dict(fields, at=self.clock())]
        write_durable(self.journal_path, (json.dumps(cur, indent=2) + '\n').encode())
        return cur

    def unfinished(self):
        j = self.journal()
        return j is not None and j.get('status') in UNFINISHED

    def _archive_journal(self):
        """A new transaction starts from an empty journal; the finished one is kept beside it."""
        old = self.journal()
        if old is None:
            return
        require(old.get('status') not in UNFINISHED, 'an unfinished transaction is journaled')
        dst = self.state_dir / f"journal-{old.get('txn', 'legacy')}-{int(self.clock())}-{secrets.token_hex(3)}.json"
        try:
            os.rename(self.journal_path, dst)
            fsync_dir(self.state_dir)
        except OSError as exc:
            raise FlashError(f'could not archive the previous journal ({exc})') from None

    # --- measurements -------------------------------------------------------------------
    def identity(self):
        require(self.dev.state() == 'recovery', 'device is not in recovery')
        require(self.dev.uid() == '0', 'recovery shell is not root')
        for prop, value in self.cfg['identity'].items():
            require(self.dev.getprop(prop) == value, f'{prop} differs from {value}')
        for name, block in self.cfg['blocks'].items():
            require(self.dev.readlink(f'/dev/block/bootdevice/by-name/{name}') == self.dev.readlink(block) == block,
                    f'by-name/{name} does not resolve to {block}')
        for name in PARTS:
            require(self.dev.size(self.cfg['blocks'][name]) == self.cfg['sizes'][name],
                    f'{name} physical size differs from configuration')

    def idle(self):
        blocks = self.cfg['blocks']
        watched = {n: self.dev.devno(blocks[n]) for n in ('boot', 'super', 'userdata', 'metadata')}
        for name in watched:
            require(not self.dev.holders(blocks[name]), f'{name} has holders')
        base = {Path(blocks[n]).name for n in watched}
        for dm, info in self.dev.dm_devices().items():
            require(not info['holders'], f"{dm} ({info['name']}) has holders")
            require(Path(blocks['boot']).name not in info['slaves'], f'{dm} maps boot')
            if base & set(info['slaves']):
                watched[f"{dm}:{info['name']}"] = info['devno']
        mounted = self.dev.mount_devnos()
        # Processes the mount scan left out (vanished, or exited without a mount namespace), with evidence.
        self.last_occupancy = {'exited_tasks': list(self.dev.exited_tasks)}
        busy = sorted(n for n, d in watched.items() if d in mounted)
        require(not busy, f'{busy} mounted; unmount them in TWRP first')
        opened = self.dev.open_devnos()
        held = sorted(n for n, d in watched.items() if d in opened)
        require(not held, f'a process holds {held} open')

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
        require(snap['bcb_command'] == '00' * BCB_COMMAND_BYTES, 'BCB holds a pending command; this tool never clears it')
        require(snap['vbmeta'] == self.cfg['expected_vbmeta'], 'vbmeta differs from the expected image')
        return snap

    def owners(self, part, sha):
        """Pairs whose image for `part` has this hash (several when pairs share an image)."""
        return sorted(n for n, p in self.cfg['pairs'].items() if p[part]['sha256'] == sha)

    def classify(self, boot_sha, super_sha):
        """intact:<P> | cross:<boot pairs>/<super pairs> | unknown-boot | unknown-super | unknown-both"""
        b, s = self.owners('boot', boot_sha), self.owners('super', super_sha)
        if b and s:
            common = [n for n in b if n in s]
            return f'intact:{common[0]}' if len(common) == 1 else f"cross:{'+'.join(b)}/{'+'.join(s)}"
        if not b and not s:
            return 'unknown-both'
        return 'unknown-boot' if not b else 'unknown-super'

    def check_images(self):
        """Both pairs must be present and exact locally, so a rollback is always possible."""
        for name, pair in self.cfg['pairs'].items():
            for part in PARTS:
                img = pair[part]
                require(Path(img['path']).stat().st_size == self.cfg['sizes'][part],
                        f'{name} {part} file size differs from the physical partition')
                require(file_sha256(img['path']) == img['sha256'], f'local {name} {part} file hash differs from configuration')

    def check_lp(self, target):
        img = self.cfg['pairs'][target]['super']
        for slot in (0, 1):
            text = self.dev.lpdump(self.cfg['blocks']['super'], slot)
            for name, size in img['lp_sizes'].items():
                require(re.search(rf'super: \d+ \.\. \d+: {name} \({size // 512} sectors\)', text),
                        f'slot {slot} lacks {name} with {size} bytes')

    def check_reference(self, now, reference, acknowledged=()):
        for key in REFERENCE_KEYS:
            if now[key] != reference[key]:
                require(key in acknowledged, f'{key} differs from the transaction reference; stop and investigate')

    def pair_digests(self):
        return {n: pair_digest(p) for n, p in self.cfg['pairs'].items()}

    def check_journal(self):
        """Fail safe on any journal this version did not write; bind unfinished ones to their configuration.

        No migration: a legacy or incompatible journal is never upgraded, because that could authorize
        a write the original transaction did not plan (e.g. super under a boot-only policy).
        """
        j = self.journal()
        if j is None:
            return
        require(j.get('schema') == JOURNAL_SCHEMA and RE_SHA.fullmatch(str(j.get('config_digest', '')))
                and j.get('write_policy') in WRITE_POLICIES and RE_TXN.fullmatch(str(j.get('txn', ''))),
                'the journal is legacy or incompatible (no schema, configuration digest or write policy); '
                'this tool does not migrate it: resolve it with the tool and configuration that wrote it')
        if j.get('status') in UNFINISHED:
            require(j['config_digest'] == config_digest(self.cfg),
                    'the unfinished transaction was started with another configuration; '
                    'finish or reconcile it with that configuration first')

    def check_super_policy(self, super_sha):
        if self.cfg['write_policy'] == 'boot-only':
            require(super_sha == self.cfg['known_super_sha256'],
                    'super differs from the known installed image; the boot-only policy never writes super '
                    'and does not restore it: stop and investigate')

    def plan(self, target, snap, recover):
        """Ordered list of partitions still to write for `target`."""
        require(target in self.cfg['pairs'], f'unknown target {target}')
        self.check_journal()
        self.check_super_policy(snap['super'])
        owners = {p: self.owners(p, snap[p]) for p in PARTS}
        unknown = [p for p in PARTS if not owners[p]]
        if self.unfinished():
            require(recover, 'an unfinished write is journaled; use --recover (or reconcile if the pair is intact)')
            j = self.journal()
            current = j.get('current') if j.get('status') in ('writing', 'written') else None
            for p in unknown:
                require(p == current, f'{p} matches no known image and is not the partition being written '
                                      f'when the journal stopped ({current}); stop and investigate')
        else:
            require(not recover, '--recover needs an unfinished journaled write')
            require(not unknown, f'{unknown} match no known image and no write is journaled; stop and investigate')
        steps = [p for p in self.cfg['pairs'][target]['order'] if target not in owners[p]]
        require(steps, f'pair {target} is already intact; nothing to write'
                       + (' (use reconcile to close the journal)' if self.unfinished() else ''))
        allowed = allowed_parts(self.cfg)
        require(all(p in allowed for p in steps),
                f'plan {steps} includes a partition outside the write policy {list(allowed)}; stop')
        return steps

    def _own_txn(self):
        j = self.journal()
        return j.get('txn') if j is not None and j.get('status') in UNFINISHED else None

    def _known_reservations(self):
        """Reservations created by this host/state for this device (pending, claimed, journaled)."""
        known = set()
        for path in [self.preflight_path, *self.state_dir.glob('preflight-claimed-*.json')]:
            try:
                value = json.loads(path.read_text()).get('reservation')
            except (OSError, ValueError):
                continue
            if isinstance(value, str) and RE_TXN.fullmatch(value):
                known.add(value)
        j = self.journal()
        if j is not None and isinstance(j.get('txn'), str):
            known.add(j['txn'])
        return known

    # --- operations -------------------------------------------------------------------------
    def status(self):
        with self.locked():
            self.identity()
            b = self.dev.sha256(self.cfg['blocks']['boot'])
            s = self.dev.sha256(self.cfg['blocks']['super'])
            return {'state': self.classify(b, s), 'boot': b, 'super': s, 'device_lock': self.dev.lock_owner(),
                    'journal': self.journal()}

    def preflight(self, target, recover=False):
        with self.locked():
            holder = self.dev.lock_owner()
            require(holder is None or holder in self._known_reservations(),
                    'the device is reserved by another installer (device lock present)')
            snap = self.snapshot()
            steps = self.plan(target, snap, recover)
            self.check_images()
            own = self._own_txn()
            holder = self.dev.lock_owner()
            if holder is None:
                reservation = own or secrets.token_hex(16)
                self.dev.lock_create(reservation)
            else:
                require(holder in self._known_reservations(),
                        'the device is reserved by another installer (device lock present)')
                reservation = holder
            require(not own or reservation == own, 'device lock does not belong to the journaled transaction')
            # The report digest is the authorization: it binds schema, configuration (pairs, hashes,
            # geometry, policy, order, identity, protected set), device, target, plan and the measured
            # preservation reference. The operator confirms the deploy with exactly this value.
            body = {'version': VERSION, 'created': self.clock(), 'target': target, 'serial': self.serial,
                    'config_digest': config_digest(self.cfg), 'write_policy': self.cfg['write_policy'],
                    'allowed_parts': list(allowed_parts(self.cfg)), 'identity': self.cfg['identity'],
                    'pair_digest': pair_digest(self.cfg['pairs'][target]), 'reservation': reservation,
                    'state': self.classify(snap['boot'], snap['super']), 'steps': steps, 'recover': recover,
                    'snapshot': snap, 'occupancy': self.last_occupancy}
            report = dict(body, digest=hashlib.sha256(canonical(body)).hexdigest())
            write_durable(self.preflight_path, (json.dumps(report, indent=2) + '\n').encode())
            return report

    def _claim_preflight(self, target, confirm, recover):
        claimed = self.state_dir / f'preflight-claimed-{int(self.clock())}-{secrets.token_hex(4)}.json'
        claim_durable(self.preflight_path, claimed)
        try:
            report = json.loads(claimed.read_text())
        except ValueError:
            raise FlashError('preflight report unreadable') from None
        body = {k: v for k, v in report.items() if k != 'digest'}
        require(report.get('digest') == hashlib.sha256(canonical(body)).hexdigest(), 'preflight report was modified')
        require(report.get('version') == VERSION, 'unknown preflight version')
        require(report.get('serial') == self.serial, 'preflight was made for another device')
        require(report.get('target') == target, 'preflight was made for another target')
        require(report.get('recover') == recover, 'preflight was made with a different recover mode')
        require(target in self.cfg['pairs'], f'unknown target {target}')
        require(report.get('config_digest') == config_digest(self.cfg), 'preflight was made with another configuration')
        require(report.get('pair_digest') == pair_digest(self.cfg['pairs'][target]), 'preflight pair differs')
        require(confirm == report.get('digest'), 'confirmation differs from the preflight authorization digest')
        age = self.clock() - report['created']
        require(0 <= age <= PREFLIGHT_MAX_AGE, f'preflight is {int(age)} s old; run it again')
        require(RE_TXN.fullmatch(str(report.get('reservation', ''))), 'preflight lacks a reservation')
        return report

    def _open_image(self, path, expected_sha, size):
        """Open once, hash through the same descriptor, rewind: binds the validated file to the streamed one."""
        fh = open(path, 'rb')
        try:
            require(os.fstat(fh.fileno()).st_size == size, 'image size changed after validation')
            h = hashlib.sha256()
            while chunk := fh.read(1 << 22):
                h.update(chunk)
            require(h.hexdigest() == expected_sha, 'image content differs from configuration at open time')
            fh.seek(0)
            return fh
        except BaseException:
            fh.close()
            raise

    def deploy(self, target, confirm, recover=False):
        with self.locked():
            report = self._claim_preflight(target, confirm, recover)
            reservation = report['reservation']
            require(self.dev.lock_owner() == reservation, 'device lock is not held by this reservation; run preflight again')
            now = self.snapshot()
            require(now['boot_id'] == report['snapshot']['boot_id'], 'recovery restarted since preflight')
            for key, value in report['snapshot'].items():
                require(now[key] == value, f'{key} changed since preflight')
            steps = self.plan(target, now, recover)
            require(steps == report['steps'], 'planned steps changed since preflight')
            self.check_images()
            if recover:
                j = self.journal()
                require(j.get('txn') == reservation, 'reservation does not belong to the journaled transaction')
                reference = j['reference']
                self.check_reference(now, reference, j.get('acknowledged', []))
            else:
                reference = {k: now[k] for k in REFERENCE_KEYS}
            probe = self.state_dir / 'transport-probe.bin'
            probe.write_bytes(PROBE)
            with open(probe, 'rb') as fh:
                sent, remote = self.dev.probe(fh, len(PROBE))
            want = hashlib.sha256(PROBE).hexdigest()
            require(sent == want and remote == want, 'transport probe hash differs')
            pair = self.cfg['pairs'][target]
            if recover:
                self._journal(status='started', target=target, pair_digest=pair_digest(pair), resumed=True,
                              state_resume=self.classify(now['boot'], now['super']), steps=steps, done=[], current=None)
            else:
                self._archive_journal()
                ident = {p: self.dev.getprop(p) for p in self.cfg['identity']}
                self._journal(status='started', schema=JOURNAL_SCHEMA, txn=reservation, serial=self.serial,
                              identity=ident, target=target, config_digest=config_digest(self.cfg),
                              write_policy=self.cfg['write_policy'], allowed_parts=list(allowed_parts(self.cfg)),
                              authorization=report['digest'],
                              pair_digest=pair_digest(pair), state_before=self.classify(now['boot'], now['super']),
                              reference=reference, acknowledged=[], steps=steps, done=[], current=None)
            done = []
            for part in steps:
                img, block, size = pair[part], self.cfg['blocks'][part], self.cfg['sizes'][part]
                fh = self._open_image(img['path'], img['sha256'], size)
                try:
                    # Re-identify the target and re-check occupancy right before the first byte:
                    # a mapping that was idle at preflight may have been opened since.
                    require(self.dev.readlink(f'/dev/block/bootdevice/by-name/{part}') == block, f'{part} moved')
                    require(self.dev.size(block) == size, f'{part} size changed')
                    self.idle()
                    # Last gate before opening a partition for writing.
                    require(part in allowed_parts(self.cfg) and block == self.cfg['blocks'][part],
                            f'{part} is not writable under the {self.cfg["write_policy"]} policy')
                    self.check_super_policy(self.dev.sha256(self.cfg['blocks']['super']))
                    self._journal(status='writing', current=part, image=img['sha256'])  # durable intent
                    sent = self.dev.write_block(fh, block, size, WRITE_TIMEOUT[part],
                                                allowed=[self.cfg['blocks'][p] for p in allowed_parts(self.cfg)])
                finally:
                    fh.close()
                self._journal(status='written', current=part, sent_sha256=sent)
                require(sent == img['sha256'], f'{part}: bytes sent differ from the validated image')
                self.dev.drop_caches()  # the readback must come from the medium, not the page cache
                require(self.dev.sha256(block) == img['sha256'], f'{part} readback differs from the target image')
                if part == 'super':
                    self.check_lp(target)
                done.append(part)
                self._journal(status='step-done', done=list(done), current=None)
            return self._finish(target, reference, self.journal().get('acknowledged', []), now['boot_id'])

    def _finish(self, target, reference, acknowledged, expected_boot_id=None):
        after = self.snapshot()
        self.check_super_policy(after['super'])
        if expected_boot_id is not None:
            require(after['boot_id'] == expected_boot_id, 'recovery restarted during the write')
        self.check_reference(after, reference, acknowledged)
        final = self.classify(after['boot'], after['super'])
        require(final == f'intact:{target}', f'device is {final}, not intact:{target}')
        self.check_lp(target)
        txn = self.journal()['txn']
        holder = self.dev.lock_owner()
        require(holder in (None, txn), 'device lock belongs to another installer')
        result = self._journal(status='complete', target=target, state_after=final, current=None)
        if holder == txn:
            self.dev.lock_release(txn)
        return result

    def reconcile(self, target, acknowledge=()):
        """Close an unfinished journal whose pair already reads back intact. Writes no partition."""
        acknowledge = tuple(acknowledge)
        require(all(k in ACKNOWLEDGEABLE for k in acknowledge), f'only {ACKNOWLEDGEABLE} may be acknowledged')
        require(target in self.cfg['pairs'], f'unknown target {target}')
        with self.locked():
            self.check_journal()
            require(self.unfinished(), 'reconcile needs an unfinished journaled transaction')
            j = self.journal()
            holder = self.dev.lock_owner()
            require(holder in (None, j['txn']), 'device lock belongs to another installer')
            ack = sorted(set(j.get('acknowledged', [])) | set(acknowledge))
            self._journal(status=j['status'], reconciling=target, acknowledged=ack)
            return self._finish(target, j['reference'], ack)

    def transport_proof(self, target):
        """Stream the target's boot image through the deploy pipeline into /dev/null. Writes nothing.

        Passes only if the remote hash of the received stream and the received size (implied by the
        hash of a fixed-size image) equal the local image. Uses the same adb exec-in path, chunking
        and receiver (head -c | tee | sha256sum) as the write; only the sink differs.
        """
        require(target in self.cfg['pairs'], f'unknown target {target}')
        with self.locked():
            self.identity()
            img, size = self.cfg['pairs'][target]['boot'], self.cfg['sizes']['boot']
            fh = self._open_image(img['path'], img['sha256'], size)
            try:
                sent, remote = self.dev.transport_proof(fh, size)
            finally:
                fh.close()
            ok = sent == remote == img['sha256']
            require(ok, f'transport proof failed: sent {sent}, received {remote}, expected {img["sha256"]}')
            return {'transport_proof': 'pass', 'bytes': size, 'sha256': remote, 'partitions_written': []}

    def reboot(self, target):
        """The only reboot path: the pair must read back intact now and the journal must agree.

        The device lock is held from before the final checks until the reboot itself, so no other
        installer can start writing in between (the lock lives in tmpfs and disappears with the reboot).
        """
        with self.locked():
            holder = self.dev.lock_owner()
            require(holder is None or holder in self._known_reservations(),
                    'refusing to reboot: the device is reserved by another installer')
            if holder is None:
                holder = secrets.token_hex(16)
                self.dev.lock_create(holder)
                created = True
            else:
                created = False
            try:
                return self._reboot_locked(target)
            except BaseException:
                if created and self.dev.lock_owner() == holder:
                    self.dev.lock_release(holder)
                raise

    def _reboot_locked(self, target):
        # Without a journal there is no transaction reference: the tool wrote nothing, and the checks are
        # the intact pair, the expected vbmeta, an empty BCB and both LP slots (all inside snapshot/check_lp).
        self.check_journal()
        snap = self.snapshot()
        self.check_super_policy(snap['super'])
        state = self.classify(snap['boot'], snap['super'])
        require(state == f'intact:{target}', f'refusing to reboot: device is {state}, not intact:{target}')
        journal = self.journal()
        if journal is not None:
            require(journal.get('status') in ('complete', 'rebooting') and journal.get('target') == target,
                    'refusing to reboot: the journal does not record a completed write of this pair')
            self.check_reference(snap, journal['reference'], journal.get('acknowledged', []))
        self.check_lp(target)
        if journal is not None:
            self._journal(status='rebooting', target=target, verified_state=state)
        # The device lock stays held: the reboot clears TWRP's tmpfs and the lock with it.
        self.dev.reboot_system()
        return {'rebooted': True, 'state': state}


def main(argv=None, device_factory=None, lock_root=None):
    ap = argparse.ArgumentParser(description=DESCRIPTION)
    ap.add_argument('--config', required=True)
    sub = ap.add_subparsers(dest='command', required=True)
    sub.add_parser('status')
    for name in ('preflight', 'deploy', 'reconcile', 'reboot', 'transport-proof'):
        p = sub.add_parser(name)
        p.add_argument('--target', required=True)
        if name in ('preflight', 'deploy'):
            p.add_argument('--recover', action='store_true')
        if name == 'deploy':
            p.add_argument('--confirm', required=True)
        if name == 'reconcile':
            p.add_argument('--acknowledge-changed', default='')
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    require(cfg.get('adb') and cfg.get('serial'), 'config lacks adb or serial')
    device = (device_factory or AdbDevice)(cfg['adb'], cfg['serial'])
    flasher = PairFlasher(cfg, device, serial=cfg['serial'], lock_root=lock_root)
    if args.command == 'status':
        result = flasher.status()
    elif args.command == 'preflight':
        result = flasher.preflight(args.target, args.recover)
    elif args.command == 'deploy':
        result = flasher.deploy(args.target, args.confirm, args.recover)
    elif args.command == 'reconcile':
        result = flasher.reconcile(args.target, [k for k in args.acknowledge_changed.split(',') if k])
    elif args.command == 'transport-proof':
        result = flasher.transport_proof(args.target)
    else:
        result = flasher.reboot(args.target)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except FlashError as exc:
        sys.exit(f'STOP: {exc}')
