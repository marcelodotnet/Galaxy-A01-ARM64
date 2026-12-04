"""Mutation test of the r3d mount-scan fix (revision 2): every guard of the scan script, of its parser
and of classify_unreadable_task is weakened in turn, in an isolated copy of scripts/ and tests/, and the
scan test classes must fail for each mutant. Nothing here touches a device.

usage: python3 tests/mutation_scan_r3d.py <work dir>   (use a new work directory)
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLASSES = ['tests.test_flash_pair.MountScanClassification', 'tests.test_flash_pair.MountScanRealShell',
           'tests.test_flash_pair.ScanPreflight', 'tests.test_flash_pair.AdbParsing']

# (name, original text in scripts/flash_pair.py, mutated text); each original must occur exactly once.
MUTANTS = [
    # classifier
    ('existence: present without status 0', "if rc == 0 and text == '':", "if text == '':"),
    ('existence: any failure taken as gone', "if tool_failed(rc, text, 'ls', f'{base}/', ENOENT_TEXT):", 'if rc != 0:'),
    ('tool_failed: status not paired with message', 'return (rc, text) in forms', 'return text in [t for _, t in forms]'),
    ('ok_output: status ignored', 'if rc != 0 or text is None:', 'if text is None:'),
    ('read1: any failure accepted', "if rc != 1 or text != '0':", 'if rc == 0:'),
    ('err: any failure taken as EINVAL', "if not tool_failed(rc, err, 'cat', mountinfo, EINVAL_TEXT):", 'if rc == 0:'),
    ('mnt/root: any failure taken as absence', "if not tool_failed(rc, text, 'cat', path, ENOENT_TEXT):", 'if rc == 0:'),
    ('status: Threads not checked', "('Threads', ['1'])", "('Threads', None)"),
    ('status: State not checked', "if fields['State'][0].split()[:1] != ['Z']:", 'if False:'),
    ('task: other tasks accepted', "if ok_output('task').split(PROBE_JOIN) != [pid]:",
     "if pid not in ok_output('task').split(PROBE_JOIN):"),
    ('fd: status ignored', "if ok_output('fd') != '':", "if ev['fd'][1] != '':"),
    ('stat: start time not compared', "if s1['starttime'] != s2['starttime']:", 'if False:'),
    ('stat: only the second state checked', "if (s1['state'], s2['state']) != ('Z', 'Z'):", "if s2['state'] != 'Z':"),
    ('stat: pid not compared', "if s1['pid'] != pid or s2['pid'] != pid:", 'if False:'),
    ('incomplete probe accepted', 'require(not missing,', 'require(True,'),
    ('gone-then-present accepted', "if before == 'gone':\n        raise", "if False:\n        raise"),
    # parser
    ('scan end not required', "require(len(body) >= 3 and body[-1] == 'A01-S done'", 'require(len(body) >= 3'),
    ('process list status ignored', "require(head[2] == '0',", 'require(True,'),
    ('coverage not checked', 'require(read | set(probes) == set(pids[2:]),', 'require(True,'),
    ('read-and-probed accepted', 'require(not read & set(probes),', 'require(True,'),
    ('multi-line marker taken as empty output', "None if parts[4] == '!' else parts[4][1:]", 'parts[4][1:]'),
    ('repeated probe accepted', 'require(parts[2] not in record,', 'require(True,'),
    ('unknown marker taken as mountinfo', "require(not line.startswith('A01-'),", 'require(True,'),
    ('repeated pid in list accepted', ' and len(set(pids[2:])) == len(pids) - 2,', ','),
    ('pid read twice accepted', " and parts[2] not in read,", ','),
    ('stale exited_tasks kept', 'self.exited_tasks = []\n        body', 'body'),
    # scan script (exit status captured, then forced to 0; error text dropped)
    ('script: process list status forced 0', 'L=$(ls -1A \\"$R/\\" 2>/dev/null); r=$?;', 'L=$(ls -1A \\"$R/\\" 2>/dev/null); r=0;'),
    ('script: task status forced 0', 'task\\" 2>/dev/null); r=$?;', 'task\\" 2>/dev/null); r=0;'),
    ('script: fd status forced 0', 'fd\\" 2>/dev/null); r=$?;', 'fd\\" 2>/dev/null); r=0;'),
    ('script: status status forced 0', 'status\\" 2>/dev/null); r=$?;', 'status\\" 2>/dev/null); r=0;'),
    ('script: stat1 status forced 0', 'stat\\" 2>/dev/null); r=$?; e \\"$n\\" stat1', 'stat\\" 2>/dev/null); r=0; e \\"$n\\" stat1'),
    ('script: stat2 status forced 0', 'stat\\" 2>/dev/null); r=$?; e \\"$n\\" stat2', 'stat\\" 2>/dev/null); r=0; e \\"$n\\" stat2'),
    ('script: end status forced 0', 'r=$?; e \\"$n\\" end', 'r=0; e \\"$n\\" end'),
    ('script: ns/mnt error text dropped', 'ns/mnt\\" 2>&1 >/dev/null)', 'ns/mnt\\" 2>/dev/null)'),
    ('script: multi-line value printed as its first line', "printf 'A01-X %s %s %s !\\\\n' \\\"$1\\\" \\\"$2\\\" \\\"$3\\\";;",
     "printf 'A01-X %s %s %s =%s\\\\n' \\\"$1\\\" \\\"$2\\\" \\\"$3\\\" \\\"${4%%\\\"$NL\\\"*}\\\";;"),
]


def run(work):
    r = subprocess.run([sys.executable, '-B', '-m', 'unittest', '-f', *CLASSES], cwd=work, capture_output=True,
                       text=True, timeout=900, env={'PATH': '/usr/bin:/bin', 'HOME': str(Path.home()),
                                                    'A01_REQUIRE_TOYBOX': '1'})
    tail = [ln for ln in r.stderr.splitlines() if ln.startswith(('Ran ', 'OK', 'FAILED'))]
    first = next((ln for ln in r.stderr.splitlines() if ln.startswith(('FAIL:', 'ERROR:'))), '')
    return r.returncode, ' / '.join(tail), first


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir()  # Use a new scratch directory. Preserve existing work.
    shutil.copytree(ROOT / 'scripts', work / 'scripts')
    shutil.copytree(ROOT / 'tests', work / 'tests', ignore=shutil.ignore_patterns('__pycache__', '*.log'))
    target = work / 'scripts' / 'flash_pair.py'
    original = target.read_bytes().decode()
    rc, summary, _ = run(work)
    print(f'baseline: rc={rc} {summary}')
    if rc != 0:
        sys.exit('baseline does not pass; mutation results would be meaningless')
    survived = 0
    for name, old, new in MUTANTS:
        count = original.count(old)
        if count != 1:
            sys.exit(f'mutant {name!r}: original text found {count} times')
        target.write_bytes(original.replace(old, new).encode())
        rc, summary, first = run(work)
        killed = rc != 0
        survived += not killed
        print(f"{'KILLED  ' if killed else 'SURVIVED'} {name}: {summary}; {first[:150]}", flush=True)
    target.write_bytes(original.encode())
    print(f'{len(MUTANTS)} mutants, {len(MUTANTS) - survived} killed, {survived} survived')
    sys.exit(1 if survived else 0)


if __name__ == '__main__':
    main()
