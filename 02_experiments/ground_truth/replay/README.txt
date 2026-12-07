F41 ground-truth replay check — 2026-12-02 (research-worker). GROUND-TRUTH VALIDATION ONLY: not campaign data, not the pilot.
What: every candidate's bugs.json 'test' (inputs/<dbms>/<id>.sql, one statement per line, scripts/build_replay_inputs.py) run in a
FRESH in-memory database on each of the 6 downloaded sqlite-jdbc jars (3.27.2.1, 3.28.0, 3.30.1, 3.31.1, 3.32.3.2, 3.34.0) and the
6 duckdb_jdbc jars (0.1.8 ... 0.2.3) by scripts/ReplayAll.java (Java 21 single-file, the jar is the only driver on the classpath,
1 JVM at a time, BELOW_NORMAL, 1 CPU). Raw per-statement outcomes: out/<jar>.jsonl (first line = engine version actually loaded;
last line = the low-priority wrapper's rc line). Comparison: scripts/compare_replay.py -> replay_results.csv +
compare_replay_stdout_2026-12-02.txt. Total replay wall ~25 s.
Verdict rule (pre-stated in compare_replay.py): REPLAY_DIFFERENTIAL = the outcome signature (all statements) on the buggy-candidate
jar differs from the fixed-candidate jar (version_map.csv). It does NOT check the direction (which side is the wrong result) nor
that the difference is the reported bug rather than an unrelated behaviour change; 3 differential rows have errors on the buggy jar
(version-mismatch risk). version_map.csv stays verified=False; a per-bug direction check against the expected result written in
the bug report is the next step.
First run invalid (fixed before results were used): ReplayAll.java failed to compile (escape slip), then duckdb_jdbc <= 0.2.3 threw
on Statement.setQueryTimeout for every statement; both fixed, all 12 jars re-run; only the final outputs are kept.
DuckDB note: 7 of 29 DuckDB tests give a different outcome on 0.1.8-0.2.0/0.2.1 than on 0.2.3 although the linked fix commits are
dated <= 2020-04-26 (before 0.1.8): possible incomplete fix, regression, or unrelated change — manual check needed; these are the
only DuckDB rows that could still yield bug-versions on Maven Central jars.
Direction check (2026-12-02, research-worker, VALIDATION ONLY): scripts/direction_check.py parses the reporter's '-- ...'
annotation in each bugs.json test (expected/actual, 'unexpected: ...', 'computes X rather than Y', 'only N rows instead of M',
or a bare observation made on the buggy version) and evaluates it on the buggy- vs fixed-candidate jar outcomes; rules are in
the script docstring. Per-bug evidence (every statement, both outcomes, parsed predicates, confirm/reverse flags):
direction_check.csv; counts: direction_check_stdout_2026-12-02.txt. Scope: the 51 SQLite REPLAY_DIFFERENTIAL pairs and the 7
DuckDB tests whose outcome changes between 0.1.8-0.2.1 and 0.2.3 (oldest differing jar vs 0.2.3). Only the test annotations
were used: no report page text is on disk for these bugs (no new downloads). One parser slip (an 'actual: X, expected: Y'
comment read in the wrong order) was found by inspecting the first output and fixed before the counts were used.
version_map.csv still verified=False: CONFIRMED means the reported wrong result reproduces on the buggy-candidate jar and is
gone on the fixed-candidate jar, not that the jar pair is the tightest bracket.
