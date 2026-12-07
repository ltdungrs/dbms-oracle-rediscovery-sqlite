# -*- coding: utf-8 -*-
"""Re-create the third-party test-case files that this package does not redistribute.

The bug list of the SQLancer project (https://github.com/sqlancer/bugs, file bugs.json) carries no licence, so its text
(bug titles, test cases) is not copied here. This script downloads bugs.json at the commit used by the study, checks its
SHA256, and regenerates
  02_experiments/ground_truth/replay/inputs/<dbms>/<id>.sql   (one statement per line, as build_replay_inputs.py writes them)
  02_experiments/builds/v_inputs/<id>.sql                     (copies of the SQLite inputs of the units listed in OMITTED_FILES.tsv)
and compares every regenerated file with the SHA256 recorded in OMITTED_FILES.tsv. With --titles it also puts the bug titles
back into ground_truth/candidates.csv and exclusions.csv (column "title", row key "source_index").
Run from the repository root: python -I refetch_third_party.py [--bugs-json LOCAL_COPY] [--titles]"""
import csv, hashlib, io, json, os, sys, urllib.request
URL = 'https://raw.githubusercontent.com/sqlancer/bugs/7a1e9edcaa63b04408c96b12777141485da3c714/bugs.json'
SHA = 'a8f9782de51909ce89f0ff5ae5a80f65a073bc7e24ea1ec932d553bd280e6e53'
root = os.path.dirname(os.path.abspath(__file__)); gt = os.path.join(root, '02_experiments', 'ground_truth')
if '--bugs-json' in sys.argv:
    raw = open(sys.argv[sys.argv.index('--bugs-json') + 1], 'rb').read()
else:
    raw = urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': 'replication-package'}), timeout=60).read()
if hashlib.sha256(raw).hexdigest() != SHA: sys.exit('bugs.json SHA256 differs from the pinned copy')
bugs = json.loads(raw.decode('utf-8'))
want = {}
for r in csv.DictReader(open(os.path.join(root, 'OMITTED_FILES.tsv'), encoding='utf-8'), delimiter='\t'):
    want[r['path']] = r['sha256']
made = {}
for r in csv.DictReader(open(os.path.join(gt, 'candidates.csv'), encoding='utf-8', newline='')):
    e = bugs[int(r['source_index'])]
    test = e['test'] if isinstance(e['test'], list) else [e['test']]
    stmts = [s.replace('\r', ' ').replace('\n', ' ').strip() for s in test if s and s.strip()]
    b = ('\n'.join(stmts) + '\n').encode('utf-8')
    made['02_experiments/ground_truth/replay/inputs/%s/%s.sql' % (r['dbms'].lower(), r['id'])] = b
    if r['dbms'].lower() == 'sqlite': made['02_experiments/builds/v_inputs/%s.sql' % r['id']] = b
ok = bad = 0
for p, b in sorted(made.items()):
    if p not in want: continue
    d = os.path.join(root, p); os.makedirs(os.path.dirname(d), exist_ok=True); open(d, 'wb').write(b)
    if hashlib.sha256(b).hexdigest() == want[p]: ok += 1
    else: bad += 1; print('DIFFERENT from the recorded SHA256:', p)
missing = [p for p in want if p.endswith('.sql') and '/dbms2/' not in p and p not in made]   # dbms2/ is omitted for another reason
print('regenerated: %d identical, %d different; listed .sql files not regenerated: %d' % (ok, bad, len(missing)))
if '--titles' in sys.argv:
    for f in ('candidates.csv', 'exclusions.csv'):
        p = os.path.join(gt, f); rows = list(csv.reader(open(p, encoding='utf-8', newline='')))
        i, j = rows[0].index('title'), rows[0].index('source_index')
        for r in rows[1:]: r[i] = bugs[int(r[j])].get('title', r[i])
        s = io.StringIO(newline=''); csv.writer(s, lineterminator='\n').writerows(rows); open(p, 'w', encoding='utf-8', newline='').write(s.getvalue())
        print('titles restored in', f)
sys.exit(1 if bad or missing else 0)
