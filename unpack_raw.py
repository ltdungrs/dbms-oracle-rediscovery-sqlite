# -*- coding: utf-8 -*-
"""Unpack the raw run folders: 02_experiments/raw/<folder>.tar.xz -> 02_experiments/raw/<folder>/ (and smoke.tar.xz -> smoke/),
then check every unpacked file against <folder>.files.sha256. Run from the repository root: python -I unpack_raw.py"""
import glob, hashlib, os, sys, tarfile
root = os.path.dirname(os.path.abspath(__file__)); bad = n = 0
for z in sorted(glob.glob(os.path.join(root, '02_experiments', 'raw', '*.tar.xz')) + glob.glob(os.path.join(root, '02_experiments', 'smoke.tar.xz'))):
    dst = z[:-7]; os.makedirs(dst, exist_ok=True)
    with tarfile.open(z, 'r:xz') as f:
        for m in f:
            if not m.isfile() or m.name.startswith(('/', '..')) or '/../' in m.name: continue
            p = os.path.join(dst, m.name); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as o: o.write(f.extractfile(m).read())
    for line in open(dst + '.files.sha256', encoding='utf-8'):
        if line.startswith('#') or not line.strip(): continue
        h, size, flag, h0, rel = line.rstrip('\n').split('  ', 4); n += 1
        if hashlib.sha256(open(os.path.join(dst, rel), 'rb').read()).hexdigest() != h:
            bad += 1; print('MISMATCH', os.path.relpath(os.path.join(dst, rel), root))
    print('unpacked', os.path.relpath(dst, root))
print('files checked: %d, mismatches: %d' % (n, bad)); sys.exit(1 if bad else 0)
