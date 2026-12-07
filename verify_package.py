# -*- coding: utf-8 -*-
"""Check every file of this repository against SHA256SUMS.txt. Run from the repository root: python -I verify_package.py"""
import hashlib, os, sys
root = os.path.dirname(os.path.abspath(__file__)); bad = n = 0
for line in open(os.path.join(root, 'SHA256SUMS.txt'), encoding='utf-8'):
    h, rel = line.rstrip('\n').split('  ', 1); n += 1
    p = os.path.join(root, rel)
    if not os.path.isfile(p) or hashlib.sha256(open(p, 'rb').read()).hexdigest() != h:
        bad += 1; print('MISMATCH or missing:', rel)
print('files checked: %d, mismatches: %d' % (n, bad)); sys.exit(1 if bad else 0)
