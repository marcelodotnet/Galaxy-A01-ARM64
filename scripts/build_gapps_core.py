"""Build a super image that adds the NikGapps core subset from the patch manifest to /system/product.

Offline only: it never talks to a device and executes no installer scripts. Every input is checked
against the manifest by SHA-256, results go to a new output directory, and the output is verified by
full filesystem preservation checks, AVB hashtree verification and an LP round trip of both slots.

Run in an ext4 workspace (WSL) with Python 3.11+, e2fsprogs (debugfs, resize2fs, e2fsck, dumpe2fs),
simg2img/img2simg and the AOSP tools lpmake, lpdump, lpunpack and avbtool:

  python3 -I scripts/build_gapps_core.py --manifest patches/a01q-gapps-core-v0.2.0.json
      --overlay-apk /path/A01GmsConfigOverlay.apk --base-super /path/v0.1.0/super.raw
      --nikgapps /path/NikGapps-core-arm64-14-20260204-signed.zip --tools /path/to/aosp-tools
      --avb-key /path/to/private-integrity-key.pem --output /path/to/new-dir

Every check raises BuildError explicitly, so the script keeps verifying under python -O and -OO.
Use --record only to print the hashes of a new manifest revision; the default run compares the
system, super.raw and super.img hashes with the manifest.

The AVB key only seals the new system image for offline integrity checks; the device keeps its
current vbmeta. Google packages are inputs obtained by the operator and are never stored in Git.
"""
import argparse
import datetime
import hashlib
import io
import json
import math
import os
import re
import runpy
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ap = argparse.ArgumentParser(description='Build a super image with the NikGapps Core subset from the patch manifest.')
ap.add_argument('--manifest', required=True, type=Path)
ap.add_argument('--base-super', required=True, type=Path)
ap.add_argument('--nikgapps', required=True, type=Path)
ap.add_argument('--tools', required=True, type=Path)
ap.add_argument('--avb-key', required=True, type=Path)
ap.add_argument('--output', required=True, type=Path)
ap.add_argument('--overlay-apk', required=True, type=Path, help='output of scripts/build_gms_overlay.py')
ap.add_argument('--record', action='store_true', help='report the result hashes without comparing them to the manifest')
ARGS = ap.parse_args()
MANIFEST = json.loads(ARGS.manifest.read_text())
OUT = ARGS.output.resolve()
BIN = ARGS.tools.resolve()
AVB = BIN / 'avbtool'
KEY = ARGS.avb_key.resolve()
BASE_SUPER = ARGS.base_super.resolve()
BASE_SUPER_SHA = MANIFEST['base']['super_raw_sha256']
NIK_ZIP = ARGS.nikgapps.resolve()
NIK_SHA = MANIFEST['source']['sha256']
SUPER_SIZE = 3949985792
GROUP = 'qti_dynamic_partitions'
GROUP_CAP = 3945791488
LABEL = b'u:object_r:system_file:s0\x00'
STAMP = int(datetime.datetime(2026, 2, 4, 22, 41, tzinfo=datetime.timezone.utc).timestamp())
PARTS = ('system', 'vendor', 'product', 'odm')
# Manifest source "AppSet/Core/<inner>.zip!<entry>" -> (inner, entry, destination).
PLAN = [(f['source'], f['dest']) for f in MANIFEST['files']]
EXPECTED = {f['dest']: f['sha256'] for f in MANIFEST['files']}
PARENTS_TOUCHED = ['/system/product/priv-app', '/system/product/app', '/system/product/overlay', '/system/product/etc/permissions',
                   '/system/product/etc/sysconfig']
REPO = Path(__file__).resolve().parents[1]


class BuildError(Exception):
    """Raised when an input, intermediate or output fails verification."""


def require(condition, message):
    """Explicit check that, unlike assert, also runs under python -O and -OO."""
    if not condition:
        raise BuildError(str(message))


def run(args, log=None, check=True):
    # Fixed e2fsprogs clock: superblock write times are the only otherwise non-reproducible bytes.
    p = subprocess.run([str(a) for a in args], capture_output=True, text=True, env={**os.environ, 'E2FSPROGS_FAKE_TIME': str(STAMP)})
    if log:
        Path(log).write_text(p.stdout + p.stderr)
    if check:
        require(p.returncode == 0, (args, p.stdout[-2000:], p.stderr[-2000:]))
    return p


