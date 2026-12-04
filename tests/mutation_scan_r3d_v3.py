"""Mutation test of the r3d mount scan, revision 3 (integrity and namespace coverage): every guard of
the scan script, of its parser, of the transport checks (sh_listing, descriptor scan), of the deploy
re-check and of the revision 2 classifier is weakened in turn, in an isolated copy of scripts/ and
tests/, and the scan test classes must fail for each mutant. Nothing here touches a device.

usage (WSL, as root so that the real-namespace classes run too):
    python3 -B tests/mutation_scan_r3d_v3.py <work dir>   (use a new work directory)
The revision 2 mutation script (tests/mutation_scan_r3d.py) targets text that revision 3 replaced;
its classifier mutants still apply and are reused here.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mutation_scan_r3d import MUTANTS as REV2_MUTANTS  # noqa: E402

# Fast classes first; MountScanEmission (real shells writing into a size-limited file and a full
# non-blocking pipe) last, since it is the slowest. -f stops at the first failure.
CLASSES = ['tests.test_flash_pair.AdbParsing', 'tests.test_flash_pair.MountScanClassification',
           'tests.test_flash_pair.MountScanIntegrity', 'tests.test_flash_pair.MountScanRealShell',
           'tests.test_flash_pair.ScanPreflight', 'tests.test_flash_pair.MountScanRealNamespaces',
           'tests.test_flash_pair.MountScanRealKernelExits', 'tests.test_flash_pair.MountScanEmission']

CLASSIFIER = {name for name, _, _ in REV2_MUTANTS[:16]}

# (name, original text in scripts/flash_pair.py, mutated text); each original must occur exactly once.
MUTANTS = [
    # scan script: emission
    ('script: printf failure ignored (o)', r'"o() { printf \"$@\" || exit 97; }; "', r'"o() { printf \"$@\"; }; "'),
    ('script: view data cat failure ignored', r'cat \"$W/m\" || exit 97;', r'cat \"$W/m\";'),
    ('script: existing work directory accepted', r'mkdir \"$W\" || exit 96;', r'mkdir -p \"$W\";'),
    ('script: work directory not removed', r'''trap 'rm -rf \"$W\"' EXIT; ''', ''),
    ('script: multi-line value printed as its first line', r'''*\"$NL\"*) o '%s %s !\\n' \"$1\" \"$2\";;''',
     r'''*\"$NL\"*) o '%s %s =%s\\n' \"$1\" \"$2\" \"${3%%\"$NL\"*}\";;'''),
    # scan script: statuses forced to 0
    ('script: process list status forced 0', r'L=$(ls -1A \"$R/\"); r=$?;', r'L=$(ls -1A \"$R/\"); r=0;'),
    ('script: process namespace status forced 0', r'y=$(readlink \"$p/ns/mnt\"); r=$?;', r'y=$(readlink \"$p/ns/mnt\"); r=0;'),
    ('script: task list status forced 0', r'T=$(ls -1A \"$p/task\"); r=$?;', r'T=$(ls -1A \"$p/task\"); r=0;'),
    ('script: thread namespace status forced 0', r'y=$(readlink \"$d/ns/mnt\"); r=$?;', r'y=$(readlink \"$d/ns/mnt\"); r=0;'),
    ('script: namespace after the read forced 0', r'y=$(readlink \"$3/ns/mnt\"); r=$?;', r'y=$(readlink \"$3/ns/mnt\"); r=0;'),
    ('script: view copy failure ignored', r'if cat \"$3/mountinfo\" >\"$W/m\" && s=',
     r'if { cat \"$3/mountinfo\" >\"$W/m\"; true; } && s='),
    # scan script: coverage
    ('script: completeness flag forced 1', r'[ \"$a\" = \"$b\" ] && [ \"$m\" = / ] && f=1;', r'f=1;'),
    ('script: coverage without the namespace after the read', r'[ $f = 1 ] && [ $r = 0 ] && [ \"$y\" = \"$4\" ] && C=\"$C $4\";',
     r'[ $f = 1 ] && C=\"$C $4\";'),
    ('script: no view read', r'q() { case \"$C \" in *\" $4 \"*) ;; *) v \"$@\";; esac; };', r'q() { :; };'),
    ('script: every task view read', r'q() { case \"$C \" in *\" $4 \"*) ;; *) v \"$@\";; esac; };', r'q() { v \"$@\"; };'),
    ('script: threads not inventoried', r'for t in $T; do [ \"$t\" = \"$n\" ] && continue;', r'for t in ; do [ \"$t\" = \"$n\" ] && continue;'),
    # parser: framing and integrity
    ('parser: CR tolerated', r"text = out[pos:end].decode('utf-8')", r"text = out[pos:end].decode('utf-8').rstrip('\r')"),
    ('parser: multi-line marker taken as a value', r"return None if v == '!' else v[1:]", r'return v[1:]'),
    ('parser: process list status ignored', r"require(rc == '0', f'the process list of {proc}", r"require(True, f'the process list of {proc}"),
    ('parser: repeated pid accepted', r'require(len(set(pids)) == len(pids),', r'require(True,'),
    ('parser: view label not compared', r'require(vns == ns,', r'require(True,'),
    ('parser: view size not enforced', r'require(len(data) == int(size),', r'require(True,'),
    ('parser: SHA-256 not checked', r'require(hashlib.sha256(data).hexdigest() == digest,', r'require(True,'),
    ('parser: line count not checked', r'require(got == int(nlines),', r'require(True,'),
    ('parser: final line feed not required', r"require(not data or data.endswith(b'\n'),", r'require(True,'),
    ('parser: nonce not checked', r"take(rf'A01-S done {nonce}',", r"take(rf'A01-S done [0-9a-f]{{16}}',"),
    ('parser: sentinel not required', r"take(r'A01-END-OK', 'the sentinel')", r'None'),
    ('parser: bytes after the sentinel accepted', r'require(pos == len(out),', r'require(True,'),
    # parser: coverage
    ('parser: completeness flag not cross-checked', r"require(any(e[4] == b'/' for e in roots) == (flag == '1'),", r'require(True,'),
    ('parser: namespace after the read ignored', r"stayed = rc == '0' and value(after) == ns", r'stayed = True'),
    ('parser: duplicate ids and extra roots accepted', r' and len(set(ids)) == len(ids) and len(roots) == 1', ''),
    ('parser: orphan parents accepted', r'and all(e[1] in set(ids) for e in entries))', ')'),
    ('parser: restricted view counts as coverage', r"if flag == '1' and stayed:", r'if stayed:'),
    ('parser: covered namespace re-read expected', r'if ns in shell_cov:', r'if False:'),
    ('parser: process namespace not required', r"need(ns, f'process {pid}')", r'None'),
    ('parser: thread namespace not required', r"need(tns, f'thread {tid} of process {pid}')", r'None'),
    ('parser: nsfs references ignored', r"if e[5] == b'nsfs' and RE_NS.fullmatch", r'if False and RE_NS.fullmatch'),
    ('parser: namespace format not checked', r'require(ns is not None and RE_NS.fullmatch(ns),', r'require(ns is not None,'),
    ('parser: uncovered namespaces accepted', r"require(not missing, 'mount namespaces without", r"require(True, 'mount namespaces without"),
    ('parser: scan without any complete view accepted', r'require(covered and devs,', r'require(True,'),
    ('parser: process not proven gone accepted', r"require(gone_proof(grc, gtext, f'{proc}/{pid}/'),", r'require(True,'),
    ('parser: thread not proven gone accepted', r"require(gone_proof(grc, gtext, f'{proc}/{pid}/task/{tid}/'),", r'require(True,'),
    ('parser: task list without the pid accepted', r'and pid in tids,', r','),
    # transport, descriptor scan, device state, deploy re-check
    ('sh_listing: remote exit status ignored', r"require(lines[-2] == 'A01-RC 0',", r'require(True,'),
    ('sh_listing: sentinel ignored', r'require(len(lines) >= 2 and lines[-1].strip() == SENTINEL,', r'require(len(lines) >= 2,'),
    ('fd scan: end marker not required', r"require(body and re.fullmatch(r'A01-F [0-9]+', body[-1]),", r'require(body,'),
    ('fd scan: line count not checked', r'require(int(body[-1][6:]) == len(body) - 1,', r'require(True,'),
    ('fd scan: printf failure ignored', r'o() { printf \"$@\" || exit 97; c=$((c+1)); }', r'o() { printf \"$@\"; c=$((c+1)); }'),
    ('fd scan: unlistable task skipped without ENOENT', r'''o 'A01-ERR %s\\n' \"$1\"; };''', r'true; };'),
    ('fd scan: unknown target accepted', r"require(match, f'unexpected descriptor target", r"require(True, f'unexpected descriptor target"),
    ('device: stale scan state kept', 'self.exited_tasks, self.mount_namespaces = [], set()\n        nonce = secrets', 'nonce = secrets'),
    ('device: stale descriptor namespaces kept', 'self.fd_namespaces = set()\n        body', 'body'),
    ('idle: namespaces held by descriptors not checked', r'require(not loose,', r'require(True,'),
    # revision 2 classifier ('incomplete probe accepted' made specific: revision 3 has a second require(not missing,)
    ('incomplete probe accepted', r"require(not missing, f'process {pid}: incomplete probe", r"require(True, f'process {pid}: incomplete probe"),
] + [m for m in REV2_MUTANTS if m[0] in CLASSIFIER and m[0] != 'incomplete probe accepted']


def run(work):
    env = {'PATH': '/usr/bin:/bin', 'HOME': os.environ.get('HOME', '/root'), 'A01_REQUIRE_TOYBOX': '1',
           'A01_OFFLINE_TOOLS': os.environ.get('A01_OFFLINE_TOOLS', str(Path.home() / 'Galaxy-A01' / 'tools-offline'))}
    r = subprocess.run([sys.executable, '-B', '-m', 'unittest', '-f', *CLASSES], cwd=work, capture_output=True,
                       text=True, timeout=3000, env=env)
    tail = [ln for ln in r.stderr.splitlines() if ln.startswith(('Ran ', 'OK', 'FAILED'))]
    first = next((ln for ln in r.stderr.splitlines() if ln.startswith(('FAIL:', 'ERROR:'))), '')
    return r.returncode, ' / '.join(tail), first


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir()  # Use a new scratch directory. Preserve existing work.
    shutil.copytree(ROOT / 'scripts', work / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(ROOT / 'tests', work / 'tests', ignore=shutil.ignore_patterns('__pycache__', '*.log'))
    target = work / 'scripts' / 'flash_pair.py'
    original = target.read_bytes().decode()
    for name, old, _ in MUTANTS:
        count = original.count(old)
        if count != 1:
            sys.exit(f'mutant {name!r}: original text found {count} times')
    print(f'uid {os.getuid()}; classes: {", ".join(c.rsplit(".", 1)[1] for c in CLASSES)}', flush=True)
    rc, summary, _ = run(work)
    print(f'baseline: rc={rc} {summary}', flush=True)
    if rc != 0:
        sys.exit('baseline does not pass; mutation results would be meaningless')
    survived = []
    for name, old, new in MUTANTS:
        target.write_bytes(original.replace(old, new).encode())
        rc, summary, first = run(work)
        if rc == 0:
            survived.append(name)
        print(f"{'KILLED  ' if rc else 'SURVIVED'} {name}: {summary}; {first[:170]}", flush=True)
    target.write_bytes(original.encode())
    print(f'{len(MUTANTS)} mutants, {len(MUTANTS) - len(survived)} killed, {len(survived)} survived: {survived}')
    sys.exit(1 if survived else 0)


if __name__ == '__main__':
    main()
