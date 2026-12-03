"""Build and sign the static framework overlay in overlays/A01GmsConfigOverlay.

Offline only. Run in WSL or Linux with the AOSP aapt2 and zipalign binaries, framework-res.apk
extracted from the target system image, apksigner, and Java. The signing key and certificate are
private local files; never commit them. Every check uses explicit exceptions and stays active
under `python -O`.

  python3 -I scripts/build_gms_overlay.py --aapt2 /path/aapt2 --zipalign /path/zipalign \\
      --framework-res /path/framework-res.apk --java java --apksigner-cp /path/apksigner.jar --apksigner-cp /path/apksig.jar \\
      --key /private/overlay.pk8 --cert /private/overlay.x509.pem --output /path/new-dir
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'overlays' / 'A01GmsConfigOverlay'
NAME = 'A01GmsConfigOverlay'


class BuildError(Exception):
    """Raised when a build input or output fails verification."""


def require(condition, message):
    if not condition:
        raise BuildError(message)


def run(args, cwd=None):
    proc = subprocess.run([str(a) for a in args], capture_output=True, text=True, cwd=cwd)
    require(proc.returncode == 0, f'command failed: {args[0]}: {proc.stderr.strip()[-1500:]}')
    return proc.stdout


def windows_path(path):
    return run(['wslpath', '-w', path]).strip()


def expected_resources():
    """Return {type/name: value} declared by the overlay source."""
    root = ET.parse(SOURCE / 'res' / 'values' / 'config.xml').getroot()
    out = {}
    for node in root:
        kind = {'string-array': 'array', 'string': 'string', 'bool': 'bool'}[node.tag]
        value = [i.text or '' for i in node.findall('item')] if node.tag == 'string-array' else (node.text or '')
        out[f'{kind}/{node.get("name")}'] = value
    return out


def main():
    ap = argparse.ArgumentParser(description='Build and sign the static A01 Google Play framework overlay.')
    for opt in ('--aapt2', '--zipalign', '--framework-res', '--key', '--cert', '--output'):
        ap.add_argument(opt, required=True, type=Path)
    ap.add_argument('--apksigner-cp', required=True, type=Path, action='append', help='apksigner and apksig jars')
    ap.add_argument('--java', default='java')
    args = ap.parse_args()
    out = args.output.resolve()
    require(not out.exists(), f'output exists: {out}')
    out.mkdir(mode=0o700)
    work = out / 'work'
    work.mkdir()
    framework = sorted(set(re.findall(r'resource 0x01[0-9a-f]{6} ([a-z]+/[A-Za-z0-9_]+)', run([args.aapt2, 'dump', 'resources', args.framework_res]))))
    wanted = expected_resources()
    missing = sorted(set(wanted) - set(framework))
    require(not missing, f'resources absent from framework-res: {missing}')
    compiled = work / 'compiled.zip'
    run([args.aapt2, 'compile', '--dir', SOURCE / 'res', '-o', compiled])
    unsigned = work / 'unsigned.apk'
    run([args.aapt2, 'link', '-I', args.framework_res, '--manifest', SOURCE / 'AndroidManifest.xml',
         '--min-sdk-version', '34', '--target-sdk-version', '34', '-o', unsigned, compiled])
    aligned = work / 'aligned.apk'
    run([args.zipalign, '-p', '-f', '4', unsigned, aligned])
    signed = out / f'{NAME}.apk'
    on_windows = str(args.java).lower().endswith('.exe')
    convert = windows_path if on_windows else str
    classpath = (';' if on_windows else ':').join(convert(p) for p in args.apksigner_cp)
    java_args = [args.java, '-cp', classpath, 'com.android.apksigner.ApkSignerTool']
    key, cert, dest, src = (convert(p) for p in (args.key, args.cert, signed, aligned))
    run([*java_args, 'sign', '--key', key, '--cert', cert, '--min-sdk-version', '34',
         '--v1-signing-enabled', 'false', '--v2-signing-enabled', 'true', '--v3-signing-enabled', 'true',
         '--out', dest, src])
    verify = run([*java_args, 'verify', '--min-sdk-version', '34', '--print-certs', dest])
    require('Signer #1 certificate SHA-256 digest' in verify, 'signature verification produced no signer')
    dump = run([args.aapt2, 'dump', 'resources', signed])
    built = sorted(set(re.findall(r'resource 0x7f[0-9a-f]{6} ([a-z]+/[A-Za-z0-9_]+)', dump)))
    require(built == sorted(wanted), f'overlay resources differ from source: {built}')
    tree = run([args.aapt2, 'dump', 'xmltree', '--file', 'AndroidManifest.xml', signed])
    require('targetPackage' in tree and '"android"' in tree and 'isStatic' in tree, 'overlay manifest lacks static target android')
    digest = hashlib.sha256(signed.read_bytes()).hexdigest()
    cert_line = next(l for l in verify.splitlines() if 'certificate SHA-256 digest' in l)
    report = {'apk': signed.name, 'bytes': signed.stat().st_size, 'sha256': digest,
              'signer_sha256': cert_line.rsplit(' ', 1)[-1], 'resources': wanted,
              'framework_res_sha256': hashlib.sha256(args.framework_res.read_bytes()).hexdigest()}
    (out / 'overlay-build.json').write_text(json.dumps(report, indent=2) + '\n')
    shutil.rmtree(work)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    try:
        main()
    except BuildError as exc:
        sys.exit(f'STOP: {exc}')
