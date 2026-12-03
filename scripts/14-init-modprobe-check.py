#!/usr/bin/env python3
"""Check vendor module loading the way init will drive it, offline, from a vendor.img.

For every `/vendor/bin/modprobe` command in /etc/init/*.rc and /etc/init/hw/*.rc:
  * every named module must exist in /lib/modules/modules.dep;
  * loading is simulated with the toybox model reported by the Codex review: for each
    requested module, the flattened modules.dep list is loaded in REVERSE order, then the
    module itself; modules already loaded are skipped;
  * each load must find every module of its .modinfo `depends=` already loaded.
The init commands are simulated in file order starting from zero modules, and every module
of modules.load is also simulated ALONE from zero modules ("isolated load").
Static evidence only: it does not execute toybox and does not prove the runtime result.

Usage: 14-init-modprobe-check.py <vendor.img> [--json out.json]
"""
import json, shlex, struct, subprocess, sys, tempfile
from pathlib import Path

ENV = {'E2FSPROGS_FAKE_TIME': '1199145600', 'TZ': 'UTC', 'LC_ALL': 'C', 'PATH': '/usr/sbin:/usr/bin:/sbin:/bin'}


def dbg(img, req):
    return subprocess.run(['debugfs', '-R', req, img], capture_output=True, text=True, env=ENV, check=True).stdout


def modinfo(blob):
    """(internal module name, depends= list); depends= uses internal names, not file names."""
    shoff, = struct.unpack_from('<Q', blob, 0x28)
    es, n, si = struct.unpack_from('<HHH', blob, 0x3a)
    H = [struct.unpack_from('<IIQQQQII', blob, shoff + i * es) for i in range(n)]
    so = H[si][4]
    sec = {blob[so + h[0]:blob.index(b'\0', so + h[0])]: blob[h[4]:h[4] + h[5]] for h in H}
    name = sec[b'.gnu.linkonce.this_module'][0x18:0x18 + 56].split(b'\0')[0].decode()
    dep = []
    for x in sec.get(b'.modinfo', b'').split(b'\0'):
        if x.startswith(b'depends='):
            dep = [d for d in x[8:].decode().split(',') if d]
    return name, dep


def main():
    img = sys.argv[1]
    out_json = sys.argv[sys.argv.index('--json') + 1] if '--json' in sys.argv else None
    deps = {}
    for line in dbg(img, 'cat /lib/modules/modules.dep').splitlines():
        if ':' in line:
            k, _, v = line.partition(':')
            deps[Path(k).stem] = [Path(x).stem for x in v.split()]
    load = [Path(x).stem for x in dbg(img, 'cat /lib/modules/modules.load').split()]
    need, internal, rcs = {}, {}, {}
    with tempfile.TemporaryDirectory() as t:
        for m in deps:
            dbg(img, f'dump /lib/modules/{m}.ko {t}/{m}.ko')
            internal[m], need[m] = modinfo(Path(t, f'{m}.ko').read_bytes())
    for d in ('/etc/init', '/etc/init/hw'):
        for line in dbg(img, f'ls -p {d}').splitlines():
            parts = line.strip().strip('/').split('/')  # inode/mode/uid/gid/name/size
            if len(parts) >= 5 and parts[4].endswith('.rc') and parts[1].startswith('100'):
                rcs[f'{d}/{parts[4]}'] = dbg(img, f'cat {d}/{parts[4]}')
    if not rcs:
        raise SystemExit('no init .rc file was read; the check cannot be trusted')
    canon = {m.replace('-', '_'): m for m in deps}

    def probe(mod, loaded, problems, where):
        """loaded holds internal module names, as the kernel sees them."""
        m = canon.get(mod.replace('-', '_'))
        if m is None:
            problems.append(dict(where=where, module=mod, error='not in modules.dep'))
            return
        for x in list(reversed(deps[m])) + [m]:
            if internal[x] in loaded:
                continue
            missing = [d for d in need[x] if d not in loaded]
            if missing:
                problems.append(dict(where=where, module=mod, loading=x, missing=missing))
            loaded.add(internal[x])

    commands, problems_init, loaded = [], [], set()
    for path, text in sorted(rcs.items()):
        for n, line in enumerate(text.splitlines(), 1):
            if '/vendor/bin/modprobe' not in line or line.lstrip().startswith('#'):
                continue
            argv = shlex.split(line[line.index('/vendor/bin/modprobe'):])
            if '-r' in argv:
                continue
            names, skip = [], False
            for a in argv[1:]:
                if skip:
                    skip = False
                elif a == '-d':
                    skip = True
                elif not a.startswith('-') and '=' not in a:
                    names.append(a)
            if '-a' not in argv:
                names = names[:1]  # without -a only the first word names a module
            commands.append(dict(file=path, line=n, modules=names))
            for mod in names:
                probe(mod, loaded, problems_init, f'{path}:{n}')
    isolated = {}
    for m in load:
        p = []
        probe(m, set(), p, 'isolated')
        if p:
            isolated[m] = p
    result = dict(image=img, rc_files=sorted(rcs), commands=commands, init_sequence_problems=problems_init,
                  isolated_problems=isolated, isolated_checked=len(load), modules_in_dep=len(deps))
    if out_json:
        Path(out_json).write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(rc_files=len(rcs), commands=len(commands), init_sequence_problems=problems_init,
                          isolated_checked=len(load), isolated_with_problems=sorted(isolated)), indent=2))
    sys.exit(1 if problems_init or isolated else 0)


if __name__ == '__main__':
    main()
