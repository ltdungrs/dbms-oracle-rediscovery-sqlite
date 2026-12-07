F41 ground truth — state on 2026-12-01 (research-worker prep, no experimental data collected)

BLOCKER: the input named in the task, experiment_data/feature_043_sql_equivalence/external_data/real_bugs/bugs_fetched_2026-11-11.json
(sha256 011646c5...fb9c9, 3594 bytes), is NOT the sqlancer/bugs list. It is a 9-entry hand-collected list (MySQL, SQLite
NoREC paper listings, CockroachDB, MariaDB, DuckDB issue 7278) with schema {note, bugs, counts}. No copy of the 499-entry
sqlancer/bugs bugs.json exists in specs_learning/ (find -iname '*bugs*.json'); the producer's r3 counts were computed on a
copy fetched 2026-12-01 that was never saved. curate_ground_truth.py therefore stopped with SCHEMA MISMATCH (exit 2,
curate_stdout_2026-12-01.txt) and candidates.csv was NOT written. Fetching bugs.json (a dataset) is held for user approval.

Reconciliation with the producer's "122" (reconcile_122_stdout_2026-12-01.txt, from the producer's logged counters only):
  - 2 of the 122 are oracle 'hang' (SQLite), not logic oracles -> 120 logic-oracle entries under the producer's filter.
  - The producer's filter admits 'fixed (in documentation)' (SQLite PQS: 43 fixed + 5 doc) and 1 other non-exact SQLite NoREC
    status -> with status == 'fixed' exactly the count is <= 114; exact value needs bugs.json (small TLP cells not in log).
  - The prereg draft excludes PQS (48 of the 122) -> non-PQS logic-oracle pool = 72 before any version-survival check.
  - admission_r3 section 4 lists a breakdown summing to 117 (admission_breakdown_sum_stdout.txt), not 122: it omits hang 2,
    TLP(DISTINCT) 2, TLP(GROUP BY) 1.
  - Dates in bugs.json appear day-first (dd/mm/yyyy, e.g. prefixes '30/0', '7/5/'); parse_date tries %d/%m/%Y first.

Version mapping: bugs.json carries the REPORT date only. release_metadata/ has the full SQLite chronology (377 rows) and
DuckDB GitHub releases (66, 6 prerelease). The script attaches a CANDIDATE release = latest non-prerelease dated <= report
date; it does not prove the bug exists in that release (bug may be trunk-only, introduced after the last release).
needs_version_mapping stays True for every row until: (1) bugs.json on disk; (2) fix commit/date per bug (SQLite: check-in
from the ticket/forum link via sqlite.org/src timeline; DuckDB: closing PR/commit via GitHub issues API, ~1 small request per
bug); (3) the buggy-jar/fixed-jar differential check, which needs Java + sqlite-jdbc / duckdb_jdbc jars (held downloads).

UPDATE 2026-12-02 (research-worker; R3-2 downloads approved by the user). The blocker above is resolved.
  Input: the real sqlancer/bugs bugs.json @7a1e9edc (tools/bugs/bugs.json, gitignored; sha256 and git-blob check in INSTALL_LOG.txt).
  curate_ground_truth.py fix: 'links' dropped from REQUIRED_KEYS (4 non-SQLite/DuckDB entries lack it); unit tests still pass.
  Outputs: candidates.csv (113 rows), exclusions.csv (155), curate_stdout_2026-12-02.txt; reconciliation with the producer's 122
  and the earlier 114/72 estimate: reconcile_real_stdout_2026-12-02.txt (scripts/reconcile_real_bugs_json.py).
  Fix dates: sqlite_fix_dates.csv (sqlite.org/src/info/<checkin>, curl, cert verified), duckdb_fix_dates.csv (GitHub REST API;
  2 rows HTTP 403 rate limit, retry pending) + their stdout files.
  JDBC versions on Maven Central: jdbc_metadata/*-maven-metadata.xml (+ FETCH_LOG.txt).
  Version mapping: version_map.csv (scripts/map_versions.py, stdout map_versions_stdout_2026-12-02.txt). Every row verified=False
  until the buggy-jar/fixed-jar replay. Key facts: all 29 DuckDB candidates were reported 2020-04-07..2020-05-01 and every dated
  fix (27/29) landed by 2020-04-26, before the first duckdb_jdbc on Maven Central (0.1.8, released 2020-05-29) -> no buggy DuckDB
  jar exists on Central for any of them. SQLite: 73 candidate (buggy, fixed) jar pairs; 72 of them were fixed on trunk before the
  next SQLite release, so each is replayable only if the bug already existed in the earlier release (replay decides).
