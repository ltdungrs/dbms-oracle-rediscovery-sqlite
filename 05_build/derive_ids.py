# -*- coding: utf-8 -*-
# derive_ids.py - aggregates that the prose needs and that 03_derived/full_dv4/metrics.json does not hold as single ids.
# Every value is computed here from committed files; nothing is typed. Output: 04_manuscript/derived_metrics.json
# ({id: {value, formula, source_file}}; ids start with "derived."), read by build_all.py next to metrics.json.
# Sources: 03_derived/full_dv4/metrics.json (counts over cells / units / pair-units / matcher verdicts / flags),
#          02_experiments/builds/validation_gates.json (ground-truth gates V0-V2), 02_experiments/ground_truth/candidates.csv,
#          02_experiments/ground_truth/replay/direction_check.csv (release-level replay verdicts).
# Run: python -I 05_build/derive_ids.py   (prints every id and value)
import csv, json, os, re

H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(H)
MJ = '03_derived/full_dv4/metrics.json'; VG = '02_experiments/builds/validation_gates.json'
CC = '02_experiments/ground_truth/candidates.csv'; DC = '02_experiments/ground_truth/replay/direction_check.csv'
M = json.load(open(os.path.join(R, MJ), encoding='utf-8'))['metrics']
V = json.load(open(os.path.join(R, VG), encoding='utf-8'))
out = {}


def put(k, v, formula, src):
    out['derived.' + k] = dict(value=v, formula=formula, source_file=src)


for ds in ('primary', 'sens_orig'):
    ev = {k: r['value'] for k, r in M.items() if re.match(r'^%s\.cell\..*\.events$' % ds, k)}
    put(ds + '.events_total', sum(ev.values()), 'sum of %s.cell.*.events' % ds, MJ)
    if ds != 'primary': continue
    app = {k: M[k]['applicability'] == 'APPLICABLE' for k in ev}
    units = sorted(set(k.split('.')[2] for k in ev))
    per_unit = {u: sum(v for k, v in ev.items() if k.split('.')[2] == u) for u in units}
    put('primary.cells_with_events', sum(v > 0 for v in ev.values()), 'count of primary.cell.*.events > 0', MJ)
    put('primary.cells_without_events', sum(v == 0 for v in ev.values()), 'count of primary.cell.*.events == 0', MJ)
    put('primary.units', len(units), 'distinct units in primary.cell.*', MJ)
    put('primary.units_with_events', sum(v > 0 for v in per_unit.values()), 'units with >= 1 event in any oracle', MJ)
    put('primary.units_without_events', sum(v == 0 for v in per_unit.values()), 'units with 0 events in every oracle', MJ)
    put('primary.applicable_cells', sum(app.values()), 'cells with applicability APPLICABLE', MJ)
    put('primary.not_applicable_cells', sum(not a for a in app.values()), 'cells with applicability NOT-APPLICABLE', MJ)
    put('primary.applicable_cells_without_events', sum(app[k] and ev[k] == 0 for k in ev), 'APPLICABLE cells with 0 events', MJ)
    put('primary.not_applicable_cells_with_events', sum((not app[k]) and ev[k] > 0 for k in ev), 'NOT-APPLICABLE cells with >= 1 event', MJ)
    top2 = sorted(per_unit.values(), reverse=True)[:2]
    put('primary.events_in_two_top_units', sum(top2), 'events in the two units with the most events', MJ)
    put('primary.max_events_in_a_cell', max(ev.values()), 'max of primary.cell.*.events', MJ)
    put('primary.cells_with_one_event', sum(v == 1 for v in ev.values()), 'count of primary.cell.*.events == 1', MJ)
    # pair-units
    pu = {k: r for k, r in M.items() if re.match(r'^primary\.pair\..*\.rmst_diff_s$', k)}

    def both_app(k):
        _, _, pair, unit, _ = k.split('.')
        o1, o2 = pair.split('_vs_')
        return app['primary.cell.%s.%s.events' % (unit, o1)] and app['primary.cell.%s.%s.events' % (unit, o2)]
    put('primary.pair_units_applicable', sum(both_app(k) for k in pu), 'pair-units with both cells APPLICABLE', MJ)
    put('primary.pair_units_comparable', sum(r['comparable_DV4_1a'] for r in pu.values()), 'pair-units comparable (both applicable, >= 1 event each)', MJ)
    put('primary.pair_units_significant_applicable', sum(both_app(k) and r['significant_sign'] != 0 for k, r in pu.items()),
        'applicable pair-units whose 95% bootstrap CI of the RMST difference excludes 0', MJ)
    put('primary.pair_units_significant_comparable', sum(r['comparable_DV4_1a'] and r['significant_sign'] != 0 for r in pu.values()),
        'comparable pair-units with a significant order', MJ)
    lr = {k: r for k, r in M.items() if k.startswith('primary.logrank.applicable.')}
    put('primary.logrank_units_computable', sum(isinstance(r['value'], float) for r in lr.values()), 'units with a computable log-rank test (applicable cells)', MJ)
    put('primary.logrank_units_holm_below_005', sum(isinstance(r['value'], float) and r['p_holm'] < 0.05 for r in lr.values()),
        'units with Holm-adjusted log-rank p < 0.05 (applicable cells)', MJ)
    put('primary.max_comparable_units_per_pair', max(M['primary.hr1.pair.' + p]['value']['comparable_units'] for p in
                                                      ('NoREC_vs_TLP-WHERE', 'NoREC_vs_TLP-AGGREGATE', 'TLP-WHERE_vs_TLP-AGGREGATE')),
        'max over the three oracle pairs of comparable_units', MJ)

