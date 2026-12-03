#!/usr/bin/env python3
"""Stand-in for `adb` used by the transport tests: runs the installer's remote commands locally.

Invocation (as AdbDevice does): fake_adb.py -s SERIAL {shell CMD | exec-in CMD | exec-out CMD | get-state}
Environment:
  FAKE_ROOT      directory that stands for the device root; /dev/block/, /tmp/ and the drop_caches
                 file are mapped into it (the command text is otherwise executed unchanged by bash).
  FAKE_FRAGMENT  "1" to forward exec-in stdin in random small pieces (1..8191 bytes, with flushes and
                 occasional pauses), i.e. the short reads a USB/adb stream can produce.
  FAKE_TRUNCATE  forward only this many bytes of stdin, then close it (lost transport).
  FAKE_EXIT      exit code to return for exec-in after the remote command finished (local adb failure).
The remote side runs under bash with the same pipeline (set -o pipefail; head -c | tee | sha256sum);
on the device it is mksh + toybox 0.8.4, which this cannot reproduce byte for byte.
"""
import os, random, subprocess, sys, time

root = os.environ['FAKE_ROOT']


def rewrite(cmd):
    # placeholders first: FAKE_ROOT itself may live under /tmp
    cmd = cmd.replace('/proc/sys/vm/drop_caches', '\x01DROP').replace('/dev/block/', '\x01DEV').replace('/tmp/', '\x01TMP')
    cmd = cmd.replace('\x01DROP', f'{root}/drop_caches').replace('\x01DEV', f'{root}/dev/block/').replace('\x01TMP', f'{root}/tmp/')
    # blockdev --flushbufs on a regular file: accepted (the data is in the page cache of the file).
    return 'blockdev(){ if [ "$1" = --flushbufs ]; then return 0; fi; command blockdev "$@"; }; ' + cmd


def main():
    args = sys.argv[1:]
    if args[:1] == ['-s']:
        args = args[2:]
    verb, rest = args[0], args[1:]
    if verb == 'get-state':
        print('recovery')
        return 0
    cmd = rewrite(' '.join(rest))
    if verb in ('shell', 'exec-out'):
        return subprocess.run(['bash', '-c', cmd]).returncode
    if verb == 'exec-in':
        p = subprocess.Popen(['bash', '-c', cmd], stdin=subprocess.PIPE)
        rnd = random.Random(1234)
        limit = int(os.environ.get('FAKE_TRUNCATE', '-1'))
        sent = 0
        src = sys.stdin.buffer
        while True:
            n = rnd.randint(1, 8191) if os.environ.get('FAKE_FRAGMENT') == '1' else 1 << 20
            chunk = src.read1(n) if hasattr(src, 'read1') else src.read(n)
            if not chunk:
                break
            if limit >= 0:
                chunk = chunk[:max(0, limit - sent)]
            if chunk:
                p.stdin.write(chunk)
                p.stdin.flush()
                sent += len(chunk)
                if os.environ.get('FAKE_FRAGMENT') == '1' and rnd.random() < 0.01:
                    time.sleep(0.002)
            if limit >= 0 and sent >= limit:
                break
        p.stdin.close()
        while src.read(1 << 20):  # drain the rest so the sender is not blocked
            pass
        rc = p.wait()
        return int(os.environ.get('FAKE_EXIT', rc))
    return 2


if __name__ == '__main__':
    sys.exit(main())