def sha(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def dbg(img, cmd, write=False):
    return run(['debugfs', *(['-w'] if write else []), '-R', cmd, img]).stdout


def fsinfo(img):
    t = run(['dumpe2fs', '-h', img]).stdout
    return {k: int(re.search('^' + k + r':\s+(\d+)', t, re.M)[1]) for k in ('Block count', 'Free blocks', 'Block size', 'Inode count', 'Free inodes')}


def tree_manifest(img, dest, name):
    """rdump the full filesystem; return {path: (kind, sha256|target)} and normalized stat text for every path."""
    root = dest / name
    root.mkdir()
    tops = [l.split()[-1] for l in dbg(img, 'ls -l /').splitlines() if l.strip()]
    for t in tops:
        if t not in ('.', '..'):
            run(['debugfs', '-R', f'rdump /{t} {root}', img])
    entries = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for n in dirnames + filenames:
            p = Path(dirpath) / n
            rel = '/' + str(p.relative_to(root))
            if p.is_symlink():
                entries[rel] = ('link', os.readlink(p))
            elif p.is_dir():
                entries[rel] = ('dir', None)
            else:
                entries[rel] = ('file', sha(p))
    rels = sorted(entries)
    cmds = dest / f'{name}.stat-commands'
    cmds.write_text(''.join(f'stat "{r}"\n' for r in rels))
    out = run(['debugfs', '-f', cmds, img]).stdout
    chunks = re.split(r'^debugfs: stat ', out, flags=re.M)[1:]
    require(len(chunks) == len(rels), (len(chunks), len(rels)))
    meta = {}
    for rel, chunk in zip(rels, chunks, strict=True):
        keep = []
        for line in chunk.splitlines()[1:]:
            if line.startswith(('Inode:', 'Generation:', 'User:', 'Links:', ' ctime:', ' atime:', ' mtime:', 'crtime:', 'Size of extra', '  ')):
                line = re.sub(r'^Inode: \d+', 'Inode: <n>', line)
                line = re.sub(r'Blockcount: \d+', 'Blockcount: <n>', line)
                keep.append(line)
        meta[rel] = '\n'.join(keep)
    shutil.rmtree(root)
    return entries, meta


def main():
    OUT.mkdir(mode=0o700)
    (OUT / 'logs').mkdir()
    (OUT / 'work').mkdir()
    report = {'name': 'v0.2.0-gapps-core', 'stamp_utc': STAMP}
    require(sha(BASE_SUPER) == BASE_SUPER_SHA, 'check failed: sha(BASE_SUPER) == BASE_SUPER_SHA')
    require(sha(NIK_ZIP) == NIK_SHA, 'check failed: sha(NIK_ZIP) == NIK_SHA')
    report['inputs'] = {'base_super_raw': {'path': str(BASE_SUPER), 'sha256': BASE_SUPER_SHA},
                        'nikgapps_zip': {'name': NIK_ZIP.name, 'bytes': NIK_ZIP.stat().st_size, 'sha256': NIK_SHA}}
    # 1. Extract base partitions from both LP slots; require identical payloads.
    base = {}
    for slot in (0, 1):
        d = OUT / 'work' / f'base-slot{slot}'
        d.mkdir()
        run([BIN / 'lpunpack', f'--slot={slot}', BASE_SUPER, d])
        base[slot] = {p: sha(d / f'{p}.img') for p in PARTS}
    require(base[0] == base[1], 'check failed: base[0] == base[1]')
    report['base_partitions_sha256'] = base[0]
    shutil.rmtree(OUT / 'work' / 'base-slot1')
    src = OUT / 'work' / 'base-slot0' / 'system.img'
    # 2. Stage payload files from the verified NikGapps zip (no installer scripts executed).
    stage = OUT / 'work' / 'stage'
    stage.mkdir()
    files = []
    with zipfile.ZipFile(NIK_ZIP) as outer:
        inner_cache = {}
        for source, dest in PLAN:
            if source.startswith('repo:'):
                data = (REPO / source.removeprefix('repo:')).read_bytes()
            elif source == 'local:overlay-apk':
                data = ARGS.overlay_apk.read_bytes()
            else:
                inner, entry = source.split('!')
                require(inner.startswith('AppSet/Core/') and inner.endswith('.zip'), f'unknown source {source}')
                if inner not in inner_cache:
                    inner_cache[inner] = outer.read(inner)
                with zipfile.ZipFile(io.BytesIO(inner_cache[inner])) as z:
                    data = z.read(entry)
            digest = hashlib.sha256(data).hexdigest()
            require(digest == EXPECTED[dest], f'manifest mismatch for {dest}: {digest}')
            local = stage / f'{len(files):02d}-{Path(dest).name}'
            local.write_bytes(data)
            files.append({'source': source, 'dest': dest, 'bytes': len(data), 'sha256': digest, 'local': str(local)})
    content = sum(f['bytes'] for f in files)
    new_dirs = []
    for d in sorted({str(Path(f['dest']).parent) for f in files}):
        parts = Path(d).parts
        for i in range(3, len(parts) + 1):
            p = '/' + '/'.join(parts[1:i])
            if p not in new_dirs and 'Inode:' not in dbg(src, f'stat {p}'):
                new_dirs.append(p)
    new_dirs.sort(key=lambda x: (x.count('/'), x))
    require(new_dirs == MANIFEST['new_directories'], new_dirs)
    report['new_dirs'] = new_dirs
    # 3. Baseline manifest of the untouched system filesystem.
    before_entries, before_meta = tree_manifest(src, OUT / 'work', 'before')
    # 4. Working copy: erase footer, grow filesystem.
    sysimg = OUT / 'work' / 'system.img'
    run(['cp', '--reflink=auto', '--sparse=always', src, sysimg])
    run([AVB, 'erase_footer', '--image', sysimg], OUT / 'logs/erase-footer.log')
    fs0 = fsinfo(sysimg)
    need_blocks = sum(math.ceil(f['bytes'] / 4096) for f in files) + len(new_dirs) + 64
    target = fs0['Block count'] + max(0, need_blocks - fs0['Free blocks'])
    run(['e2fsck', '-f', '-n', sysimg], OUT / 'logs/pre-resize.e2fsck.log')
    run(['resize2fs', sysimg, str(target)], OUT / 'logs/resize.log')
    fs1 = fsinfo(sysimg)
    if fs1['Free blocks'] < need_blocks:
        target += need_blocks - fs1['Free blocks']
        run(['resize2fs', sysimg, str(target)], OUT / 'logs/resize-2.log')
        fs1 = fsinfo(sysimg)
    require(fs1['Free blocks'] >= need_blocks, (fs1, need_blocks))
    # 5. Install directories and files with explicit metadata.
    label = OUT / 'work' / 'selinux-label'
    label.write_bytes(LABEL)
    parent_times = {p: re.findall(r'^\s*(ctime|atime|mtime|crtime): 0x([0-9a-f]+):([0-9a-f]+)', dbg(sysimg, f'stat {p}'), re.M) for p in PARENTS_TOUCHED}
    cmds = []
    for d in new_dirs:
        cmds += [f'mkdir {d}', f'set_inode_field {d} mode 040755', f'set_inode_field {d} uid 0', f'set_inode_field {d} gid 0',
                 f'ea_set -f {label} {d} security.selinux']
    for f in files:
        d = f['dest']
        cmds += [f'write {f["local"]} {d}', f'set_inode_field {d} mode 0100644', f'set_inode_field {d} uid 0', f'set_inode_field {d} gid 0',
                 f'ea_set -f {label} {d} security.selinux']
    for p in new_dirs + [f['dest'] for f in files]:
        for fld in ('ctime', 'atime', 'mtime', 'crtime'):
            cmds += [f'set_inode_field {p} {fld} 0x{STAMP:08x}', f'set_inode_field {p} {fld}_extra 0']
    for p, times in parent_times.items():
        for fld, hi, lo in times:
            cmds += [f'set_inode_field {p} {fld} 0x{hi}', f'set_inode_field {p} {fld}_extra 0x{lo}']
    script = OUT / 'work' / 'install.debugfs'
    script.write_text('\n'.join(cmds) + '\n')
    run(['debugfs', '-w', '-f', script, sysimg], OUT / 'logs/install.debugfs.log')
    # 6. Verify each installed object: content, mode, owner, label, times.
    verify = OUT / 'work' / 'verify'
    verify.mkdir()
    for i, f in enumerate(files):
        rb = verify / f'{i:02d}'
        dbg(sysimg, f'dump {f["dest"]} {rb}')
        require(sha(rb) == f['sha256'], f['dest'])
        rb.unlink()
        st = dbg(sysimg, f'stat {f["dest"]}')
        require(re.search(r'Type: regular\s+Mode:\s+0644', st) and re.search(r'User:\s+0\s+Group:\s+0', st), (f['dest'], st))
        require('security.selinux (26) = "u:object_r:system_file:s0\\000"' in st, (f['dest'], st))
        require(re.search(r'^ mtime: 0x%08x:00000000' % STAMP, st, re.M), st)
    for d in new_dirs:
        st = dbg(sysimg, f'stat {d}')
        require(re.search(r'Type: directory\s+Mode:\s+0755', st) and 'u:object_r:system_file:s0' in st, (d, st))
    run(['e2fsck', '-f', '-n', sysimg], OUT / 'logs/modified-system.e2fsck.log')
    fs2 = fsinfo(sysimg)
    # 7. Preservation: every pre-existing entry keeps content and metadata (touched parents: link count/size only).
    after_entries, after_meta = tree_manifest(sysimg, OUT / 'work', 'after')
    added = sorted(set(after_entries) - set(before_entries))
    removed = sorted(set(before_entries) - set(after_entries))
    require(not removed, removed[:5])
    expect = set(new_dirs) | {f['dest'] for f in files}
    require(set(added) == expect, set(added) ^ expect)
    changed_content = [p for p in before_entries if before_entries[p] != after_entries[p]]
    require(not changed_content, changed_content[:5])
    meta_diff = {}
    for p in before_meta:
        if before_meta[p] != after_meta[p]:
            meta_diff[p] = [l for l in after_meta[p].splitlines() if l not in before_meta[p].splitlines()]
    require(set(meta_diff) <= set(PARENTS_TOUCHED), sorted(set(meta_diff) - set(PARENTS_TOUCHED)))
    for p, lines in meta_diff.items():
        require(all(l.startswith(('Links:', 'User:', '(', 'EXTENTS')) or 'Size:' in l or l.startswith('  ') for l in lines), (p, lines))
    report['preservation'] = {'entries_before': len(before_entries), 'entries_after': len(after_entries), 'added': len(added),
                              'removed': 0, 'content_changed': 0, 'metadata_changed_parents': meta_diff}
    # 8. AVB hashtree footer with the same experimental key and salt as v0.1.0 (integrity only; vbmeta flags 3 on device).
    a = runpy.run_path(str(AVB))
    lib = a['Avb']()
    _, _, descs, _ = lib._parse_image(a['ImageHandler'](str(src), read_only=True))
    old, = [d for d in descs if isinstance(d, a['AvbHashtreeDescriptor'])]
    fsbytes = fs2['Block count'] * 4096
    part = math.ceil(fsbytes / 1048576) * 1048576
    while int(run([AVB, 'add_hashtree_footer', '--partition_size', part, '--hash_algorithm', 'sha256', '--do_not_generate_fec', '--calc_max_image_size']).stdout) < fsbytes:
        part += 1048576
    signed = OUT / 'system.img'
    run(['cp', '--reflink=auto', '--sparse=always', sysimg, signed])
    run([AVB, 'add_hashtree_footer', '--image', signed, '--partition_name', 'system', '--partition_size', part, '--hash_algorithm', 'sha256',
         '--algorithm', 'SHA256_RSA4096', '--key', KEY, '--do_not_generate_fec', '--salt', old.salt.hex()], OUT / 'logs/system-sign.log')
    run([AVB, 'verify_image', '--image', signed, '--key', KEY], OUT / 'logs/system-avb-verify.log')
    run([AVB, 'info_image', '--image', signed], OUT / 'logs/system-avb-info.log')
    # 9. Super: same geometry/group/slots as v0.1.0; vendor/product/odm byte-identical to the base.
    inputs = {'system': signed, **{p: OUT / 'work/base-slot0' / f'{p}.img' for p in ('vendor', 'product', 'odm')}}
    sizes = {p: inputs[p].stat().st_size for p in PARTS}
    total = sum(sizes.values())
    require(all(s % 4096 == 0 for s in sizes.values()) and total <= GROUP_CAP, 'check failed: all(s % 4096 == 0 for s in sizes.values()) and total <= GROUP_CAP')
    opts = []
    for p in PARTS:
        opts += [f'--partition={p}:readonly:{sizes[p]}:{GROUP}', f'--image={p}={inputs[p]}']
    sparse, raw = OUT / 'super.img', OUT / 'super.raw'
    run([BIN / 'lpmake', '--metadata-size=65536', '--metadata-slots=2', '--block-size=4096', f'--device=super:{SUPER_SIZE}:1048576:0',
         f'--group={GROUP}:{GROUP_CAP}', '--sparse', *opts, f'--output={sparse}'], OUT / 'logs/lpmake.log')
    run(['simg2img', sparse, raw])
    require(raw.stat().st_size == SUPER_SIZE, 'check failed: raw.stat().st_size == SUPER_SIZE')
    with open(BASE_SUPER, 'rb') as o, open(raw, 'rb') as n:
        o.seek(4096)
        n.seek(4096)
        geo = n.read(4096)
        require(o.read(4096) == geo == n.read(4096), 'LP geometry differs from base')
    want = {p: sha(inputs[p]) for p in PARTS}
    for slot in (0, 1):
        d = OUT / f'slot{slot}'
        d.mkdir()
        (d / 'lpdump.txt').write_text(run([BIN / 'lpdump', f'--slot={slot}', raw]).stdout)
        run([BIN / 'lpunpack', f'--slot={slot}', raw, d])
        for p in PARTS:
            require(sha(d / f'{p}.img') == want[p], (slot, p))
            run(['e2fsck', '-f', '-n', d / f'{p}.img'], d / f'{p}.e2fsck.log')
            (d / f'{p}.img').unlink()
    for p in ('vendor', 'product', 'odm'):
        require(want[p] == base[0][p], 'check failed: want[p] == base[0][p]')
    expect_result = MANIFEST['result']
    if not ARGS.record:
        require(want['system'] == expect_result['system_ext4_with_avb_sha256'], 'system image differs from the manifest')
        require(sha(raw) == expect_result['super_raw_sha256'], 'super.raw differs from the manifest')
        require(sha(sparse) == expect_result['super_sparse_sha256'], 'super.img differs from the manifest')
    rs, rt = OUT / 'work' / 'resparse.img', OUT / 'work' / 'roundtrip.raw'
    run(['img2simg', raw, rs, '4096'])
    run(['simg2img', rs, rt])
    require(sha(rt) == sha(raw), 'check failed: sha(rt) == sha(raw)')
    rt.unlink()
    rs.unlink()
    report.update({
        'files': [{k: v for k, v in f.items() if k != 'local'} for f in files],
        'content_bytes': content,
        'fs': {'before': fs0, 'grown': fs1, 'after_install': fs2},
        'system_partition_bytes': {'before': src.stat().st_size, 'after': part, 'growth': part - src.stat().st_size},
        'avb': {'salt': old.salt.hex(), 'verify_image': 'ok'},
        'super': {'partition_sizes': sizes, 'logical_bytes': total, 'group_headroom_bytes': GROUP_CAP - total,
                  'partition_sha256': want, 'raw_sha256': sha(raw), 'raw_bytes': raw.stat().st_size,
                  'sparse_sha256': sha(sparse), 'sparse_bytes': sparse.stat().st_size,
                  'slots_verified': [0, 1], 'geometry_identical_to_base': True, 'sparse_roundtrip': True,
                  'vendor_product_odm_identical_to_base': True},
    })
    (OUT / 'VALIDATION.json').write_text(json.dumps(report, indent=2) + '\n')
    # SHA256SUMS lists only the deliverables, so `sha256sum -c SHA256SUMS` works in the delivery folder.
    (OUT / 'SHA256SUMS').write_text(f"{report['super']['sparse_sha256']}  super.img\n{report['super']['raw_sha256']}  super.raw\n")
    (OUT / 'SYSTEM.SHA256').write_text(f"{sha(signed)}  system.img\n")
    shutil.rmtree(OUT / 'work' / 'stage')
    print(json.dumps({k: report[k] for k in ('content_bytes', 'fs', 'system_partition_bytes', 'preservation')}, indent=1))
    print(json.dumps(report['super'], indent=1))


if __name__ == '__main__':
    try:
        main()
    except BuildError as exc:
        sys.exit(f'STOP: {exc}')