put('design.runs_total', M['design.runs_original']['value'] + M['design.runs_rerun1']['value'], 'design.runs_original + design.runs_rerun1', MJ)
put('design.runs_per_cell', M['design.runs_original']['value'] // M['design.cells']['value'], 'design.runs_original / design.cells', MJ)
put('flags.rerun_not_flagged_again', M['design.runs_rerun1']['value'] - M['flags.rerun_flagged_again']['value'], 'design.runs_rerun1 - flags.rerun_flagged_again', MJ)
ct = M['flags.orig_vs_rerun_event_crosstab']['value']
put('flags.reruns_changing_event_status', sum(v for k, v in ct.items() if k.split(' / ')[0][-1] != k.split(' / ')[1][-1]),
    'flagged originals whose re-run has a different event status', MJ)
vd = M['matcher.buglog_verdicts_all_runs']['value']; tot = sum(vd.values())
put('matcher.verdicts_total', tot, 'sum of matcher.buglog_verdicts_all_runs', MJ)
put('matcher.matched_share', vd['MATCHED'] / tot, 'MATCHED / all judged bug logs', MJ)
put('matcher.not_fixed_share', vd['NOT_FIXED'] / tot, 'NOT_FIXED / all judged bug logs', MJ)
put('matcher.non_matched', tot - vd['MATCHED'], 'judged bug logs that are not MATCHED', MJ)
infl = M['expl.events_by_inflight_at_admission']['value']
put('expl.runs_admitted_below_three_inflight', sum(v['runs'] for k, v in infl.items() if int(k) < 3), 'runs (originals and repeats) admitted with fewer than 3 other runs in flight', MJ)
put('expl.runs_with_inflight_record', sum(v['runs'] for v in infl.values()), 'runs (originals and repeats) whose DONE record holds inflight_at_admission (driver after DV4-OPS-1)', MJ)

# ground truth (gates V0-V2 on per-check-in builds)
put('gt.builds_loaded', sum(bool(x) for x in V['source_id_check'].values()), 'check-in builds whose source id was read back from the loaded library', VG)
put('gt.v0_releases', len(V['V0']) - 1, 'release check-ins rebuilt for the toolchain-fidelity gate', VG)
put('gt.v0_tests', V['V0']['3.28.0']['tests'], 'distinct known tests of the release-confirmed SQLite entries, replayed per release build', VG)
put('gt.v0_mismatches', sum(len(V['V0'][k]['mismatched']) for k in V['V0'] if k != 'pass'), 'tests whose outcome differs from the release jar', VG)
put('gt.v1_pairs_checked', len(V['V1']['per_pair']), 'parent/fix check-in pairs replayed', VG)
put('gt.v1_units_admitted', len(V['V1']['admitted']), 'identity units admitted (test CONFIRMED on its parent/fix pair)', VG)
put('gt.v2_checks', V['V2']['off_diagonal'], 'off-diagonal test x pair checks', VG)
put('gt.v2_false_matches', V['V2']['false_matches'], 'off-diagonal CONFIRMED verdicts', VG)
put('gt.v2_wilson_upper', V['V2']['wilson95'][1], 'upper bound of the Wilson 95% interval of the false-match rate', VG)
put('gt.units_after_merge', len(V['admitted_after_merge']), 'identity units after the V2 merges', VG)
rows = list(csv.DictReader(open(os.path.join(R, CC), encoding='utf-8')))
put('gt.candidates_total', len(rows), 'rows of candidates.csv (fixed logic-oracle bugs, SQLite and DuckDB)', CC)
for d in ('SQLite', 'DuckDB'):
    put('gt.candidates_' + d.lower(), sum(r['dbms'] == d for r in rows), 'rows of candidates.csv with dbms == ' + d, CC)
dc = list(csv.DictReader(open(os.path.join(R, DC), encoding='utf-8')))
put('gt.duckdb_replay_confirmed', sum(r['dbms'] == 'DuckDB' and r['verdict'] == 'CONFIRMED' for r in dc), 'DuckDB replay verdicts CONFIRMED', DC)
put('gt.duckdb_replay_rows', sum(r['dbms'] == 'DuckDB' for r in dc), 'DuckDB tests whose outcome differs between the two jars', DC)
sq = [r for r in dc if r['dbms'] == 'SQLite' and r['verdict'] == 'CONFIRMED' and r['oracle'] != 'PQS']
put('gt.sqlite_release_confirmed_non_pqs', len(sq), 'SQLite non-PQS replay verdicts CONFIRMED on release jars', DC)
put('gt.sqlite_release_confirmed_norec', sum(r['oracle'] == 'NoREC' for r in sq), 'of which reported by NoREC', DC)
put('gt.sqlite_release_confirmed_tlp', sum(r['oracle'] != 'NoREC' for r in sq), 'of which reported by a TLP oracle', DC)

for ds in ('primary', 'sens_orig'):
    for sc in ('applicable_text', 'all_text', 'applicable', 'all'):
        r = M['%s.hr2.%s.P_disagree_1' % (ds, sc)]
        put('%s.hr2.%s.units_n' % (ds, sc), len(r['units']), 'number of units behind %s.hr2.%s.P_disagree_1' % (ds, sc), MJ)

json.dump(out, open(os.path.join(R, '04_manuscript', 'derived_metrics.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
for k, r in out.items(): print('%-52s %s' % (k, r['value']))
print('DERIVED_IDS', len(out))
