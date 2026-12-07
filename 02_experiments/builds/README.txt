F41 DV3 item 1.3 builds + validation gates (2026-12-02, research-worker). Binaries are NOT in git (tools/ is gitignored).
checkins.csv               fix check-ins F_u (from sqlite_fix_dates.csv), Context-graph parent candidate and info-page sha256
                           (scripts/dv3_fetch_meta.py; stdout fetch_meta_stdout.txt; byte log fetch_meta_log.json)
build_results.jsonl        one line per build (scripts/dv3_build_all.py -> scripts/dv3_build_one.sh in WSL2 Ubuntu-24.04,
                           mingw-w64 gcc 13 posix, sqlite-jdbc <tag> Makefile recipe for Windows-x86_64): tarball and DLL
                           size/sha256, manifest 'P' parent (authoritative P_u, equal to the info-page graph parent for all 20),
                           measured fetch/amalgamation/compile seconds. Build stdout: build_all_stdout.txt.
                           The first line (0198 fix) was the timing build run by hand before the batch.
replay/<h16>_<tag>.jsonl   19 distinct known tests + a sqlite_source_id() probe replayed on each build with scripts/ReplayAll.java,
                           no-native copy of the run jar (tools/jdbc_nonative; native/ resources removed so a DLL that fails to
                           load raises instead of silently using the bundled library), -Dorg.sqlite.lib.path/name -> the DLL.
validation_gates.json      V0/V1/V2 per DV3 (scripts/dv3_validate.py gates; stdout validation_gates_stdout.txt);
v2_matrix.json             every off-diagonal (test, pair) verdict.
Note: sqlite_source_id() of the builds ends in 'alt1'/'alt2' (sources excluded from the tarball / jdbc perl edits change the
source hash); the first 60 hex digits still name the check-in and are what the probe checks.
